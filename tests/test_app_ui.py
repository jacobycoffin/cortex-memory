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

    def test_brain_is_static_not_an_idle_timer(self) -> None:
        js = _text(JS)
        match = re.search(r"const BRAIN_FRAMES = \[(.*?)\];", js, re.DOTALL)
        if match is None:
            self.fail("BRAIN_FRAMES is missing from app.js")
        frames = re.findall(r"▄▄▄▄▄", match.group(1))
        self.assertEqual(len(frames), 4, "the brain must have exactly four frames")
        self.assertIn("paintBrain()", js)
        self.assertNotIn("setInterval", js, "idle animation must not wake the page forever")

    def test_graph_is_canvas_with_a_frozen_layout(self) -> None:
        html = _text(INDEX)
        js = _text(JS)
        self.assertIn('<canvas id="graph"', html)
        self.assertIn("layout(state.model)", js)
        self.assertIn("function layout(model)", js)
        self.assertNotIn("const steps = 520", js)
        self.assertNotIn("requestAnimationFrame", js)
        self.assertNotIn("node.vx", js)
        self.assertIn("fitView", js)
        self.assertIn("levelOfDetail", js)

    def test_constellation_is_projected_and_zoomable(self) -> None:
        js = _text(JS)
        for token in ("node.z", "function project", "PERSPECTIVE",
                      "view.yaw", "view.pitch", "view.scale"):
            self.assertIn(token, js, f"3D layout is missing {token}")
        for token in ("pointerdown", "pointermove", "pointerup", "wheel",
                      "fitView", "setZoomRatio", "bindCanvas"):
            self.assertIn(token, js, f"orbit interaction is missing {token}")
        self.assertIn('canvas.addEventListener("wheel"', js)
        self.assertIn("passive: false", js)
        # depth must use size, glyph density and edge opacity, never shading.
        self.assertIn("glyphFor(node.degree, node.depth)", js)
        self.assertIn("node.depth * 0.50", js)
        self.assertIn("ctx.strokeStyle", js)
        self.assertIn("drawClusters", js)
        self.assertIn("drawNodes", js)
        self.assertNotIn("filter:", _text(CSS))
        self.assertNotIn("backdrop-filter", _text(CSS))
        self.assertNotIn("box-shadow: inset 0 0", _text(CSS))

    def test_zoom_controls_and_fit_exist(self) -> None:
        html = _text(INDEX)
        js = _text(JS)
        for element in ("zoom-in", "zoom-out", "zoom-fit", "zoom-slider"):
            self.assertIn(f'id="{element}"', html)
        self.assertIn('el.zoomSlider.addEventListener("input"', js)
        self.assertIn('el.zoomFit.addEventListener("click"', js)
        self.assertIn("model.fitScale", js)

    def test_closing_a_window_does_not_quit_the_background_app(self) -> None:
        swift = (ROOT / "app-macos" / "CortexApp.swift").read_text(encoding="utf-8")
        self.assertIn("brain.delegate = self", swift)
        self.assertIn("windowShouldClose", swift)
        self.assertIn("applicationShouldTerminateAfterLastWindowClosed", swift)
        self.assertIn("return false", swift)
        self.assertIn("applicationShouldTerminate", swift)
        self.assertIn("terminateCancel", swift)
        self.assertIn("willPowerOffNotification", swift)
        self.assertIn("Hide Cortex", swift)
        installer = (ROOT / "app-macos" / "install_mac_app.sh").read_text(encoding="utf-8")
        self.assertIn("<key>KeepAlive</key><true/>", installer)
        self.assertIn("<key>ThrottleInterval</key><integer>5</integer>", installer)

    def test_brain_is_the_launch_surface_and_constellation_is_lazy(self) -> None:
        swift = (ROOT / "app-macos" / "CortexApp.swift").read_text(encoding="utf-8")
        self.assertIn("showBrainWindow()", swift)
        self.assertIn("if webView.url == nil { loadApp() }", swift)
        self.assertIn("applicationShouldHandleReopen", swift)
        self.assertIn('config.userContentController.add(self, name: "cortex")', swift)
        installer = (ROOT / "app-macos" / "install_mac_app.sh").read_text(encoding="utf-8")
        self.assertIn("LSMultipleInstancesProhibited", installer)

    def test_brain_button_opens_the_separate_surface(self) -> None:
        html = _text(INDEX)
        js = _text(JS)
        self.assertIn('id="open-brain"', html)
        self.assertIn("messageHandlers.cortex", js)
        self.assertIn('window.open("/brain"', js)

    def test_sources_panel_reads_the_collector(self) -> None:
        html = _text(INDEX)
        js = _text(JS)
        self.assertIn('id="sources-list"', html)
        self.assertIn('id="sources-sync"', html)
        self.assertIn('fetchJSON("/api/sources"', js)
        self.assertIn('postJSON("/api/sources/sync"', js)
        self.assertIn("sourceGlyph", js)
        self.assertIn("collector.last_error", js)

    def test_prune_control_is_unavailable_until_a_node_is_selected(self) -> None:
        html = _text(INDEX)
        js = _text(JS)
        self.assertIn('id="act-prune" disabled', html)
        self.assertIn('id="prune-hint"', html)
        self.assertIn("el.actPrune.disabled = false", js)
        self.assertIn('el.actPrune.addEventListener("click"', js)

    def test_prune_preview_renders_one_row_per_candidate(self) -> None:
        data = json.loads(_text(FIXTURES))
        preview = data["prune_preview"]
        self.assertGreaterEqual(len(preview["candidates"]), 3)
        js = _text(JS)
        self.assertIn("candidates.forEach(function add(candidate)", js)
        self.assertIn("el.pruneCandidates.appendChild(buildPruneRow(candidate, false))", js)
        self.assertIn("row.dataset.candidate = item.id", js)
        for candidate in preview["candidates"]:
            self.assertTrue(candidate["before"])
            self.assertTrue(candidate["after"])
            self.assertNotEqual(candidate["before"], candidate["after"], candidate["id"])

        computed = {"archive": 1}
        for candidate in preview["candidates"]:
            computed[candidate["action"]] = computed.get(candidate["action"], 0) + 1
        self.assertEqual(computed, preview["counts"])
        self.assertIn('const order = ["archive", "redact", "supersede"', js)

    def test_saved_previews_cover_every_memory_and_match_their_counts(self) -> None:
        data = json.loads(_text(FIXTURES))
        snapshot = data["snapshot"]
        previews = data["prune_previews"]
        ids = {memory["id"] for memory in snapshot["memories"]}
        self.assertEqual(set(previews), ids - {"m-01"})
        for memory_id, preview in previews.items():
            self.assertEqual(preview["target"]["id"], memory_id)
            self.assertEqual(preview["mode"], "fixture")
            counts = {"archive": 1}
            for candidate in preview["candidates"]:
                counts[candidate["action"]] = counts.get(candidate["action"], 0) + 1
                self.assertNotEqual(candidate["before"], candidate["after"], candidate["id"])
            self.assertEqual(counts, preview["counts"], memory_id)

    def test_prune_confirmation_shows_before_after_with_strikethrough(self) -> None:
        js = _text(JS)
        self.assertIn("tokenFragment(item.before, item.after)", js)
        self.assertIn('document.createElement("del")', js)
        self.assertIn("table[i][j] = a[i] === b[j]", js)
        self.assertIn('beforeLabel.textContent = "before"', js)
        self.assertIn('afterLabel.textContent = "→ after"', js)
        self.assertIn("prune-diff", _text(CSS))
        self.assertIn("text-decoration: line-through", _text(CSS))

    def test_live_mode_never_falls_back_to_fixture_prune_previews(self) -> None:
        data = json.loads(_text(FIXTURES))
        preview = data["prune_preview"]
        js = _text(JS)
        self.assertEqual(preview["mode"], "fixture")
        self.assertIn('state.source === "fixture"', js)
        self.assertIn('"fixture preview · confirm disabled"', js)
        self.assertIn("state.prune.blocked = Boolean(", js)
        self.assertIn("el.pruneConfirm.disabled = state.prune.blocked || state.prune.busy", js)
        self.assertIn('id="prune-confirm" disabled', _text(INDEX))
        self.assertIn('id="prune-reason"', _text(INDEX))

    def test_target_only_archive_is_not_disabled(self) -> None:
        js = _text(JS)
        self.assertIn("confirm archives the target only", js)
        self.assertNotIn("associations left alone · confirm disabled", js)
        self.assertIn("candidates.length === 0", js)

    def test_escape_cancels_and_enter_never_confirms(self) -> None:
        js = _text(JS)
        self.assertIn('event.key !== "Escape"', js)
        self.assertIn("if (!state.prune.open) return", js)
        self.assertIn("closePrune()", js)
        self.assertIn('event.key !== "Enter" && event.key !== " "', js)
        self.assertIn("event.preventDefault()", js)
        # cancel is explicit; confirm only listens for a click.
        self.assertIn('el.pruneConfirm.addEventListener("click"', js)
        self.assertNotIn("keydown\", function apply", js)

    def test_prune_posts_the_run_id_and_selected_candidate_ids(self) -> None:
        js = _text(JS)
        self.assertIn('fetchJSON("/api/prune/preview?id=" + encodeURIComponent(id)', js)
        self.assertIn('postJSON("/api/prune", {', js)
        self.assertIn("run_id: preview.run_id", js)
        self.assertIn("candidate_ids: ids", js)
        self.assertIn("confirm: true", js)
        self.assertIn("renderVerification(result.data)", js)

    def test_app_files_have_no_inline_event_handlers(self) -> None:
        for path in (INDEX, JS):
            text = _text(path)
            self.assertNotRegex(text.lower(), r"<[^>]+\son[a-z]+\s*=", str(path))
            self.assertNotIn("onclick=", text.lower())
        self.assertNotRegex(_text(INDEX), r"<[^>]+\sstyle\s*=")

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
