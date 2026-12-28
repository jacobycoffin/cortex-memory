# Local Cortex clients

The optional Blood dashboard runs as its own process. No menu bar, Python, Hermes, network model, web fonts or upstream service is required. The native Mac app and the headless operator use the same database through this process. Closing the app leaves the server running. These are single-owner operator views with broad diagnostic access. Do not give their credentials to an agent or a second user.

## Start on a disposable private v34 store

From the Blood directory, supply an absolute DB path in a private directory. The password command rotates any existing credentials and invalidates sessions. Use it once for a new test account. Keep the displayed temporary password private.

```sh
./cortex-bin --db "$DB" dashboard-password --username viewer
./cortex-bin --db "$DB" dashboard --port 8765 --no-open
```

Open http://127.0.0.1:8765/ and change the temporary password. Select **Brain** to explore the snapshot. **Phone** and **Pulse** use the same signed cookie. To forward from another computer under your control, keep both port numbers identical, e.g. `ssh -N -L 127.0.0.1:8765:127.0.0.1:8765 host`. The server only accepts the exact numeric loopback host and port. It has no TLS endpoint, proxy trust, remote listener or multi-user authorization. Keep this service on a trusted machine. Like the reference, the cookie is scoped to the host across ports.

An explicit `CORTEX_DASHBOARD_AUTH_FILE` selects a private absolute JSON file instead of the adjacent dashboard-auth.json. Without a token the server requires that file. For a separate bearer-only launch set `CORTEX_VIEW_TOKEN` to a random 32–128 character alphanumeric, underscore or hyphen value. Never put it in a URL. An explicit auth file and a token together are refused. Bearer mode does not consult the adjacent password file. Authenticated phone JSON works in either mode. Standalone phone and pulse pages require cookies.

Password files use the reference v1 hash and signing scheme through CommonCrypto on macOS and OpenSSL on Linux. The loopback server reads the owner-only file for each request. Login is limited to eight failed attempts per five minutes in this process. Password change rotates the signer and increments the session version through an atomic compare-and-swap. Username support is ASCII. Password validation uses ASCII case folding. HTTP logout expires the browser cookie. A copied stateless session is valid until expiry or rotation. The main page checks the session again on visibility change and every 15 seconds. Other clients recheck on the next request. Closing a window or locking a bearer view does not revoke a bearer.

## Mac app

```sh
sh clients/macos/build.sh "$(mktemp -d)/Cortex.app"
```

The script prints the bundle path, lints its plist and verifies its ad hoc signature. Use the app with a bearer-only server, enter the port and token, and connect. The SwiftUI window and menu bar link open the same browser server without forwarding credentials. The app has no database or retrieval logic. It uses an ephemeral URL session with redirects disabled. There is no installer, notarization, keychain, background launch or automatic service discovery.

## API for integrations

All POST requests from cookie clients and all new mutation routes require application/json, the exact loopback Origin and X-Cortex-Request set to 1. Body limit is 4096 bytes. Review, correction and provider controls require a separate server launch with `--allow-review`. Read-only is the default. Older bearer-only preview, creation and history routes still require the exact Origin and JSON.

