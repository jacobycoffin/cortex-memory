# Contract differences

**Request only, not an answer.** Run `python3 -B docs/parity/capture_pruning_request.py` with the pinned `CORTEX_SRC`. This standalone check observes serialization on the actual uncredentialed CLI before its refusal. It blocks socket creation and both transports, never supplies a reply, compares the Blood metadata preview (content deliberately excluded) to the CLI candidate, and verifies the Python failed run and absence of judgments. [Captured request](pruning-request-only.json) is a JSON serialization, not a wire exchange. For the same fictional `fiction-01`, the default chat path sends a relevance score of 0.164721 with 14 evidence keys; the supplied Jev record had 0.1 with four keys. Do not attach the Jev reply to the other input or treat this as a reason to call either provider.

**Edge recovery on a disposable copy.** On explicit schema upgrade, proof is derived from existing vault links, replacement IDs, structured conflicts or shared successful use. No similarity evidence is invented. `edge_upgrade.py` compares complete edge rows and decoded evidence except generated identifiers and times, checks uniqueness on repeat, and injects both ignored and aborted inserts. Credentials in selected identifiers abort the transaction. The comparison covers ordinary identifiers and distinct task dates. The native query orders duplicate task uses by latest source use; Python DISTINCT ordering on duplicates is not guaranteed. Noncanonical/oversized identifiers can refuse migration. SQLite date parsing is not full Python ISO parsing; invalid or submillisecond timestamps can withhold conflict evidence instead of assuming overlap. No general historical upgrade claim.

**Upgrade scope fence.** `cortex_schema.py` resets an unknown context mode to standalone, dropping the scope, versions and other requirements. Explicit native migration of a private copy instead fails without changing the store. `upgrade.py` compares valid scoped metadata, then simulates a legacy value and checks byte-for-byte rollback. Do not use migration to infer a missing audience.

**Restore identity.** `tests/parity/core_restore.py` presents a backup naming the northern telescope by full ID but describing the southern one. Python pins and promotes the north record anyway. Blood counts this as missing. `--read-db DB core-restore-plan TEXT` accepts a v1 payload, full export or simple Markdown records as an argument (8192 bytes, 64 entries), rejects truncated documents, ambiguous brackets and inconsistent visible IDs or text rather than falling back after a damaged fence, and reports only matched/missing entry counts and distinct pin targets. Content matching covers printable ASCII against normalized active, approved, eligible technical rows. No pin, promotion, file read, restore token or change of authority.

**Transport control.** `pruning_transport.py` does not select a different pruning engine or supply any answer to a CLI. Even when the admission engine is Jev, the pinned CLI fails for absent chat credentials and persists a failed run (one candidate, no decisions). Blood records the same failed shadow run and exits 2 with empty stdout. Explicit transport or batch overrides remain unsupported and refuse without writing. The Python chat parser separately rejects the recorded Jev reply.

**External MCP seed.** The pinned `scripts/benchmark_mcp.py` creates unreviewed rows from `synthetic_benchmark`, not direct MCP writes. With 32 such rows Python returned the expected content for 16/16 queries; Blood withheld it for all 16. Do not treat that as a latency win. `mcp_workload.py` checks that premise before each arm, then repeats in separate, explicitly approved disposable fixtures. Both hit 16/16 after approval. No change to production membership rules; the paired direct-write ABBA measurements use a different provenance.

**Recent on phone.** Python returned three unreviewed rows in the synthetic list; the native route returned zero. After explicit approval both projected three. Restricting one to a channel left Python at three and Blood at two. Native Recent is an authenticated, technical, provider-eligible subset of the 1,000-row operator window, not a mobile exposure of the full dashboard. Bare Recent omits confidence. Query views include it and filter links through the same eligibility window. Previews cap at 140 characters. `viewer.py --browser` compares rendered labels, text and footer against the pinned list renderer; no visual or full phone-app equivalence claim.

**Headless service.** The [service interface and test record](RUST_SERVICE.md) describes the separate `--rust-service` entry point. It reuses the native writer under an explicit write grant and offers a loopback daemon with signed sessions, opt-in forwarding and bounded timeouts. A bearer launch shares the read-only viewer. Earlier limitations below about cookies, forwarding and one-shot terminals describe the original operator entry points.

