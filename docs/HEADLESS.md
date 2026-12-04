# Running the Cortex brain headlessly

The brain is a normal web app served by `app-macos/server.py`. The macOS window
is only one client. On a headless Linux box you run the same server and open
`/brain` from any browser.

## Start it

```bash
cd /srv/cortex
python3 -m venv venv
venv/bin/pip install -e .
export CORTEX_APP_DIR=/srv/cortex
export CORTEX_APP_DB=/srv/cortex/cortex.db
export CORTEX_APP_STATIC=/srv/cortex/app
export CORTEX_APP_HOST=0.0.0.0
export CORTEX_APP_PORT=8787
export CORTEX_APP_TOKEN="$(openssl rand -hex 24)"
exec venv/bin/python app-macos/server.py
```

Open:

```text
http://SERVER:8787/brain?token=YOUR_TOKEN
```

The first request sets an `HttpOnly`, `SameSite=Strict` cookie and redirects to
`/brain` without the token in the URL. All `/api/*` calls and the SSE feed then
use that cookie.

If `CORTEX_APP_TOKEN` is unset, the server is unauthenticated. The server
refuses to bind a non-loopback host without a token, so exposing it requires an
explicit `CORTEX_APP_TOKEN`.

## systemd

```ini
[Unit]
Description=Cortex brain server
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=cortex
WorkingDirectory=/srv/cortex
Environment=CORTEX_APP_DIR=/srv/cortex
Environment=CORTEX_APP_DB=/srv/cortex/cortex.db
Environment=CORTEX_APP_STATIC=/srv/cortex/app
Environment=CORTEX_APP_HOST=127.0.0.1
Environment=CORTEX_APP_PORT=8787
Environment=CORTEX_APP_TOKEN=replace-me
ExecStart=/srv/cortex/venv/bin/python /srv/cortex/app-macos/server.py
Restart=always
RestartSec=2

[Install]
WantedBy=multi-user.target
```

Binding to `127.0.0.1` plus a reverse proxy is the safer default. If you expose
it directly, use a firewall and a private network such as Tailscale.

## Agent events

The server writes `~/.cortex/live.json` with the loopback event URL, token, and
pid. A Cortex engine running as the same user discovers it automatically, so
recall/write/link/prune events reach the brain without configuration.

If the agent runs on a different machine:

```bash
export CORTEX_LIVE_URL=http://brain-host:8787/api/events
export CORTEX_LIVE_TOKEN=YOUR_TOKEN
```

The event contract carries identifiers, scores, timings, and a truncated query
hash only. It never carries memory text or query text.

## Ports and paths

| Variable | Default | Purpose |
| --- | --- | --- |
| `CORTEX_APP_HOST` | `127.0.0.1` | bind address |
| `CORTEX_APP_PORT` | `8787` | HTTP port |
| `CORTEX_APP_TOKEN` | empty | web/API bearer token |
| `CORTEX_LIVE_TOKEN` | `CORTEX_APP_TOKEN` | event ingest bearer token |
| `CORTEX_APP_DIR` | `~/Cortex` | DB, static app, sandbox |
| `CORTEX_APP_DB` | `$CORTEX_APP_DIR/cortex.db` | snapshot DB |
| `CORTEX_APP_STATIC` | `$CORTEX_APP_DIR/app` | static web app |
| `CORTEX_APP_SOURCES` | `$CORTEX_APP_DIR/sources` | collector sources |

## Verify

```bash
curl -H "Authorization: Bearer YOUR_TOKEN" http://SERVER:8787/api/health
curl -H "Authorization: Bearer YOUR_TOKEN" http://SERVER:8787/api/summary
```

The static assets themselves are public; the memory APIs are not.
