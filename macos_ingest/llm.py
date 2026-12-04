"""Optional LLM refinement pass (off by default, behind ``--llm``).

The heuristic pass is the contract; this pass only *adds* candidates for
messages the heuristics skipped.  It asks the existing Jev system-one bridge a
closed set of questions per sentence, so no new provider dependency is added
and one bad answer can never invent a category:

* ``claim`` — is this a durable, reusable claim? (Noul)
* ``category`` — fact / commitment / preference / none (Choice)

A sentence is accepted only when ``claim`` clears the threshold *and* the
choice is one of the three categories.  Unavailable Jev degrades to "no LLM
pass" rather than failing the import.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

from .. import jev

LOG = logging.getLogger(__name__)

_CATEGORIES = {
    "fact": "semantic",
    "commitment": "prospective",
    "preference": "preference",
}

_QUESTIONS = {
    "claim": {
        "type": "noul",
        "instructions": (
            "Does `sentence` state a durable fact, commitment, or preference about a "
            "person that would still be useful months later? Ignore greetings, reactions, "
            "logistics chatter, and questions."
        ),
    },
    "category": {
        "type": "choice",
        "instructions": "Which category does `sentence` belong to?",
        "criteria": {
            "fact": "A durable fact or self-disclosure (identity, possession, relationship).",
            "commitment": "A promise or plan the speaker intends to carry out.",
            "preference": "A stated like, dislike, allergy, or habitual choice.",
            "none": "Chatter, a question, or nothing durable.",
        },
    },
}


@dataclass
class LLMDecision:
    category: str
    confidence: float


def _sentences(text: str, limit: int = 8) -> list[str]:
    parts = [part.strip() for part in re.split(r"(?<=[.!?])\s+|\n+", text or "") if part.strip()]
    return parts[:limit]


class LLMClassifier:
    def __init__(self, settings=None, *, threshold: float = 0.65) -> None:
        self.settings = settings or jev.JevSettings.from_env()
        self.threshold = threshold
        self.available = True
        self.last_error = ""

    def classify(self, sentence: str) -> LLMDecision | None:
        if not self.available or not sentence.strip():
            return None
        state = {"sentence": sentence[:400]}
        try:
            response = jev.systemone_call(self.settings, state, _QUESTIONS)
        except Exception as exc:  # provider down → skip the whole pass, keep heuristics
            self.available = False
            self.last_error = f"{type(exc).__name__}: {exc}"[:200]
            LOG.warning("macos ingest LLM pass disabled: %s", self.last_error)
            return None
        answers = response.get("answers") or {}
        claim = answers.get("claim") or {}
        probability = claim.get("noul") if isinstance(claim, dict) else None
        category_answer = answers.get("category") or {}
        category = str(category_answer.get("choice") or "").strip().casefold() if isinstance(category_answer, dict) else ""
        confidence = category_answer.get("confidence") if isinstance(category_answer, dict) else None
        if not isinstance(probability, (int, float)) or float(probability) < self.threshold:
            return None
        if category not in _CATEGORIES:
            return None
        value = float(confidence) if isinstance(confidence, (int, float)) else float(probability)
        return LLMDecision(category=category, confidence=round(min(0.9, max(0.5, value)), 2))

    def sentences(self, text: str) -> list[str]:
        return _sentences(text)

    @staticmethod
    def kind_for(category: str) -> str:
        return _CATEGORIES.get(category, "semantic")