**Snapshot delegation.** With a reserved, non-listening loopback upstream, both pinned Rust servers returned 503 for authenticated `/api/snapshot`; the native viewer answered 200 with its own empty synthetic snapshot (`rust_http.py`). No upstream, forwarded credentials or cookie session support is implied by matching pulse responses. The same fixture then starts the actual pinned Python dashboard on disposable loopback. Its memory-detail and missing-ID responses matched both Rust proxies and Blood locally. Other proxy routes, forwarding, cookies and upstream failure behavior remain open.

**Impact previews.** In `forget_impact.py` Python scripts persisted preview envelopes in disposable copies. Native period/entity counts are not authorization to forget. After channel restriction, Python still matched three entity rows and Blood matched two. The diagnostic creates no envelope or action token.

**Model-backed CLI boundary (P-CLI-01).** `tests/parity/policy_grid.py` only exercises code-owned numeric policy functions. For example a non-cold archive choice becomes cool; missing answers keep the memory. Those are unit inputs, not evidence that any model chose that action. `pruning_cli.py` starts from proposals, so even matching subsequent CLI effects cannot establish how a nonempty judgment was obtained. No System One probe is authorized. A valid offline comparison requires a pre-existing, approved, synthetic nonempty exchange with model and question versions, the matching synthetic candidate state, and its original response. Exclude all credentials and personal data. Match the request before replay; compare the selected branch, CLI status, report and ledger on disposable copies. Missing or mismatched input must leave the gate blocked.

**Recorded shadow, not default chat.** The approved fictional Birchport recording is now tracked in `tests/parity/fixtures/jev-birchport/`. `jev_recorded.py` checks its SHA-256 against the supplied digest, the raw reply against the embedded digest, question and policy versions against pinned Jev, and the emitted request against the original JSON. The pinned CLI does not select Jev for `auto-judge --prune` (cli.py:600); it uses the chat default of relevance_pruning.py:56. Nor is the supplied candidate a fresh selector result: its four activity fields and 0.1 relevance are supplied, not measured. The test validates the actual selected memory before injecting that score snapshot and the recorded Jev transport. Blood's second build replaces one empty input at the same CLI boundary with digest-checked test data. It checks local eligibility, activity, age, ID, content, state, kind, importance and edge count, then evaluates the recorded answers through native policy. Both arms record the proposed cool, not the raw archive, and leave the active memory untouched. Run/decision IDs and timestamps are presence/linkage checks; evidence JSON is compared decoded. The release has no replay switch. It matches an empty enabled pass and records a failed run for missing default chat credentials. The test build is **not** evidence of a populated default chat pass or general provider support. No external request is needed or permitted to reproduce this test.

**Cache and session previews.** A clocked aggregate count is not a cached authorized answer. Blood invalidates on the reader's SQLite data version and fails closed on a changed revision during the operation; it does not return the old count. Session bonuses are previews only; a same-session access recorded for another audience, an unreviewed or revoked fact, or missing channel metadata cannot supply recency. The project scan reports counts only and never applies scopes. These diagnostics do not widen provider read or write authority.

Privacy-first review (card direction 380): Python `review approve-all arch --limit=1` approved arch, basin and cabin. Blood rejects blanket requests and unconfirmed multi-approval. Single approval and explicit rejection still resolve unique prefixes. Use `review preview-approve ID ...` and then `review confirm-approve DIGEST ID ...` with the same full IDs, order, store path, effective limit and reason. The digest checks freshness, not identity or authorization. Only explicitly named local standalone technical candidates qualify. A limit bounds the selection; it never selects additional rows. Any outstanding legal hold blocks the batch because proposals lack an authoritative hold mapping. Confirmation rechecks under the write lock and verifies each resulting memory and ledger before commit. No implicit queue approval, even if the queue later grows. See `tests/parity/review_cli.py`.

`--anchor [--at YYYY-MM-DD] TEXT` and extraction previews retain the original phrase alongside a UTC calendar date. Technical input only, up to 8192 bytes, no writes. English ASCII word boundaries, not general Unicode; no timezone conversion for explicit timestamps. Like Python a shifted month without the original day falls back to 28, even in a leap year. A failed calendar preview cannot erase an extracted fact.

