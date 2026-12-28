# Native headless service

The entry point is `cortex-bin --rust-service` followed by the combined Rust argv. The prefix keeps existing operator commands and MCP syntax intact. Integrators should dispatch the raw vector including the prefix to `service_main` before operator argument expansion. If the returned launch vector is populated, dispatch it through the existing dashboard command. Provide ServiceIO, Loopback, SQLite, CueRegex and std.os.Libc. Keep the service_io.c link and symbols from package.blood alongside any sibling additions. All routing, JSON, query selection, framing, session decisions, throttling and rendering run in Blood. The platform adapter supplies POSIX sockets, files, signals, time and platform cryptography. The service needs neither a GUI nor a Python process.

## Disposable first run

Run in blood/ with a built binary. The example creates a new private local store. Each invocation is an independent process.

```sh
home=$(mktemp -d)
export CORTEX_DB="$home/demo.db"
./cortex-bin --init-db "$CORTEX_DB"
./cortex-bin --rust-service status --json
CORTEX_BLOOD_WRITES=yes ./cortex-bin --rust-service remember 'The harbor project uses an amber lantern for navigation.' --kind decision --json
./cortex-bin --rust-service recall lantern --limit 3 --json
./cortex-bin --rust-service sleep-status --json
./cortex-bin --rust-service pulse --once --ascii
./cortex-bin --rust-service dream --follow
```

For noninteractive readiness use the exit status and `health.readable` on `status --json`. Exit 0 is success, 1 is no recall hit, 2 is usage or no FTS tokens and 3 is unavailable. JSON schema version 1 is independent of the store schema. Global `--db PATH` wins over CORTEX_DB. CLI and terminal defaults then try HERMES_HOME/cortex/cortex.db and the shared HOME/.hermes/cortex/cortex.db. Use absolute paths and owner-only regular files. Read operations open fresh read-only SQLite connections with a five-second busy timeout. Polling closes each snapshot before sleeping. Ctrl-C stops the watch. A piped unreadable view fails once.

The explicit trusted operator write uses the existing native direct_write transaction on a private v34 database. It preserves the CLI provenance, unreviewed state, credential refusal, restricted kinds, technical-text checks, versions, FTS and memberships. The schema-1 success note follows the Rust wire format. No writer executable is spawned. Writes are off unless the launch opts in, and disabled in a channel. There is no implicit create or migration. Lexical recall is the local operator inspection surface. Harnesses should continue to use the audience-aware provider lifecycle for bounded injection and feedback per docs/INTEGRATION.md. A successful lookup alone provides no evidence of helpfulness.

## Optional shared dashboard

With CORTEX_PYTHON_UPSTREAM unset, pass a fresh 32 to 128 character lowercase hex token as CORTEX_VIEW_TOKEN in the launch environment. Keep it out of URLs, logs and shell history.

```sh
viewer_token=$(openssl rand -hex 32)
CORTEX_VIEW_TOKEN="$viewer_token" ./cortex-bin --rust-service serve --bind 127.0.0.1:8090 --db "$CORTEX_DB"
```

For an interactive client generate and retain the token in the launcher and give it to the client through a private channel. The example keeps it in the local shell variable viewer_token. The server selects the shared `--db PATH dashboard --port PORT --no-open` command, with review disabled. Leave CORTEX_DASHBOARD_AUTH_FILE unset for a bearer launch. Sibling UI work belongs in that shared viewer. No menu bar, browser launch, UI copy, password file or upstream is needed. The shell at / and /viewer.js is public. Send Authorization: Bearer TOKEN on reads. The launch disables review mutations.

| GET | Client interpretation |
| --- | --- |
| /health | Fresh connection, store schema and count. The revision is local to this connection. |
| /api/snapshot | Shared graph and activity projection, up to 1,000 memories and 4,000 internal edges, plus bounded reports. |
| /api/pulse?cols=40&rows=6 | Schema-1 aggregate status and usage buckets, each dimension clamped to 1–80. |

Poll one request at a time. On disconnect or 503, mark the view stale and retry health with backoff. After recovery fetch a complete snapshot. On 401 reacquire the launch credential. A restart retains the database and does not persist the bearer. There is no event stream or UI-specific reconnection logic here.

## Rust HTTP mode

