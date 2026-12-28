# Local privacy boundaries

This work targets disposable, private v34 stores. The launch host selects the
owner's database. A prompt, project name, browser header or model argument
cannot grant a different identity. The native clients do not support
authenticated multi-user switching.
The launch host can bind an exact project with `CORTEX_BLOOD_PROJECT` for
attention queries and single-record operator changes. A project-bound
correction, archive, restore or link checks the exact local scope on each
record. An omitted binding only permits unscoped changes. This setting is
trusted process configuration and must never come from a model argument.
For adapter records, use the exact launch channel in `CORTEX_BLOOD_CHANNEL`
when correcting, reverting, archiving or restoring. Supplying both a project
and a channel for those operations is refused.
Isolate owners in separate private stores and restart the viewer with
a fresh token when changing stores.

## Operator interface

Run from the Blood directory with an absolute path to a private synthetic DB.
Successful commands emit one JSON object. Refusal exits 1 with empty stdout.
Commands are deliberately absent from MCP discovery and the HTTP client.

| Arguments after `./cortex-bin --privacy DB` | Effect |
| --- | --- |
| `status` | Aggregate holds, due dates, suppressions, expiry, tombstones, receipts and pause state |
| `pause`, `resume` | Set or remove the persistent pause marker. Any value means paused |
| `hold DATE ID ...`, `release ID ...` | Atomic exact-ID changes. Review dates never auto-release. Release retains the pin |
| `suppress DATE ID ...`, `unsuppress ID ...` | Atomic state, history and suppression ledger updates. Lifting restores active state like Python |
| `expire` | Explicitly lift due suppressions except held rows |
| `policy ID ACTION GRANT` | Audit an existing local memory under v3. Use recall, derive or export and a matching grant or `-`. A decision is evidence only |
| `redaction ID`, `scrub ID` | Reconstruct fixed named placeholders from already-sanitized memory text or remove its memory receipts. No arbitrary label or raw secret arguments |
| `delete ID` | Preview a local memory and its dependencies |
| `delete ID --confirm ID DIGEST` | Irreversible logical deletion using the exact preview. No protection override |

Dates use midnight UTC in YYYY-MM-DD format or `-` for no deadline.
Batches accept up to 100 dated IDs and reject duplicates or partial success.
Hold reasons and authority are fixed to user request and user. The CLI does
not install an expiry timer. A caller can archive or suppress for reversible
forgetting. Permanent deletion has no undo. It keeps a deletion ledger with
a SHA-256 digest and NULL preview. Existing deletion IDs are never overwritten.
The separate `--erase` subject plan still needs CORTEX_RTBF_SALT and exact
confirmation, targets active/cold matches only and preserves legal holds.
The token binds path, mode, selected bodies, state, timestamps, entities,
dependency counts and block status. It is neither authentication nor a digest
of every dependent byte. Unknown downstream dependents and successors block
a partial deletion. Backup copies, WAL recovery, detached exports, arbitrary
JSON references and physical media sanitization are outside this certificate.

## Adapter contract

* Call `privacy_open()` inside the operation's SQLite transaction before
  capture or reading cached state. This SQL predicate uses the meta table.
  Owner maintenance and privacy commands remain available during pause.
  Older Python clients, the independent TSV log and unrelated operator
  diagnostics do not observe this marker.
* Use `privacy_local()` for unqualified standalone local mutations,
  `privacy_candidates(sql)` on the existing FTS and feature templates
  before their cap, and `provider_fence()` or `direct_fence(db,false)`
  with alias m before rendering. The latter include `privacy_source()`.
  Withhold dirty and dependency-backed records until an adapter can establish
  access to the full ancestry. Scope metadata cannot be inferred from text.
  The existing explicit channel path still requires a trusted launch binding.
  Global feature statistics and BM25 are shared within a store.
* Check `refused_write(scope,id,body)` and `protected_class(body)` after
  decoding and before capture or rendering. Store grants are per class and
  per operation. Legal and third-party content is no longer ordinary technical
  prose. Relationships retain the explicit relationship grant. The versioned
  policy diagnostic follows the reference's first domain ordering. It is not
  a replacement for the mixed-class write veto. No provider auto-grants.
  Legacy receipt recovery recognizes API, AWS, GitHub, Google, JWT, private
  key and Slack placeholders only. Refusal persists an aggregate counter.