`--plugin-drift --repo ABS --deployed ABS [--limit N] [--samples N]` compares explicit owner-controlled snapshots; no default paths, implicit install inspection, execution of inspected modules, copy or restart. Flat regular `.py` files only, up to 1024 per tree and 1 MiB each; no symlink components, hardlinked modules, controls, group/world-writable snapshots or negative limits. Inputs must be quiescent; this is not an atomic snapshot or a symbol-level comparison. Like Python, compares the first 16 hex characters of SHA-256. Not an authenticity check.

**Built-in remove: manual review only.** Matching content is not authority, even for a single reviewed built-in in the same session. The event exits 1 without output or writes. Require independent authorized review for any archival. `tests/parity/builtin_event.py` checks SQLite data_version and serialized state, including duplicate text, protected and pinned rows. Python archives both a reviewed match and an unrelated scoped pin on isolated fixtures.

## Owner-approved offline policy — 2026-12-23

Supersedes ALL pending/unsigned statements below and earlier task holds. Jacoby approved these rules and safer behavior over reproducing Python privacy defects. Record each divergence with a regression test. Approval is not a passing test or permission to deploy, delete real data, migrate a live DB or share anything.

- P-SEC-03: permanent erase includes associated FTS text and vectors in the same transaction. Include counts in preview and content-free receipt. Preserve holds and unrelated rows. Test rollback, restart, ID reuse and isolation. Not a claim of physical erasure from backups.
- P-PROV-03: record minimal trusted per-access channel context for new sessions. Require matching authorized audience for continuity and current record visibility. No fallback to unlabeled legacy sessions, including query text. Preserve otherwise-authorized global memories.
- P-CLI-03: no channel means no channel-restricted items in briefs. Caller-provided text cannot grant scope. Test omitted, wrong and authorized channels.
- P-REL-03: recommend only after a pair of successful executions with both distinct nonempty task descriptions and distinct nonempty session IDs. Failures may inform warnings, never count as wins. Keep diagnostic statistics separate.
- P-SYNC-03: legacy v1 verify only. New version must bind origin and audience, require local review before import, reject missing or ambiguous scope and never widen visibility. Test tampering, replay and refusal without side effects on disposable fixtures.

Existing P-SEC-01 credential rejection still applies. Compare against both reference and approved policy; do not weaken the 51 checks. Continue the remaining port. Integrate the experimental recall work from teknium/blood-recall-lab ca1bfce behind a separate offline mode with real adapters and paired baselines, not test-only fixed scores. Measure matched semantic+graph retrieval as well as model-off. No live activation.


`history_rank.py` also isolates ID-only supersession without an edge or end date. Planned operator diagnostics apply Python’s 0.35 demotion. Direct current searches withhold the old record altogether rather than returning the second, superseded result. `--read-db DB dispute-summary ''` reports aggregate open pairs and distinct member count only, not dispute reasons or opposing identifiers.

## Run 256 — explicit offline paths

- `--db DB search QUERY --as-of DATE` also accepts `--historical` with an explicit date. ISO date or time to microsecond precision, with UTC or explicit offsets through ±14:00. Validate the original calendar day before converting to UTC. Python returns both versions on the supersession fixture, even a future version in 2017 and both versions before either was valid. Native compares the top valid result and excludes out-of-window rows from both candidates and graph votes; membership must still be active. No claim of matching all scores, lower results or undated historical requests. No such grant to MCP.
- `--batch DB rewrite QUERY` previews the operator-only retrieval aid. Launch as for batch begin with explicit session, channel and write opt-in. `CORTEX_BLOOD_REWRITE=yes` applies it to batch retrieval only. The aid queries at most eight eligible, labeled accesses and adds up to six terms. The ledger keeps the original query. Unreviewed, legacy and revoked inputs are withheld even if Python uses them. ASCII tokenizer only.
- `sleep` advances no work when both reflection model and endpoint are explicitly supplied with a transport-capable budget. No provider discovery, API key handling or network. `--apply` alone remains shadow. Only `--mode apply --apply` enables application. Active adaptive policies and dirty stores still refuse.

## Explicit provider events, runtime and Sleep approvals at 7999f3a

`--provider-event cortex DB add|replace user|memory TEXT` replays a built-in write from a trusted operator. Requires launch `CORTEX_BLOOD_WRITES=yes`, `CORTEX_BLOOD_SESSION` and no channel. No installed hooks or model writes. Both targets only stage proposals. Compare pending rows including assessments and proposal keys, not just counts. Limited to bounded standalone ASCII technical prose, no tool metadata, automatic policy, arbitrary scope, reopening decided proposals or preexisting memory matches. Credential-bearing text writes a content-free refusal only. Remove is **not** authorized by a bare content hash. The pinned provider calls `find_by_content` without a source or audience predicate.