Without CORTEX_VIEW_TOKEN, `serve --bind 127.0.0.1:8090 --db PATH --assets DIR` runs the static and cookie-compatible daemon. Pass `--bind 127.0.0.1:0` in this mode to select a free port. Read the assigned address from the startup line on stderr. The shared bearer viewer needs an explicit nonzero port. The cookie daemon accepts standard private dashboard-auth.json beside the database or CORTEX_DASHBOARD_AUTH_FILE. A missing explicitly configured file, invalid file, or disappearance after authentication was configured fails closed. Without any configured or discovered file, the Rust open mode allows aggregate pulse and health. This mode has no local graph endpoint. Host defaults are localhost and 127.0.0.1 for owned routes, overridable via CORTEX_DASHBOARD_ALLOWED_HOSTS. GET /api/auth/status, signed session cookies, Basic, and verified POST login, logout and change-password are supported. Password change uses native owner-only atomic compare-and-swap with a fresh secret and incremented session version. Each request rereads the files so SIGHUP needs no cache invalidation. SIGTERM and SIGINT finish the current request.

Only an explicit CORTEX_PYTHON_UPSTREAM=http://127.0.0.1:PORT enables forwarding of unowned paths. This forwards credentials to that trusted local endpoint and delegates its authorization and host checks. Never point it at an untrusted endpoint. Without it the daemon returns snapshot unavailable. Input is bounded to 32 KiB of headers and 2 MiB of body, auth JSON to 16 KiB, assets and upstream bodies to 8 MiB. The upstream has a five-second deadline including the body. A failure gives 503 and no synthetic data.

## Scope and evidence

The 38 rust-service inventory rows cover the workspace, combined executable and CLI, store, terminal and HTTP crates. At main eb94fb5 the Rust implementation matches d084c8c95. The two Rust test changes fix executable discovery and temporary directory uniqueness. The paired tests use the pinned binaries and disposable stores only. The minimal SQL test reads the current main contract. The native persistence case uses an empty executable search path.

On this Mac D is the prepared read-only toolchain directory in the handoff. Use a fresh checkout with the pinned static SQLite archive in .native-lib and run from blood/. The debug directory name is the legacy fixture lookup location, here linked to the existing pinned release artifacts.

```sh
export PATH="$D/bin:$PATH" CORTEX_SRC="$D/ref" ORACLE="$D/target/release/cortex-cli"
mkdir -p .blood/rust-target
ln -s "$D/target/release" .blood/rust-target/debug
locked() {
  python3 -c 'import fcntl,subprocess,sys
with open("/tmp/cortex-blood-port-build.lock","a") as f:
    fcntl.flock(f,fcntl.LOCK_EX)
    sys.exit(subprocess.call(sys.argv[1:]))' "$@"
}
locked blood check --all-errors
locked blood build --release -o cortex-bin
for test in service terminal_view headless lexical rust_http; do
  locked "$D/pinned/bin/python" -B "tests/parity/$test.py" || exit 1
done
"$D/pinned/bin/python" -B docs/parity/file_audit.py
git diff d084c8c95 eb94fb5 -- rust
```

Remaining gaps include Rust library ABI and unexposed helper queries, some malformed argv and SQLite diagnostics, unusual timestamps and Unicode edge cases, arbitrary writer subprocess behavior, arbitrary run labels, continuous interactive terminal recovery and stress. HTTP is serial IPv4 loopback on unprivileged ports, with one request per connection. No public bind, TLS, implicit forwarding, trusted-proxy client partition, concurrent serving, keep-alive pool, file cache, chunked request uploads or general chunk extensions/trailers. Standard auth files use 310,000 iterations and 16-byte salts. Throttling is shared across local clients. Linux, packaged installation, live profiles, real Hermes integration, visual quality and retrieval benefit have not been tested here.

## Local validation record

On Apple Silicon with Blood 0.0.19, the release build and service fixture passed. The paired run verified native initialize/write/recall across process boundaries, watch interrupt, one-shot TTY color, absent optional Sleep tables, bearer dashboard restart, ephemeral HTTP ports, asset headers, signed and expired sessions, Basic login, password rotation, throttling, selected proxy headers and cookies, HTTP/1.1 chunks, upstream timeout and subsequent recovery. Existing suites compared 42 one-shot terminal cases and 13 complete pulse responses, plus headless status, lexical recall and memory detail. The evidence audit checked all 427 rows, including the 38 service paths.

Initial checks exposed a Darwin /var alias failure during initialization and recall, a blocked pseudo-terminal fixture with a full grid, and an invalid HTTP/1.0 chunked fixture. Initialization and recall now use the existing Darwin path normalization. The TTY fixture uses a small grid. The forwarder requires HTTP/1.1 for chunked responses and the paired upstream sends that version.