* The IPv4 loopback viewer accepts a bearer token or a local password session. It checks Host,
  Origin and duplicate headers and rejects forwarded identity. Leave review
  writes off unless the operator explicitly enables them. With `--allow-review`,
  the operator may also see and correct unpublished, unscoped technical
  records created by the local Blood writer. History checks reject unrelated
  versions, secrets and nontechnical content. This does not grant mobile
  clients or providers access to those records. The graph uses
  eligible local rows and only edges between visible endpoints. Mixed stores
  get projected counts and no global reports or review queue. Full diagnostic
  reports require the entire visible set to fit, including history and proposal
  checks. They remain private operator diagnostics, not a public API.
  Authentication is required even for unsupported trace paths. No remote
  listener, reverse proxy trust, live trace subscriptions or TLS was added.
  A private remote adapter needs independent transport authentication and
  per-subscription reauthorization before sending any events. No event
  stream should forward diagnostic stderr.
* Viewer responses are no-store. The server pins an open database handle,
  checks for file replacement, permissions and changes during reads. The
  browser clears data on lock, hiding, failed requests and changed snapshots
  at its next five-second check. This is bounded polling, not instant recall
  of already delivered bytes. The browser UI and remote transport were not
  exercised here.

## Evidence

The 14 assigned Python files are identical from d084c8c to eb94fb5. Main's
schema creation now rejects unknown context modes, consistent with the
existing stricter native migration. The independent pinned oracle remains
unchanged. No SQLCipher-positive build, live profiles or deployment tests.

With the pinned toolchain directory in D, the prebuilt pinned SQLite static
library in the ignored native library directory and a fresh synthetic temp
root, reproduce the focused checks from this directory.

```sh
export PATH="$D/bin:$D/pinned/bin:$PATH" CORTEX_SRC="$D/ref" TMPDIR=/private/tmp
serialized() {
  "$D/pinned/bin/python" -c '
import fcntl, subprocess, sys
with open("/tmp/cortex-blood-port-build.lock", "a") as lock:
    fcntl.flock(lock, fcntl.LOCK_EX)
    sys.exit(subprocess.call(sys.argv[1:]))' "$@"
}
serialized blood build --release -o cortex-bin
serialized python -B tests/parity/privacy_suite.py
python -B docs/parity/file_audit.py
(
  cd ..
  tmp=$(mktemp -d)
  HOME="$tmp" HERMES_HOME="$tmp" CORTEX_HOME="$tmp" CORTEX_LIVE_DISCOVERY=0 \
    CORTEX_SEMANTIC_WEIGHT=0 CORTEX_MODEL_DIR="$tmp/missing" CORTEX_PYDEPS="$tmp/missing" \
    python -B -m unittest tests.test_migrations.ContextModeTests
  rmdir "$tmp"
)
```

The first default-Darwin-temp run failed on write, lifecycle and MCP paths
that passed /var directly to SQLite NOFOLLOW. The updated entry points use
the existing system-alias helper. The focused run uses /private/tmp to keep
unrelated legacy tools on canonical paths. The audit covers 427 inventory
rows, not a claim of end-to-end parity.

Recorded results on this branch with Blood 0.0.19 and the pinned static SQLite
library were a successful release build, 15 passing focused checks, 427 matching
audit rows and one passing main migration test. The checks include 264 rule
projections, 103 SQLite refusal cases, cache revocation after a project change
and deletion, authenticated loopback requests and denial after store replacement.
The generated viewer script passed Node syntax checking. These results do not
establish pixel behavior or browser timing.

The follow-up with the default Darwin temp root passed privacy, consent,
erase and audit. The MCP suite advanced past initialization and caught a
stats mismatch. Stats now renders the original path spelling while SQLite
opens the canonical alias. The default-temp MCP rerun passed, including the
directory replacement test. To repeat the alias checks in a fresh shell with
the same D, PATH, CORTEX_SRC and serialized function, leave TMPDIR at the
system default and run the following.

```sh
for case_name in privacy consent erase surfaces audit; do
  serialized python -B "tests/parity/$case_name.py" || exit 1
done
```