`runtime_path.py` appends an existing Python sidecar once. Blood does not mutate Python import state or load code just because `CORTEX_PYDEPS` names a directory. `bge.py` locates both synthetic Python sidecars and explicitly supplies the trusted ORT library through `CORTEX_ORT_LIB`; the negative event-search control stays lexical.

`709ee8b`, `03741f3`, `101b54c` extend explicit Sleep decisions to single-target state changes, destination-only consolidation, graph creation/reinforcement and absolute edge weights. State changes forbid pins, protection and holds. Graph approvals require both endpoints to pass the provider fence. Stale undo refuses instead of restoring unrelated columns. The paired test checks normalized versions, events, graph evidence and audit snapshots, not automatic policy learning, neighborhood refresh or arbitrary mixed batches. These are offline operator commands only.

## Sleep proposals and cutoff controls at d34b8a9

Only explicit private stores. `proposals skip` is not a dismissal: on a single context, dependency or lifecycle target it sets protection; on an association it denies the link. Native resolves prefixes against one pending snapshot, rejects ambiguous, repeated or missing keys and rolls the entire selection back instead of committing a valid prefix of the list. Undo restores the protection bit only if time and state still match. Connection denial undo never overwrites an unrelated memory change. `--action keep` and `--reason` are compared for ordinary text, not arbitrary Unicode normalization or automatic policy generation.

Only `approve --kind edge_downscale` is batchable. Preview is read-only. Native requires a positive uniform absolute weight no larger than the actual edge and a matching numeric prior; Python accepts stale proposals and treats a zero target as fallback to the current weight. Native verifies all full keys before one commit, including duplicate proposals. Undo is reverse order per full key, checking weight, evidence count and timestamps. No general approval of links, state changes or learned rule compilation inferred from these cases. `consolidate --threshold` accepts nonnegative finite cutoffs and last value wins; the existing feature-index and bucket limits still apply.

Public `search` treats nonpositive limits as an empty result with an empty candidate trace, not the reports’ minimum of one. Signed repeats use the final value. Over 1000 remains unsupported to bound candidate expansion. This change does not alter MCP request bounds or grant any mutation permission.

## Explicit CLI lookup at a984d1e

`--include-archived` adds archived records, not suppressed or tombstoned records. `--evidence-lookup` adds evidence-only FTS hits, not feature candidates or graph links. Graph restart weights still apply to direct hits in both implementations. Both switches are local to a single operator search; they do not override current membership, approval, audience, provenance or validity checks. The fixture compares IDs and scores, not every metadata field. Dated search still requires a date and does not expand neighbors. Indexed model+graph matches the Python top ID at index 7; both return a false positive. The separate lab's abstention is not an approved parity exception.

## Run 255 — offline diagnostics

For operator `traces --jsonl`, `CORTEX_BLOOD_TRACE_REDACT='["goal","queries","memory_id"]'` masks those exact case-sensitive keys recursively, including attached candidates. Without configuration the operator export remains private, not anonymized. Invalid key lists, detected credentials, unresolved duplicate values or more than 256 replacements per row refuse the whole export. The Python CLI has no equivalent switch; `cli_flags.py` compares unmodified JSONL to Python and the configured export to a recursive transformation of that baseline. This does not apply to regular JSON or grant access to new data. Static help is generated from the pinned parser and appends an offline warning; unsupported behavior is not enabled.

## Run 253 — scope and redaction

The public harness fixture uses a named, write-enabled operator launch. Unreviewed writes are tied to their launch, not promoted for general provider use. Access feedback retains the trusted audience. Trace events replace the goal with `[redacted]`, use an empty query list and omit previews; ordinary private usage/access records still carry queries. Opt-in numeric stderr has no IDs except a fresh trace identifier. Operator JSONL on legacy data may contain private content. The experimental lab's index 7 abstention is an algorithm difference, **not** a policy waiver. See [ablation](model_ablation.json).

## Applied in 47e2102

