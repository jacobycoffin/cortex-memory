"""Static contract for the Cortex desktop app UI in ``app/``.

These tests read the shipped HTML, CSS, JS and fixtures as text. They do not
import a browser: the goal is to keep the files parseable, local-only, and
consistent with the view contract (every view JS can switch to exists, the ask
bar is a real combobox, and the fixture memory set is big enough to demo).
"""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

from tests._bootstrap import ROOT

APP = ROOT / "app"
INDEX = APP / "index.html"
CSS = APP / "app.css"
JS = APP / "app.js"
FIXTURES = APP / "fixtures.json"

VIEW_NAMES = {"constellation", "ask", "glance"}


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _relative_luminance(hex_colour: str) -> float:
    value = hex_colour.lstrip("#")
    channels = [int(value[index : index + 2], 16) / 255 for index in (0, 2, 4)]

    def linear(channel: float) -> float:
        return channel / 12.92 if channel <= 0.03928 else ((channel + 0.055) / 1.055) ** 2.4

    red, green, blue = (linear(channel) for channel in channels)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _contrast(foreground: str, background: str) -> float:
    high, low = sorted(
        (_relative_luminance(foreground), _relative_luminance(background)), reverse=True
    )
    return (high + 0.05) / (low + 0.05)


class AppUiTests(unittest.TestCase):
    def test_index_has_no_inline_styles_and_no_remote_assets(self) -> None:
        text = _text(INDEX)
        title = re.search(r"<title>(.*?)</title>", text)
        if title is None:
            self.fail("index.html has no <title>")
        self.assertEqual(title.group(1), "cortex")
        self.assertNotIn("<style", text.lower())
        self.assertNotRegex(text, r"<[^>]+\sstyle\s*=")
        for banned in ("http://", "https://", "//cdn", "<iframe", "<object", "<embed"):
            self.assertNotIn(banned, text, f"index.html contains {banned!r}")
        self.assertIn('href="app.css"', text)
        self.assertIn('src="app.js"', text)

        references = re.findall(r'(?:href|src)="([^"]+)"', text)
        self.assertTrue(references)
        for reference in references:
            self.assertFalse(reference.startswith("//"), reference)
            self.assertNotIn(":", reference, f"non-local asset reference: {reference}")

    def test_stylesheet_is_local_and_keeps_the_sketch_tokens(self) -> None:
        css = _text(CSS)
        self.assertNotIn("@import", css)
        self.assertNotIn("url(", css)
        self.assertNotIn("http://", css)
        for token in ("--bg: #0a0a0f", "--panel: #101018", "--line: #1e1e2a",
                      "--ink: #d7d7e0", "--violet: #a78bfa", "ui-monospace"):
            self.assertIn(token, css)
        self.assertIn(":focus-visible", css)
        self.assertIn("prefers-reduced-motion", css)
        self.assertIn("caret-color", css)

    def test_every_view_js_can_switch_to_exists_in_index(self) -> None:
        html = _text(INDEX)
        js = _text(JS)
        match = re.search(r"const VIEWS = \[(.*?)\];", js, re.DOTALL)
        if match is None:
            self.fail("VIEWS is missing from app.js")
        names = set(re.findall(r'"([a-z]+)"', match.group(1)))
        self.assertEqual(names, VIEW_NAMES)

        for name in VIEW_NAMES:
            self.assertIn(f'id="view-{name}"', html, f"missing section for {name}")
            self.assertIn(f'data-view="{name}"', html, f"missing tab for {name}")

        for literal in set(re.findall(r'"(view-[a-z-]+)"', js)):
            self.assertIn(literal, html, f"app.js references missing {literal}")

    def test_ask_bar_is_a_combobox_with_a_keyboard_contract(self) -> None:
        html = _text(INDEX)
        js = _text(JS)
        self.assertIn('role="combobox"', html)
        self.assertIn('role="listbox"', html)
        self.assertIn('aria-expanded="false"', html)
        self.assertIn("aria-activedescendant", js)
        for key in ("ArrowDown", "ArrowUp", "Enter", "Escape"):
            self.assertIn(key, js, f"ask bar does not handle {key}")
        self.assertIn("if (event.key === \"Escape\")", js)
        self.assertIn('el.input.blur()', js)

    def test_brain_is_four_frames_on_a_220ms_cycle(self) -> None:
        js = _text(JS)
        match = re.search(r"const BRAIN_FRAMES = \[(.*?)\];", js, re.DOTALL)
        if match is None:
            self.fail("BRAIN_FRAMES is missing from app.js")
        frames = re.findall(r"▄▄▄▄▄", match.group(1))
        self.assertEqual(len(frames), 4, "the brain must have exactly four frames")
        self.assertIn("const FRAME_MS = 220", js)
        self.assertIn("setInterval", js)

    def test_graph_settles_once_instead_of_animating_forever(self) -> None:
        html = _text(INDEX)
        js = _text(JS)
        self.assertIn('<svg id="graph"', html)
        self.assertIn("layout(state.model)", js)
        self.assertIn("const steps = 520", js)
        self.assertNotIn("requestAnimationFrame", js)
        self.assertIn("viewBox", js)

    def test_six_metrics_and_four_controls_are_present(self) -> None:
        html = _text(INDEX)
        metrics = re.findall(r'data-metric="([a-zA-Z]+)"', html)
        self.assertEqual(
            metrics,
            ["recallUsed", "lastDream", "latency", "graded", "queue", "pruned"],
        )
        actions = re.findall(r'data-action="([a-z]+)"', html)
        self.assertEqual(actions, ["sleep", "prune", "review", "snapshot"])

    def test_data_comes_from_endpoints_with_a_fixture_fallback(self) -> None:
        js = _text(JS)
        self.assertIn('fetchJSON("/api/pulse"', js)
        self.assertIn('fetchJSON("/api/snapshot"', js)
        self.assertIn('fetchJSON("./fixtures.json"', js)
        self.assertIn("state.source = \"live\"", js)
        self.assertIn("fixture", js)
        self.assertIn("state.raw = fixture.snapshot", js)

    def test_fixture_mode_is_one_glyph_not_a_path(self) -> None:
        html = _text(INDEX)
        self.assertNotIn("fixtures.json", html)
        self.assertIn('id="source"', html)
        self.assertIn('aria-label="data source"', html)
        js = _text(JS)
        self.assertIn('el.source.textContent = "◌"', js)
        self.assertNotIn("serve app/ over http", js)

    def test_fixtures_parse_and_are_fictional(self) -> None:
        data = json.loads(_text(FIXTURES))
        snapshot = data["snapshot"]
        memories = snapshot["memories"]
        self.assertGreaterEqual(len(memories), 8)

        ids = [memory["id"] for memory in memories]
        self.assertEqual(len(ids), len(set(ids)), "memory ids are not unique")
        for memory in memories:
            self.assertIsInstance(memory["content"], str)
            self.assertGreaterEqual(len(memory["content"]), 20)
            self.assertIsInstance(memory.get("relevance"), (int, float))
            self.assertTrue(0 <= memory["relevance"] <= 1)

        known = set(ids)
        for edge in snapshot["edges"]:
            self.assertIn(edge["src_id"], known)
            self.assertIn(edge["dst_id"], known)

        blob = _text(FIXTURES)
        for banned in ("http://", "https://", "/Users/", "/root/", ".local", ".lan"):
            self.assertNotIn(banned, blob, f"fixture leaks {banned!r}")
        self.assertIn("Fictional demo data", data["note"])

    def test_body_text_clears_four_point_five_to_one(self) -> None:
        css = _text(CSS)
        root = re.search(r":root \{(.*?)\n\}", css, re.DOTALL)
        if root is None:
            self.fail(":root block is missing from app.css")
        tokens = dict(re.findall(r"(--[a-z0-9-]+):\s*(#[0-9a-fA-F]{6})", root.group(1)))
        for name in ("--bg", "--panel", "--ink", "--dim", "--violet"):
            self.assertIn(name, tokens)
        for background in ("--bg", "--panel-2"):
            ratio = _contrast(tokens["--ink"], tokens[background])
            self.assertGreaterEqual(ratio, 4.5, f"ink on {background} is {ratio:.2f}:1")
            ratio = _contrast(tokens["--dim"], tokens[background])
            self.assertGreaterEqual(ratio, 4.5, f"dim on {background} is {ratio:.2f}:1")
        self.assertGreaterEqual(_contrast(tokens["--violet"], tokens["--bg"]), 4.5)


if __name__ == "__main__":
    unittest.main()
