"""Static contract for the separate brain viewing surface."""
from __future__ import annotations

import re
import unittest

from tests._bootstrap import ROOT

APP = ROOT / "app"
HTML = APP / "brain.html"
CSS = APP / "brain.css"
JS = APP / "brain.js"


def _text(path):
    return path.read_text(encoding="utf-8")


class BrainViewTests(unittest.TestCase):
    def test_page_is_local_and_has_its_own_canvas(self) -> None:
        html = _text(HTML)
        self.assertIn("<title>cortex brain</title>", html)
        self.assertIn('href="brain.css"', html)
        self.assertIn('src="brain-mesh.js"', html)
        self.assertIn('src="brain-surface.js"', html)
        self.assertIn('src="brain-shell.js"', html)
        self.assertIn('src="brain.js"', html)
        self.assertIn('<canvas id="brain-shell"', html)
        self.assertIn('<canvas id="brain"', html)
        self.assertIn('id="region-list"', html)
        self.assertIn('id="brain-selected"', html)
        self.assertNotIn("<style", html.lower())
        self.assertNotRegex(html, r"<[^>]+\sstyle\s*=")
        for banned in ("http://", "https://", "//cdn", "<iframe", "<object", "<embed"):
            self.assertNotIn(banned, html, f"brain.html contains {banned!r}")

    def test_stylesheet_keeps_the_cortex_tokens(self) -> None:
        css = _text(CSS)
        self.assertNotIn("@import", css)
        self.assertNotIn("url(", css)
        self.assertIn("--bg: #0a0a0f", css)
        self.assertIn("--violet: #a78bfa", css)
        self.assertIn("ui-monospace", css)
        self.assertIn("prefers-reduced-motion", css)
        self.assertNotIn("filter:", css)
        self.assertNotIn("backdrop-filter", css)

    def test_brain_has_a_real_silhouette_and_functional_regions(self) -> None:
        js = _text(JS)
        self.assertIn("Grab3D", js)
        self.assertIn("CC0", js)
        self.assertIn("BRAIN_WIRE_B64", js)
        self.assertIn("BRAIN_SLOTS_B64", js)
        self.assertIn("buildWireFromAsset", js)
        self.assertIn("PREFRONTAL", js)
        self.assertIn("HIPPOCAMPUS", js)
        self.assertIn("CEREBELLUM", js)
        self.assertIn("BRAINSTEM", js)
        self.assertIn("function buildModel", js)
        self.assertIn("function draw", js)

    def test_brain_reads_the_live_snapshot_and_has_no_idle_timer(self) -> None:
        js = _text(JS)
        self.assertIn('fetchJSON("/api/snapshot"', js)
        self.assertIn("function lod", js)
        self.assertIn("function fit", js)
        self.assertIn("setRatio", js)
        self.assertIn("pointerdown", js)
        self.assertIn("wheel", js)
        self.assertIn("gesturechange", js)
        self.assertIn("EventSource", js)
        self.assertIn("/api/events/stream", js)
        self.assertIn("ensureAnimations", js)
        self.assertIn("brain-search", _text(HTML))
        self.assertIn("function focusMemory", js)
        self.assertIn("function flyTo", js)
        self.assertIn("recall.candidates", js)
        self.assertIn("function hydrateNode", js)
        self.assertNotIn("setInterval", js)

    def test_brain_shell_is_a_shaded_webgl_surface(self) -> None:
        shell = _text(APP / "brain-shell.js")
        surface = _text(APP / "brain-surface.js")
        self.assertIn("webgl", shell)
        self.assertIn("gl_Position", shell)
        self.assertIn("BRAIN_SURFACE", shell)
        self.assertIn("positions", surface)
        self.assertIn("triangleCount", surface)
        self.assertIn("Grab3D", surface)
        self.assertGreater(len(surface), 200000)

    def test_zoom_keeps_the_cursor_point_fixed(self) -> None:
        js = _text(JS)
        self.assertIn("const originX = view.width / 2;", js)
        self.assertIn("const originY = view.height / 2;", js)
        self.assertIn("view.panX = (focusX - originX)", js)
        self.assertIn("view.panY = (focusY - originY)", js)

    def test_memory_nodes_are_circular_marks(self) -> None:
        js = _text(JS)
        start = js.index("function drawNodes(ctx, level)")
        end = js.index("function updateCaption(", start)
        body = js[start:end]
        self.assertIn("ctx.arc(node.px, node.py, radius", body)
        self.assertNotIn("fillRect(node.px", body)
        self.assertNotIn("fillText(glyphFor", body)

    def test_neurons_are_focused_and_not_a_starfield(self) -> None:
        js = _text(JS)
        self.assertIn("function drawNeuron", js)
        self.assertIn("state.neighbors", js)
        self.assertIn("state.hotEdges", js)
        self.assertIn("level === \"memories\"", js)
        self.assertIn("slice(0, 8)", js)

    def test_visible_copy_is_minimal(self) -> None:
        html = _text(HTML)
        for phrase in ("a working memory", "This is the live surface", "live 3d", "event feed", "open constellation"):
            self.assertNotIn(phrase, html)
        self.assertIn("constellation ↗", html)
        self.assertIn("● memory · — edge", html)

    def test_info_rail_shows_relevant_live_state(self) -> None:
        html = _text(HTML)
        js = _text(JS)
        for element in ("brain-info", "info-total", "info-recallable", "info-events", "info-collector"):
            self.assertIn(f'id="{element}"', html)
        self.assertIn("function refreshInfo", js)
        self.assertIn("function loadActivity", js)
        self.assertIn("function setInfoState", js)
        self.assertIn("/api/summary", js)
        self.assertIn("/api/health", js)

    def test_memory_selection_opens_a_side_drawer(self) -> None:
        html = _text(HTML)
        js = _text(JS)
        css = _text(CSS)
        for element in ("brain-drawer", "drawer-close", "region-popover", "brain-regions-toggle"):
            self.assertIn(f'id="{element}"', html)
        self.assertIn("function openDrawer", js)
        self.assertIn("function closeDrawer", js)
        self.assertIn("function centerNode", js)
        self.assertIn("drawer-open", js)
        self.assertIn(".stage.drawer-open .canvas-wrap", css)
        self.assertIn("openDrawer(node)", js)

    def test_brain_camera_is_full_orbit_and_has_reduced_motion(self) -> None:
        js = _text(JS)
        self.assertIn("view.yaw += dYaw", js)
        self.assertIn("clamp(view.pitch + dPitch, -1.45, 1.45)", js)
        self.assertIn("prefers-reduced-motion", js)
        self.assertIn("startInertia", js)

    def test_installer_prevents_duplicate_instances(self) -> None:
        installer = _text(ROOT / "app-macos" / "install_mac_app.sh")
        self.assertIn("LSMultipleInstancesProhibited", installer)


if __name__ == "__main__":
    unittest.main()