`--erase DB SUBJECT` is an explicit operator preview requiring `CORTEX_RTBF_SALT`.
Only an exact repeated subject and current preview token permit a transaction. Counts
and a salted identifier survive, not the raw subject. No automatic cascade into a
successor is authorized: Python's self-FK discovery treats `memories` as dependent,
including a held successor not listed by `preview`. `erase.py` requires refusal,
then proves success after unlinking the synthetic successor. This is a bounded
active/cold ASCII fixture, not a full privacy audit or a physical wipe.

## Applied in 4ff2a12

P-CLI-03: `surfaces.py` demonstrates a restricted core item is withheld unless the
process launch audience matches; task text and tool arguments grant nothing.
P-REL-03: `contracts.py` retains Python statistics but checks independent wins
before ranking recommendations. It does not enable automatic provider injection.
Sections below describe historical baselines, not current approval status.

## P-SYNC-03: v1 cannot prove visibility

`CORTEX_SRC=../cortex-reference python3 -B tests/parity/federation.py`
exports the same synthetic row through pinned `share_export.export` at a fixed time,
then restricts the row to channel amber and exports it again. Both pass `verify`;
both JSONL and manifest bytes are identical. The row contains only id, kind, text,
confidence and creation time. No receiver can distinguish these cases from the files.
`share_export.py` provides no import oracle. A valid checksum is not authorization.

Recommendation requiring owner approval: retain v1 verification but prohibit v1
admission. Require a new export contract with source and audience evidence, local
review and no widening of source restrictions. This changes interoperability;
no new import path, transport or sharing was enabled.

## P-SEC-01: receipt only versus redacted active record

Reproduce: `CORTEX_SRC=../cortex-reference python3 -B tests/parity/security_oracle.py`.
This test characterizes Python, not a passing Blood security test. It uses an
isolated home and an invented credential shape, checks for absence of the raw
sample in the response and selected tables, and prints counts only.

At d084c8c95, `mcp_server._call_tool` → `CortexService.remember` creates an
active memory, one FTS entry and one version for each of a user sentence, an
agent sentence and the credential alone. `security.sanitize_memory` redacts
that string; the raw credential was absent in the checked fields. P-SEC-01 in
both manifest and plan requires refusal before any memory or index insertion,
with only a receipt retained. A single default write cannot satisfy both.
This changes success responses, IDs, version history and later search results.

Jacoby approved P-SEC-01 (security review), overriding Python parity.
Reject the whole credential-containing entry, even when mixed with useful
prose, before storage or embedding. Keep only a content-free rejection
receipt: no supplied IDs, excerpts, secret-derived hashes or payloads in
responses, logs, history, search indexes, vectors or memory. Rejected
corrections must leave the prior revision unchanged. Test every write surface
with synthetic credential-only, mixed and harmless inputs. This decision
does not certify implementation or authorize activation or real inputs.

## Consent and secret mentions (compatibility limits)

The pinned secret_refusal and consent_gate disagree on bare mentions such
as “token bucket”. Event writes retain harmless mentions as before, matching
secret_refusal, not consent_gate's broad keyword count. Actual value-shaped
matches always take precedence. Work-system matches are refused and multiple
protected classes cannot be authorized by one grant; consent_gate.decide only
checks the primary class. No raw values or hashes in credential receipts.
Consent is an operator assertion, not an argument accepted from an agent.

## P-SEC-03 — owner decision needed before irreversible erasure

The pinned `rtbf.dependent_tables` discovers foreign keys and edge endpoints,
not memory_fts or memory_embeddings. After `rtbf.purge` certifies erasure,
the raw FTS index still returns the synthetic subject's text and its vector
row remains. Normal joined search hides both because the parent is gone.
This differs from physically erasing recall derivatives, including what is
counted in the preview and certificate. Reproduction: erasure_oracle.py.

Recommendation: include the exact matched IDs' FTS and embedding rows in
preview and deletion, count them in the certificate and commit the whole
operation atomically. Refuse the entire operation on a held match or failed
delete. Do not widen the subject match, erase neighbors, change prior backups
or purge any real store. No native deletion implemented pending direction.

## P-PROV-03 — unscoped continuity contradicts namespace isolation

`hermes_provider.py` builds continuity before constructing RetrievalContext.
`continuity.py` picks a previous session across the whole store. Its query topics,
used bodies and global commitment count have no channel check. In the pinned v34
schema `access_log` lacks a channel column. A memory's namespace cannot determine
the original query audience: a shared fact can be used in a restricted turn.
Reproduction: tests/parity/provider_boundary.py. This affects even a greeting.