| Route | Contract |
| --- | --- |
| GET /api/auth/status | Authentication mode and current account state |
| POST /api/auth/login, /api/auth/change-password, /api/auth/logout | username/password, current_password/new_password, empty object respectively |
| GET /api/snapshot | Latest 1,000 operator memories, up to 4,000 internal stored links, 50 pending proposals, 50 recent reversible decisions, last recorded trace selection, provider pause and reports |
| GET /api/memory?id=ID, /api/why?id=ID | Operator explanation with revisions and access evidence, or recorded candidate counts and rejection reasons across the last 20 traces |
| GET /api/phone?view=list | list, timeline, search, detail, sheet, watch or voice. Optional kind, query, memory_id and limit (1–100). Bare /api/phone keeps the earlier confidence-free Recent shape. |
| GET /api/watch, /api/voice | One two-line glance or a bounded text readout of recent eligible statements. No audio, hardware session, prompt logging or transport. |
| POST /api/review/preview then /api/review/creation | proposal_id, action (remember or reject), preview and confirm. Send empty preview and false first, then the returned digest and true. |
| POST /api/review/creation/batch | proposal_ids (1–20 full local IDs), preview and confirm. First response is a one-element array with confirmation and displayed proposals. Resubmit in identical order with preview set to confirmation and confirm true. Approval only. |
| POST /api/review/undo | review_id and confirm true. Only the exact current local creation decision can be reversed. An approved memory is archived. |
| POST /api/memory/correct | id, previous, replacement and confirm true. Local unreviewed standalone technical content only. Existing writer preserves versions, marks dependencies dirty and checks holds. Reapply a prior sentence as a new correction to restore it. |
| POST /api/provider/pause | paused and confirm true. Audited, persisted in meta.provider_recall_paused. Reversible with the opposite state. |
| POST /api/capture/pause | paused and confirm true. Audited, persisted in meta.proposal_capture_paused. Blocks new and recurrent staged proposals inside proposal_tx. |

Use Reports in the web client or the native buttons for these controls. The provider checks pause in its read transaction before recall, logging and prefetch. This affects Blood provider retrieval only. Direct tools, background capture, episodes and external Hermes services have separate lifecycles. Integrators that bypass proposal_tx must consult proposal_capture_paused(db) inside their write transaction to honor this pause. Preserve the provider guard when merging adapter changes, the package FFI symbols and the dashboard argument in main.

The map is a deterministic illustration grouped by memory kind. Animation does not represent live neural or agent activity. Only stored edges are drawn. Latest recorded selection is distinct from actual use. There is no demo fallback, live stream, per-client replay, semantic map search or performance certification. Search is limited to the current operator snapshot. Text starts hidden in the map. The rest of the operator library can display full content. Mobile projections apply the existing technical, unprotected, unscoped eligibility filter before totals, links, speech and prompts. Their data can differ intentionally from the Python owner views.

## Verification and gaps

All 30 viewer paths at eb94fb5 matched the d084c8c pinned source. The audit ledger tracks the remaining partial projections. Tests use disposable databases and a private browser profile. From blood/ with Blood 0.0.19, the prepared SQLite library and CORTEX_SRC set to the pinned checkout, run each command separately under the shared build lock when applicable.

```sh
blood check --all-errors
blood build --release -o cortex-bin
python -B tests/parity/viewer.py --browser
python -B tests/parity/viewer_sessions.py
python -B tests/parity/viewer_native.py
python -B tests/parity/password_reset.py
python -B docs/parity/file_audit.py
sh clients/macos/build.sh "$(mktemp -d)/Cortex.app"
```

No full dashboard visual parity, Basic auth, hosted review copilot, remote actions, Telegram delivery, automatic judge, destructive administrative routes, complete conflict or inference workflows, full digest prose, alias mutation, accessibility certification or fidelity for every console projection. Watch questions are abbreviated and voice normalization is approximate. Native app controls need a manual usability pass. Tests exercise the compiled Swift transport and the Blood backend separately from rendering the window.

### Local run on macOS arm64

Blood 0.0.19 check and release build succeeded. The four focused test files above passed. The browser exercised bearer unlock, masked map search, zoom, reduced motion, source details, history, link navigation and lock at 390 and 1200 pixels, plus cookie login, phone sheet, timeline and Pulse. The session fixture checked Python-issued cookies and Python verification of Blood cookies, reset during service, missing credentials, expiry, throttling, CSRF refusals, pause and resume, stale corrections, recorded trace counts, batch proof rejection and replay-safe undo. The Swift fixture used the app transport against an isolated Blood process. The app bundle passed plist lint and ad hoc signature verification. The evidence ledger matched 427 rows.

Initial Chrome navigation timed out. A disposable mock keychain and direct startup URL resolved it. The first write and provider fixtures hit the macOS temporary-directory symlink, fixed by resolving the fixture DB path. The initial Swift explanation request percent-encoded a hyphen, fixed by preserving allowed ID characters. No full system suite or live profile was run.
