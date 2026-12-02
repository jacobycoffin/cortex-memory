# Cortex app — OpenCode handoff

Everything below is verified as of 2026-11-30. Read this before touching code.

## Repo

`github.com/jacobycoffin/cortex-memory` — the Python package is the memory engine
(`src/`, `macos_ingest/`, `cascade_prune.py`), `app/` is the desktop UI, `app-macos/`
is the macOS distribution of that same UI.

Branches that matter:

| Branch | Contains | State |
|---|---|---|
| `feat/cortex-app-3d` | the app: 3D constellation, ask bar, glance, prune panel | newest UI work; base for anything visual |
| `feat/macos-app` | `app-macos/` (server + installer) and `design/app-sketches/` | macOS packaging |
| `feat/cascade-prune` | `cascade_prune.py`: preview → archive+supersede → verify | tested, not merged |
| `feat/macos-ingest` | `macos_ingest/`: watermark ingest of the Mac export into proposals | tested, not merged |

Nothing is merged to `main`. Do not merge without Jacoby's explicit yes.

## How this project is worked

1. **One worktree per task.** `git worktree add /tmp/<task> -b <branch> origin/main`.
   Never edit a shared checkout; agents and the live plugin share this box.
2. **The Mac verifies.** Full suite: `ssh jacoby@100.67.184.127` → `~/work/cortex-memory`,
   `.venv/bin/python -m pytest tests/ -q -n 4`. Repo gate: `python3 scripts/check_repository.py`
   (it rejects absolute home paths in tracked files — derive from `HOME`).
3. **Never write the live brain** at `/root/.hermes/cortex/cortex.db`. Read through a copy:
   `sqlite3 <live> ".backup /tmp/dev.db"`. A plain `cp` of a WAL database comes out corrupt.
4. **Every new top-level module goes into `scripts/install_local.sh`** or the manifest test fails.
5. **No secrets in tracked files, logs or screenshots.** Live memory text is private: when
   reporting, print counts, ids and scores — never message bodies.
6. **Report real output.** If a test fails, say so with the output. Never claim a push or a
   test result that was not observed.

## Design law (non-negotiable)

Near-black background, **one** violet accent (`#a78bfa`), monospace throughout, dot-matrix
glyphs (`· ░ ▒ ▓ █`), hairline edges, generous negative space. No cards with rounded
gradients, no emoji, no KPI tiles. Depth is expressed by **size, glyph density and edge
opacity** — never by shading or blur. Reference: `design/app-sketches/`.

## Where the app runs

- **Linux (MacBook, Asahi):** systemd user unit `cortex-app.service`, `127.0.0.1:8787`,
  reads a read-only snapshot, app window via Chromium `--app`.
- **macOS:** `~/Cortex/server.py` (same UI, read-only DB), launchd `com.jacoby.cortex.app`
  with `KeepAlive`, bundle at `~/Applications/Cortex.app`.
- **Brain:** VPS `/root/.hermes/cortex/cortex.db` (8,417 memories, 3,628 active, 14,117 edges).

## Known defects — this is the work

1. **No menu-bar item.** The macOS app has no `NSStatusItem`: there is nothing to click to
   open the graph. Sketch: `design/app-sketches/01-menubar.png`.
2. **Constellation is laggy and unreadable.** 200 SVG nodes re-simulating per frame. Replace
   with: canvas renderer, layout computed once and frozen while idle, **level-of-detail
   clustering** (draw clusters at low zoom, nodes at high zoom), zoom + `fit` controls.
   Sketch: `design/app-sketches/02-constellation.png`.
3. **No icon, and Spotlight cannot find the app.** The bundle has no `CFBundleIconFile` and
   no LaunchServices registration. Sketch: `design/app-sketches/03-logo.png` (three marks —
   Jacoby picks one).
4. **Prune apply is not wired.** Preview works end-to-end; `POST /api/prune` does not exist in
   `app-macos/server.py`. Apply must archive + supersede (see `cascade_prune.apply`), never
   delete, and must return the verification result.
5. **Ingest is manual.** `macos_ingest` works (402,580 messages → 10,939 facts → 10,967
   proposals, 0 written), but the collector still runs as a separate launchd job that pushes a
   tarball. The intended design: **the app is the collector** — a thread inside `server.py`
   that watches `chat.db`, keeps a watermark, and writes new items into the same proposal
   pipeline. `/api/sources` already exists and reports collector state; it currently says
   "collector has not run yet".

## Next tasks, in order

1. **Icon + Spotlight.** Add `CFBundleIconFile`, ship `.icns`, `lsregister -f` on install, so
   `open -a Cortex` and Spotlight both work. Acceptance: app appears in Spotlight with a
   visible icon.
2. **Menu-bar item.** macOS `NSStatusItem` (Swift or a tiny PyObjC helper) that opens the
   window. Acceptance: click the item, window opens; item shows a glyph, not a number.
3. **Canvas constellation with LOD + zoom.** Acceptance: 3,869 memories browsable at 60fps,
   no idle re-simulation, clusters at low zoom, labels legible, `fit` always lands.
4. **Wire prune apply** to the sandbox copy first. Acceptance: preview → confirm → verify
   visible in the UI, `memories` unchanged in the live DB.
5. **Collector inside the app** with per-source status in the UI.

## Commands

```bash
# app on macOS
open -a Cortex                      # or: /usr/bin/python3 ~/Cortex/server.py
launchctl print gui/$(id -u)/com.jacoby.cortex.app | grep state
tail -f ~/Library/Logs/cortex/app.log

# app on the Linux side
systemctl --user restart cortex-app.service && systemctl --user status cortex-app.service

# tests
.venv/bin/python -m pytest tests/ -q -n 4
python3 scripts/check_repository.py
```

## Optional: pixel-effect motion (pixelfx)

`github.com/patch-gg/pixelfx` — MIT, 232 code-drawn pixel effects, CPU renderer into
`ImageData` (`createFrame`, `fx.draw`, `composite`), 27 recolourable palettes. Because
it renders at low resolution and scales up, it stays sharp at any zoom — the opposite
of the current SVG approach.

Use it ONLY for interaction-triggered moments, with a single violet palette, vendored
(core + 3–4 effects, no CDN):

- ask-bar query -> particles travel from the bar to matching nodes ("nodes sent to
  find memories")
- prune -> pixels drop away in a pattern rather than fading; removal should look like
  removal
- sleep cycle -> slow drift and settle

Never animate while idle. An always-moving graph reads as decoration, and this app's
credibility is that every pixel means something.