Proposed exception to byte equality: only resume sessions with an explicitly
matching audience captured from trusted context at access time. Omit unknown or
mixed audiences, including legacy rows, and reauthorize each used record and
commitment on read. No guessing from text or IDs. Requires a decision on whether
to retain channel metadata or suppress scoped continuity altogether. The diagnostic
command is not a provider and must never supply live context.

## Offline provider request subset (not approved as a replacement)

`--provider cortex` is an explicit opt-in private SQLite interface. It does not
read Hermes configuration. It requires operator/automatic approval, standalone
unscoped current primary eligibility, no supersession, canonical/claim role and
technical policy. This withholds even authorized channel-specific rows and some
rows the reference core scores. Diagnostic global preambles, continuity, floor
and prompt compilations never join the request. There is no cross-channel fallback.
The event backend and trusted operator `remember` are separate from proposals.

`memory_stage` is a new proposal-only tool, not a compatible implementation of
Python MCP direct `remember`. Local semantic proposal review does not adopt
arbitrary foreign candidate metadata, edit, promote existing duplicates or
store raw rejected entries. Merge recommendations require separate review.
Repetition of pending input increments recurrence; decided items are not
silently reopened. IDs, provenance, presentation, audit JSON, timestamp format
and exact action envelopes differ. Negative feedback does not infer a target
when a prefix collides or another unknown ID appears. Plain receipts are opt-in;
no linked output hook, automatic positive grading or hidden access writes.
Operator trials audit one request, not a persistent change to enforcement.
Model selection refuses credentials in URLs and query-bearing endpoints.
See [the ledger](../../tests/parity/REQUESTS.md) for per-file omissions.

## Operator lifecycle, security and evaluation limits (not approved exceptions)

* `plan`/`walk` use the default policy and current clock, ISO timestamps and
  deterministic ID tie breaks. No env overrides, fact-family ageing or dynamic
  neighborhood refresh. An explicit protection also blocks walking. A malformed
  protection query or failed audit write rolls back the whole operation instead
  of continuing. Receipt IDs and clocks differ; no receipt pruning. Restore
  requires an intact index; it does not rebuild compacted features. Explicit
  suppression is indefinite; unsuppress removes only its reversible flag.
  Holds use full IDs and fixed user-request metadata; release never unpins.
* Consolidation uses stored v34 features, SQLite lowercase and a 2,500-row
  pool. Stale or absent features, Unicode folding, ties, existing edge weights
  and presentation metadata can differ. Cold-to-cold is not a new transition.
  Undo counts actual changes, not Python's repeated successful no-ops. It skips
  stale or protected members and retains lineage. Not semantic summarization.
* Pruning judgments are local operator inputs for one eligible memory (0.25
  threshold), not predictions. No model calls, strand action or edge removal.
  Scores use current time; evidence rounding can differ near clock boundaries.
  Hash/state drift or a new hold stops application. No scheduler or automatic
  policy change. The operator must review the current ledger before reversal.
* Readiness inspects only private regular files; missing DB fails inspection.
  Only verdict fields are returned. The zero-prefix heuristic is not proof of
  encryption. Replay checks stored SHA-256 against block bytes, not authenticity
  if both are replaced. No new capture, channel retention or injection. Timings
  cover numeric duration fields, not counters, with SQLite rounding. The frozen
  evaluator uses a pinned JSON array, not Python's multi-label JSONL workflow.
  See [residual inventory](../../tests/parity/INVENTORY.md) before integration.
## Surface integration (not approved exceptions)

**MCP core scope conflict.** On the matched synthetic stores in
`tests/parity/surfaces.py`, add an approved active fact scoped to channel blue:
“The hidden cobalt workshop uses a violet lantern.” With no task or channel,
`CortexService.brief()` returns it. `mcp_server.py:core_memories` filters only
by active state. Native `context_brief` excludes it, even when asked about the
lantern. This is independent of legacy continuity. Reproducing the Python output
would disclose a channel-only fact to an unaudienced client. Recommend keeping
the narrower rule; do not treat it as an approved parity exception yet.

* The direct interface is opt-in; log and provider protocols remain distinct.
  Schemas match discovery, not every option. Direct reads filter to current,
  unscoped, primary technical evidence plus local direct records, cap output and
  do not enable archived access or project bias. Counts omit machine paths and
  model telemetry. Direct writes use bounded ASCII hashes, new local provenance,
  no project/entity metadata or embedding, and no provider approval. Forget only
  archives eligible unpinned, unheld unreviewed direct MCP rows (minimum eight
  prefix characters), with a fixed reason. No automatic propagation. Errors,
  initialization metadata, malformed requests and version negotiation can differ.
