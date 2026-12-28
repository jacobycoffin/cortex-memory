# Cortex as a personal memory application

This is the product target for the Blood conversion. It describes intended behavior. The [parity audit](../blood/docs/parity/file_audit.tsv) tracks implementation limits.

Cortex should help people spend less time repeating themselves, correcting recurring mistakes and managing memory. An agent should pick up where the person left off, remember what worked and recognize when an old preference no longer applies.

## One profile across clients

The Blood engine owns durable state, retrieval, learning, policy and revision history. Clients translate input and present the same controls. An authorized profile can serve multiple agents. A new installation starts private and local. There is no cross-device sharing until the owner explicitly pairs or connects clients.

- **Headless** — A server, terminal agent or job can install, configure, start, check health, use memory and manage a profile without a display. Provide scriptable commands, stable structured results and clear error codes. Support stdio MCP and a local service with authenticated access. A missing service must be distinguishable from an empty recall.
- **Native Mac** — A person can set up Cortex, connect local Hermes, see whether memory is active, inspect why an answer used a memory, make a correction and pause learning without opening Terminal. Closing the interface should leave agent memory available. Explain degraded capabilities when embeddings or the service are unavailable.
- **Shared controls** — Both paths support inspecting sources, editing scope, reviewing proposals, correcting facts, managing commitments, exporting, restoring and forgetting. Separate pausing new capture from disabling recall. Explain retention and deletion effects before confirmation.

First use should work without a paid account. Explain what stays local, what the connected agent can see and which optional features would send data elsewhere. Model-backed review and remote services stay off by default. Keep normal recall local and bounded.

## How experience becomes useful

Use the [brain foundations](BRAIN_FOUNDATIONS.md) as design hypotheses. These are behavioral distinctions. A memory may participate in more than one process without copying its contents into separate databases.

| Memory function | Example | Behavior to verify |
|---|---|---|
| Immediate input and attention | A long tool response | Filter irrelevant and sensitive details before persistence. Raw input can expire. |
| Working memory | “For this answer, show every step.” | Apply to this turn and release it afterward. Keep the active context small. |
| Episodic memory | A deployment failed after a configuration change | Preserve permitted evidence, time, project and outcome. A single incident cannot establish a general rule. |
| Semantic memory | The user prefers concise project updates | Retrieve the current supported preference in the right scope. Retain provenance and handle corrections. |
| Procedural memory | A test sequence repeatedly solved a build issue | Learn from independent validated tasks. Recheck prerequisites and downgrade after failures. A procedure grants no permission to act. |
| Prospective memory | “When we next prepare a release, check accessibility.” | Surface the intention when its cue occurs. Track completion, cancellation and expiry. Avoid repeated reminders after resolution. |

**Learning should be low maintenance.** Distinguish explicit preferences from guesses. Use independent episodes and observed outcomes to evaluate a pattern. Repeated retrieval, assistant repetition and silence do not count as confirmation. When evidence is weak, abstain. Ask a concise question when the distinction matters. Group related review items and keep ordinary turns free of grading prompts.

**Context matters.** A person may prefer short status updates and detailed lessons. A direct request for detail takes precedence for that turn. A correction such as “From now on, give me detailed release updates for this project” changes only that scope. Preserve the earlier version for authorized inspection, exclude superseded evidence from normal recall and invalidate stale caches.

**Idle consolidation and forgetting** should link related experiences, propose summaries with sources, detect conflicts and gradually reduce the prominence of stale material. Protect active commitments and pinned evidence. Keep maintenance in shadow mode until quality and regret measurements justify promotion. Support undo for applied maintenance. Explicit deletion must also address dependent summaries, caches, replay and any connected replicas.

## First end-to-end milestone

Use disposable profiles, synthetic data and the [five-event adapter contract](INTEGRATION.md). Run both directions with the same authorized local profile before testing paired devices.

1. Teach Hermes on a Mac “Give me a short summary for project updates.” Complete the appropriate admission or review step. Restart the service and ask a headless client for an update in different words.
2. Verify the answer reflects the preference and its explanation identifies the source. An unrelated user cannot retrieve it. A greeting injects no personal context.
3. Ask for one detailed update. Confirm the next ordinary update returns to the short format. Correct the preference for one project and verify both clients honor that exception after restart.
4. Record a successful workflow across independent tasks, then change a prerequisite. Confirm the agent checks applicability. Create a release intention, complete it on the other client and verify it stays resolved.
5. Pause capture and verify no new episode or inferred preference persists. Forget the test preference, replay the permitted history and confirm no stale copy returns. Exercise backup and recovery separately on disposable data.
6. Repeat without a GUI, remote credentials or a model download. Report missing capabilities accurately and confirm basic local memory still works.

## How to judge progress

Compare the same tasks with adaptive memory, fixed recall and memory disabled. Measure task completion, repeated instructions, correction uptake, inappropriate personalization, missed cues, review interruptions, context cost and tail latency. Report abstentions and coverage together. Check isolation, deletion and rollback independently. Do not promote a build that leaks another user's data or resurrects forgotten memories.

The first release decision depends on demonstrated usefulness across clients and recoverability. Preserve the existing reference implementations until those checks pass.

## Brain explorer on every installation

Each distribution should offer the same optional browser dashboard. The Blood service owns its lifetime. A headless operator can enable it without installing a graphical shell. A Mac user can open it from the menu bar and close the app without interrupting the service. Disabling the page leaves memory operational. Default to authenticated loopback and read-only access. Document SSH forwarding for remote access and never expose a public listener automatically.

Try the [interactive design study](brain-explorer.html) with fictional data. Its playback and geometry are illustrative. Production behavior must follow these rules.

- **Explore.** Start with clusters by project, topic or memory function. Zoom to individual records, search by meaning or keyword and inspect the source, confidence, date, revisions, scope and reason for each connection. Keep positions stable between visits. Every authorized record should be discoverable even when only a subset is drawn. Show visible and total authorized counts. Label decoration and distinguish stored connections from inferred similarity.
- **Watch.** Select a client and turn. Show attention, candidate retrieval, actual graph traversals, filtering, ranking, context selection and outcomes as observed. Parallel operations can overlap. Show no-match, abstention, cache hits and missing events. Mark accelerated playback and reconstructed sequences explicitly. Only claim use when reported. Offer pause, replay, speed controls and an equivalent text timeline.
- **Diagnose.** Explain why a record won or was omitted, including stale evidence, low relevance and budget limits. Never reveal inaccessible records through rejected candidates, counts or links. Separate inspection from learning so browsing cannot promote a memory. Replay a saved trace separately from rerunning the query against today's state.
- **Learn and repair.** Show what changed since the last visit, the evidence for new preferences, contradictory claims, unresolved intentions and a before/after view of idle consolidation. Let the owner correct scope, undo a change or pause capture. Require separate authorization and a preview for mutations.
- **Protect.** Preserve numeric-only logs. Use short-lived, session-bound references for authorized details. Redact text by default during screen sharing. Revoke active streams and clear client state on logout, scope change or deletion. Keep assets local. Bound the event buffer, mark dropped events and keep rendering off the retrieval path.
- **Scale.** Render in the browser with progressive detail, a low-power mode and a searchable list when graphics are unavailable. Respect reduced motion, use labels in addition to color and pause rendering in hidden tabs. Compare retrieval latency and resource use with the page closed, open and connected over a slow link.

Acceptance requires the same synthetic search on a headless service and a Mac with the menu app closed. Compare the trace against the actual recall receipt. Verify that dashboard searches leave learning state unchanged, an unrelated profile sees no data, and revocation removes details from an already open page.
