"""Heuristic extraction of durable memory candidates from messages.

402,580 raw messages must not become 402,580 memories.  This pass keeps a
message only when it carries one of four things:

* a **commitment** ("I'll pick up the shoes tomorrow"),
* a **stated preference** ("I prefer oat milk"),
* a **durable fact / self-disclosure** ("my birthday is March 3"),
* a **specific** — the exact item, brand, size, appointment, date or amount
  that makes one of the above useful later.

Everything else is chatter and is skipped.  The extractor never paraphrases
away the specifics: the source sentence is kept verbatim inside a standalone
sentence, with the speaker and date attached.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Iterable, Sequence

from .entities import Entity

MAX_TEXT_CHARS = 600
MAX_ITEM_CHARS = 420


@dataclass
class ExtractedItem:
    content: str
    kind: str  # semantic | preference | prospective | identity
    category: str  # fact | commitment | preference
    confidence: float
    observed_at: str
    message_guids: list[str]
    conversation_id: str
    conversation_name: str
    speaker: str
    speaker_id: str = ""
    specifics: list[str] = field(default_factory=list)
    dedupe_text: str = ""
    conversation_handle: str = ""

    @property
    def dedupe_key(self) -> tuple[str, str]:
        if self.dedupe_text:
            return (self.category, self.dedupe_text)
        return (self.category, re.sub(r"[^a-z0-9]+", " ", self.content.casefold()).strip()[:180])


@dataclass
class MessageInput:
    rowid: int
    guid: str
    text: str
    observed_at: str
    from_me: bool
    handle: str
    chat_guid: str | None
    chat_name: str | None
    conversation_id: str
    conversation_name: str
    speaker: str
    speaker_id: str = ""


# --- patterns ---------------------------------------------------------------

_NOISE = re.compile(
    r"^(?:(?:lol|lmao|lmfao|haha+|hehe+|ok(?:ay)?|k|yeah|yep|yes|no|nope|sure|"
    r"thanks|thank you|ty|np|sounds good|got it|word|bet|same|true|facts|"
    r"omg|wtf|damn|nice|cool|dope|fire|mood|fr|ong|idk|i don'?t know|"
    r"good morning|good night|goodnight|see you|love you|miss you|"
    r"what|why|how|when|where|who)[\s\W]*)+$",
    re.IGNORECASE,
)

_COMMITMENT = re.compile(
    r"(?:"
    r"i['’]ll|i will|i['’]m going to|i am going to|we['’]re going to|we will|"
    r"i promise|i['’]ve got to|i have to|i need to|we need to|need to|"
    r"let['’]s|gonna|don['’]t forget|remind me|due (?:on|by)|"
    r"pick (?:up|you up)|drop off|sign up|schedule[ds]?|book(?:ed)?|reserve[ds]?"
    r")",
    re.IGNORECASE,
)

_PREFERENCE = re.compile(
    r"(?:"
    r"i (?:really |honestly )?(?:prefer|like|love|hate|avoid)|"
    r"i don['’]t (?:like|want|eat|drink)|i can['’]t (?:eat|drink|have|stand)|"
    r"i['’]m allergic to|allergic to|my favou?rite|i['’]d rather|"
    r"i always|i never|i['’]m (?:a |an )?(?:vegetarian|vegan|pescatarian)|"
    r"i don['’]t eat|i stay away from"
    r")",
    re.IGNORECASE,
)

# Interpersonal sentiment is not a stated preference.
_SENTIMENT = re.compile(
    r"(?:"
    r"\b(?:love|miss|hate)\s+(?:you|u|him|her|them|us|everyone|myself|me)\b|"
    r"\bi\s+hate\s+myself\b|\bthank\s+you\b|\bthank\s+u\b|"
    r"\b(?:lmao+|ahahah?|hahah?|hehe+)\b|"
    r"\b(?:goodnight|good night|i['’]m sorry|i am sorry)\b"
    r")",
    re.IGNORECASE,
)

# Commitment verbs that take a concrete object.  A promise with none of these
# and no date/number/brand anchor ("I'll be praying for you") is sentiment,
# not a commitment.
_ACTION_VERB = re.compile(
    r"\b(?:pick(?:ing)?\s+up|drop(?:ping)?\s+off|call|text|email|send|bring|"
    r"buy|order|book|schedule|pay|renew|register|submit|fix|replace|return|"
    r"ship|move|install|meet|attend|sign\s+up|reserve|clean|pack|file|apply|"
    r"deliver|mail|deposit|transfer|cancel|follow\s+up)\b",
    re.IGNORECASE,
)

# Sentiment and bodily maintenance are not durable commitments.
_TRANSIENT_COMMITMENT = re.compile(
    r"\b(?:pray(?:ing)?|hope|hang\s?out|get ready|go gym|workout|work out|"
    r"shower|sleep|nap|eat|sweat|relax|chill|be there|see you|call you|text you|"
    r"let you know|try|think about it|miss you|love you)\b",
    re.IGNORECASE,
)

# Commitments worth keeping point at something durable — a scheduled thing, a
# possession, money, an appointment — not at "I'll send you a picture".
_DURABLE_OBJECT = re.compile(
    r"\b(?:kid|kids|child|children|school|work|shift|job|doctor|dentist|"
    r"orthodontist|appointment|appt|bill|payment|rent|mortgage|insurance|"
    r"medicine|prescription|refill|groceries|grocery|license|passport|"
    r"registration|renewal|meeting|flight|reservation|interview|wedding|"
    r"birthday|party|practice|recital|game|tryout|conference|checkup|check-up|"
    r"car|truck|oil change|tires|inspection|tax|taxes|deposit|contract|lease|"
    r"application|paperwork|form|package|delivery|order)\b",
    re.IGNORECASE,
)

# A fact needs an anchor: a date/number/brand, a proper noun, or a concrete
# possession/relationship.  "I have since middle school" has none.
_RELATION_OBJECT = re.compile(
    r"\bmy\s+(?:birthday|address|number|phone|name|job|title|wife|husband|partner|"
    r"mom|mother|dad|father|son|daughter|kid|kids|child|children|doctor|dentist|"
    r"car|truck|dog|cat|apartment|house|surgery|appointment|prescription|"
    r"medication|allergy|flight|interview|wedding|anniversary|salary|rent|"
    r"landlord|school|major|degree|account|insurance)\b",
    re.IGNORECASE,
)

_PROPER_NOUN = re.compile(r"(?<![.!?]\s)(?<!^)\b[A-Z][a-z]{2,}")
_FINITE_VERB = re.compile(
    r"\b(?:is|are|was|were|am|have|has|had|live|lives|work|works|worked|moved|"
    r"moves|born|own|owns|like|likes|need|needs|want|wants|go|goes|made|make|"
    r"got|get|started|start|use|uses|take|takes|drive|drives)\b",
    re.IGNORECASE,
)
_QUESTION = re.compile(r"\?\s*$")
_FILLER_DESIRE = re.compile(
    r"\b(?:i want|i wish|i hope|i guess|i think|i feel|i'?m sure|i'?m not perfect|"
    r"i'?d love|i would love)\b",
    re.IGNORECASE,
)

_OBJECT_STOPWORDS = frozenset(
    "a an the and or but if then because so just really very too more much as to be is are "
    "was were am not no yes you it that this us we them him her me my mine your our their "
    "all any some every each like how what when where who why of in on at for with from "
    "about into over under again still also only even now here there".split()
)

_FACT = re.compile(
    r"(?:"
    r"i['’]m|i am|i['’]ve|i have|i live|i work|i moved|i grew up|i['’]m from|"
    r"i was born|my (?:birthday|address|number|phone|name|job|title|wife|husband|"
    r"partner|mom|mother|dad|father|son|daughter|kid|kids|child|children|doctor|"
    r"dentist|car|truck|dog|cat|apartment|house|surgery|appointment|prescription|"
    r"medication|allergy|flight|interview|wedding|anniversary|salary|rent|"
    r"landlord|school|major|degree|account|insurance)|"
    r"we (?:live|moved|have|own|just (?:got|bought|adopted))|"
    r"our (?:address|house|apartment|kid|kids|dog|cat|car)"
    r")",
    re.IGNORECASE,
)

_IDENTITY = re.compile(
    r"(?:my name is|i go by|call me|this is my (?:new )?number|"
    r"my (?:birthday|address) is)",
    re.IGNORECASE,
)

# Commitments so generic they carry no retrievable object.
_EMPTY_COMMITMENT = re.compile(
    r"^(?:i['’]ll|i will|i['’]m gonna|i am going to|we['’]ll|we will)\s+"
    r"(?:be there|see you|call you|text you|let you know|try|check|think about it)\b",
    re.IGNORECASE,
)

# Transient states that look like self-disclosure but are worthless later.
_TRANSIENT_STATE = re.compile(
    r"\b(?:tired|hungry|bored|busy|sleepy|sick|sore|stressed|exhausted|"
    r"at work|at home|on my way|almost there|running late|sorry|done|"
    r"here|there|good|fine|okay|ok|happy|sad|mad|angry|upset)\b",
    re.IGNORECASE,
)

_MONTHS = (
    "january february march april may june july august september october november december"
)
_MONTH_RE = r"(?:" + "|".join(m[:3] for m in _MONTHS.split()) + r")[a-z]*\.?"
_WEEKDAYS = r"(?:mon|tues?|wed(?:nes)?|thu(?:rs)?|fri|sat(?:ur)?|sun)(?:day)?"
_BRANDS = (
    "apple|nike|adidas|target|walmart|costco|trader joe'?s|whole foods|kroger|"
    "starbucks|amazon|ikea|home depot|lowe'?s|best buy|tesla|toyota|honda|ford|"
    "chevy|subaru|hyundai|kia|samsung|sony|nintendo|xbox|playstation|lego|"
    "disney|netflix|hulu|spotify|verizon|at&t|t-mobile|comcast|xfinity|"
    "chick-fil-a|mcdonald'?s|chipotle|in-n-out|domino'?s|pizza hut|"
    "costco|sam'?s club|walgreens|cvs|rei|patagonia|north face|lululemon|"
    "peloton|dyson|instant pot|ninja|kitchenaid|le creuset|stanley|yeti"
)
_SPECIFIC_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("time", re.compile(r"\b\d{1,2}(?::\d{2})?\s*(?:am|pm)\b", re.IGNORECASE)),
    ("clock", re.compile(r"\b\d{1,2}:\d{2}\b")),
    ("date", re.compile(rf"\b{_MONTH_RE}\s+\d{{1,2}}(?:st|nd|rd|th)?\b", re.IGNORECASE)),
    ("date", re.compile(r"\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b")),
    ("date", re.compile(rf"\b(?:today|tomorrow|tonight|next {_WEEKDAYS}|this {_WEEKDAYS}|{_WEEKDAYS})\b", re.IGNORECASE)),
    ("money", re.compile(r"\$\s?\d[\d,]*(?:\.\d{2})?")),
    (
        "measure",
        re.compile(
            r"\b\d+(?:\.\d+)?\s*(?:oz|fl\.?\s?oz|lb|lbs|kg|g|ml|l|gal(?:lon)?|"
            r"inch(?:es)?|in|ft|feet|cm|mm|pack|count|ct)\b",
            re.IGNORECASE,
        ),
    ),
    ("size", re.compile(r"\bsize\s+\d+(?:\.\d+)?\b", re.IGNORECASE)),
    ("brand", re.compile(rf"\b(?:{_BRANDS})\b", re.IGNORECASE)),
    (
        "appointment",
        re.compile(
            r"\b(?:appointment|dentist|doctor|orthodontist|vet|flight|reservation|"
            r"interview|wedding|birthday|party|surgery|meeting|practice|recital|"
            r"game|tryout|conference|checkup|check-up)\b",
            re.IGNORECASE,
        ),
    ),
)


def _clean(text: str) -> str:
    value = re.sub(r"\s+", " ", text or "").strip()
    return value[:MAX_TEXT_CHARS]


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+|\n+", text)
    return [part.strip() for part in parts if part.strip()]


def extract_specifics(sentence: str, *, limit: int = 6) -> list[str]:
    found: list[str] = []
    for _, pattern in _SPECIFIC_PATTERNS:
        for match in pattern.finditer(sentence):
            value = match.group(0).strip()
            key = re.sub(r"\s+", " ", value.casefold())
            if key and key not in {re.sub(r"\s+", " ", item.casefold()) for item in found}:
                found.append(value)
            if len(found) >= limit:
                return found
    return found


def _is_noise(sentence: str) -> bool:
    stripped = sentence.strip()
    if len(stripped) < 10:
        return True
    if len(re.findall(r"[A-Za-z]", stripped)) < 8:
        return True
    if _NOISE.match(stripped):
        return True
    if stripped.startswith(("http://", "https://")) and " " not in stripped:
        return True
    # Reaction-only lines ("LOL that's crazy") carry no retrievable claim.
    words = re.findall(r"[A-Za-z']+", stripped)
    if len(words) < 4:
        return True
    return False


def _has_concrete_object(sentence: str, pattern: re.Pattern[str]) -> bool:
    match = pattern.search(sentence)
    if not match:
        return False
    remainder = sentence[match.end() :]
    for raw in re.findall(r"[A-Za-z][A-Za-z'-]+", remainder):
        token = raw.casefold().strip("'-")
        if len(token) >= 4 and token not in _OBJECT_STOPWORDS:
            return True
    return False


def _dedupe_text(sentence: str) -> str:
    tokens = {
        token.casefold()
        for token in re.findall(r"[A-Za-z0-9][A-Za-z0-9']*", sentence)
        if len(token) >= 3 and token.casefold() not in _OBJECT_STOPWORDS
    }
    return " ".join(sorted(tokens))[:180]


def classify_sentence(sentence: str) -> tuple[str, str] | None:
    """Return ``(category, kind)`` for a sentence, or ``None`` for chatter."""

    if _is_noise(sentence) or _QUESTION.search(sentence):
        return None

    if _IDENTITY.search(sentence):
        return ("fact", "identity")

    if _COMMITMENT.search(sentence) and not _EMPTY_COMMITMENT.match(sentence.strip()):
        if _TRANSIENT_COMMITMENT.search(sentence) or _SENTIMENT.search(sentence):
            return None
        specifics = extract_specifics(sentence)
        if not (
            specifics
            or _PROPER_NOUN.search(sentence)
            or _DURABLE_OBJECT.search(sentence)
        ):
            return None
        return ("commitment", "prospective")

    if _PREFERENCE.search(sentence):
        if _FILLER_DESIRE.search(sentence) or _SENTIMENT.search(sentence):
            return None
        if not (_has_concrete_object(sentence, _PREFERENCE) or extract_specifics(sentence)):
            return None
        return ("preference", "preference")

    if _FACT.search(sentence):
        if _FILLER_DESIRE.search(sentence):
            return None
        if _TRANSIENT_STATE.search(sentence) and not extract_specifics(sentence):
            return None
        if len(re.findall(r"[A-Za-z']+", sentence)) < 4:
            return None
        if not _FINITE_VERB.search(sentence):
            return None
        anchored = bool(
            extract_specifics(sentence)
            or _RELATION_OBJECT.search(sentence)
            or _PROPER_NOUN.search(sentence)
            or re.search(r"\b\d+\b", sentence)
        )
        if not anchored:
            return None
        return ("fact", "semantic")
    return None


def _confidence(category: str, sentence: str, specifics: Sequence[str]) -> float:
    base = {"commitment": 0.62, "preference": 0.66, "fact": 0.60}[category]
    if specifics:
        base += 0.08
    if len(specifics) >= 2:
        base += 0.04
    if len(sentence) >= 60:
        base += 0.04
    if category in {"commitment", "preference"}:
        base += 0.02
    return round(min(base, 0.90), 2)


def _content(category: str, speaker: str, date: str, sentence: str, specifics: Sequence[str]) -> str:
    sentence = sentence.strip().rstrip(".")
    if category == "commitment":
        content = f"{speaker} committed on {date}: {sentence}."
    elif category == "preference":
        content = f"{speaker} stated a preference on {date}: {sentence}."
    else:
        content = f"{speaker} said on {date}: {sentence}."
    missing = [item for item in specifics if item.casefold() not in content.casefold()]
    if missing:
        content = f"{content} Specifics: {', '.join(missing)}."
    return content[:MAX_ITEM_CHARS]


def extract_from_message(message: MessageInput) -> list[ExtractedItem]:
    """Extract at most one item per message; the best sentence wins."""

    text = _clean(message.text)
    if not text:
        return []
    candidates: list[tuple[str, str, str, list[str]]] = []
    for sentence in _sentences(text):
        classified = classify_sentence(sentence)
        if not classified:
            continue
        category, kind = classified
        specifics = extract_specifics(sentence)
        # A durable claim with no specifics still stands on its own; a
        # commitment or preference with no object is not worth staging.
        if category in {"commitment", "preference"} and len(re.findall(r"[A-Za-z']+", sentence)) < 5:
            continue
        candidates.append((category, kind, sentence, specifics))
    if not candidates:
        return []
    # Prefer a sentence that carries concrete specifics, then commitment over
    # preference over plain fact.
    priority = {"commitment": 0, "preference": 1, "fact": 2}
    candidates.sort(key=lambda item: (0 if item[3] else 1, priority[item[0]]))
    category, kind, sentence, specifics = candidates[0]
    return [
        ExtractedItem(
            content=_content(category, message.speaker, message.observed_at[:10], sentence, specifics),
            kind=kind,
            category=category,
            confidence=_confidence(category, sentence, specifics),
            observed_at=message.observed_at,
            message_guids=[message.guid],
            conversation_id=message.conversation_id,
            conversation_name=message.conversation_name,
            speaker=message.speaker,
            speaker_id=message.speaker_id,
            specifics=specifics,
            dedupe_text=_dedupe_text(sentence),
            conversation_handle=message.handle,
        )
    ]


def extract_messages(messages: Iterable[MessageInput]) -> tuple[list[ExtractedItem], int]:
    """Extract items for one conversation, coalescing duplicates.

    Returns ``(items, duplicates)``.  Duplicate messages extend the evidence
    GUID list of the first item instead of creating another proposal.
    """

    order: list[ExtractedItem] = []
    by_key: dict[tuple[str, str], ExtractedItem] = {}
    duplicates = 0
    for message in messages:
        for item in extract_from_message(message):
            key = item.dedupe_key
            existing = by_key.get(key)
            if existing is not None:
                for guid in item.message_guids:
                    if guid not in existing.message_guids:
                        existing.message_guids.append(guid)
                duplicates += 1
                continue
            by_key[key] = item
            order.append(item)
    return order, duplicates


def make_item_from_sentence(
    message: MessageInput,
    sentence: str,
    *,
    category: str,
    confidence: float,
) -> ExtractedItem:
    """Build an item from an externally chosen sentence (LLM pass)."""

    specifics = extract_specifics(sentence)
    kind = {"commitment": "prospective", "preference": "preference"}.get(category, "semantic")
    return ExtractedItem(
        content=_content(category, message.speaker, message.observed_at[:10], sentence, specifics),
        kind=kind,
        category=category,
        confidence=round(min(0.90, max(0.50, confidence)), 2),
        observed_at=message.observed_at,
        message_guids=[message.guid],
        conversation_id=message.conversation_id,
        conversation_name=message.conversation_name,
        speaker=message.speaker,
        speaker_id=message.speaker_id,
        specifics=specifics,
        dedupe_text=_dedupe_text(sentence),
        conversation_handle=message.handle,
    )


def apple_timestamp_to_iso(value: int | float | None) -> str:
    """Convert an Apple Core Data timestamp (2001 epoch) to a UTC ISO string."""

    if not value:
        return ""
    number = float(value)
    if number > 1e17:  # nanoseconds
        number /= 1_000_000_000
    elif number > 1e14:  # microseconds
        number /= 1_000_000
    elif number > 1e11:  # milliseconds
        number /= 1_000
    try:
        return datetime.fromtimestamp(number + 978307200, tz=timezone.utc).isoformat()
    except (OverflowError, OSError, ValueError):
        return ""