* CLI search uses that focused projection, not full Retriever dictionaries.
  No historical or evidence override. Plain text assumes current schema, normal
  timestamps and default terminal options; no ANSI panel or dynamic columns.
  Saved filters target validated specs and simple text. Missing or unusual
  Unicode, legacy evidence defaults, formatting, rounding, sort ties, limits,
  invalid JSON and failure exits can differ. Sleep inbox decisions are not wired.
  Consolidation preview persists shadow bookkeeping. Lifecycle aliases use the
  narrower operator rules above. No public native client library or full harness.
* Offline queues use a private SQLite file, semantic entries only, target path
  binding (not cryptographic identity), persistent replay suppression and local
  provenance, not Python's replaceable JSONL and source metadata. Conflicts stop
  replay. Queue status is a one-row array. File replacement and interrupted
  multi-file exports require operator checks. Device names use ASCII; reads
  exclude additional scope, unreviewed, sensitive or inactive rows. Device
  assignments cannot clear or reassign scope. Share requires explicit IDs,
  masks IPv4 even on private networks, refuses ambiguous paths and credentials,
  and returns aggregate counts. Verify bytes with the manifest before use;
  a checksum is not authentication. Import is not exposed.
* The [local viewer](../VIEWER.md) accepts an ephemeral bearer or signed password sessions on loopback. No TLS or external listener. Shell assets are public, data is not. Snapshot limited
  to 1,000 memories, 4,000 internal edges, 50 pending creations. The review hash
  binds displayed rows and action, not an authorization grant. Only an explicit
  review-enabled operator can confirm. The server is serial and not hardened for
  hostile traffic. No remote service claim. See [surface evidence](../../tests/parity/SURFACES.md)
  and the [command ledger](../../tests/parity/fixtures/cli_commands.json).

## Operator integration through 4a9e789

[Positive scenarios, exclusions and reproduction](../../tests/parity/SURFACES.md)
supersede earlier absence statements for the tested command subsets only.
`surface_inventory.py` checks parser names and malformed-option rejection,
not complete flag support. All 58 now route. Unserved model-dependent passes
fail closed; no fabricated provider output or completed stamp. Persisted
weight choices are not native ranking coefficients. The scheduled pruning
comparison covers a real empty run and denial of nonempty unserved work, not
model parity. Sleep uses one transaction rather than separate partial commits.
Explicit semantic, abstraction and edge actions are bounded to supported
sources and transactions. The CLI auth reset produces a reference-compatible
owner-only file. The viewer loads it when launched without an ephemeral token.
History and reports are read-only operator views. The notes scanner is flat,
not general recursive indexing. Queue conflict retention is narrower than
Python's behavior; share verification requires owner-only files and does not
confer permission to import. The reference `share_export.py` has no import
entry point. No new channel storage, legacy continuity injection, new erasure
scope, or parity exception for P-CLI-03.
## P-REL-03: attempts are not successes

`CORTEX_SRC=../cortex-reference python3 -B tests/parity/contracts.py`
uses the pinned `build_tool_workflow` with two synthetic tasks in a single session:
“build a lantern in room 1” and “build a lantern in room 2”. Both inspect steps
succeed, both assemble steps time out. The reference stores separate executions
with the same workflow key and fingerprint. After the second failure the guidance
reader returns **0 successes, 2 failures**. The native operator diagnostic matches.
A separate positive fixture confirms the same session can qualify with two wins.

`store.py:7509` requires two attempts and two distinct nonempty task contexts,
not successes or sessions. `hermes_provider.py:1064` formats those rows under
“Reinforced workflows” subject to budget; it does not recheck success. The test
covers the builder and store, not an injected turn. The written manifest requires
two distinct successful tasks and excludes single-session repetition. Recommend
leaving attempts inspectable but requiring two successes with different contexts
and different sessions before recommending a chain. This is **not approved**.
No provider advice or exposure recording is enabled. Credential refusal applies
before storage, including decoded steps; `contracts.py` also exercises duplicate
IDs, a failing stats trigger, fingerprint overlap and the general fallback.
