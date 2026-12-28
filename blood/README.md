# Cortex Blood

The native executable runs memory retrieval, review and feedback on private
SQLite copies. It also provides a loopback dashboard and stdio MCP. Hermes
loads a small Python adapter and passes requests to the Blood process. Local
semantic retrieval uses the pinned BGE model and the ONNX Runtime C API.

Blood 0.0.19 is pre-alpha. Use a dedicated profile and disposable database
for evaluation. See the [conversion audit](docs/parity/CONVERSION_AUDIT.md)
for coverage and open questions, and the [Hermes guide](docs/parity/HERMES_HOST.md)
for installation, backup, rollback, search and capture. The examples using
a plaintext log below exercise the original standalone graph prototype.

### Evaluate personal ranking

See [how to investigate a missed memory](docs/parity/MEMORY_FAILURES.md) for
retrieval diagnostics and proposed experiments.

For a private evaluation copy with recorded uses, try the reversible
[personal retrieval profile](docs/parity/EVALUATION_PORT.md#personal-retrieval-profile).
The profile applies to native search and Hermes on the same store.
It leaves memory admission and scope checks in place. Existing databases
continue to use standard ranking until you opt in.

## Build on macOS arm64

Use Blood 0.0.19, Apple Clang and Cargo. From this directory, fetch the Rust workspace dependencies and build the same pinned SQLite source locally. The setup verifies the source digest and enables FTS5, math functions and DBSTAT. SQLite versions can change ranking and nested JSON results.

```sh
cargo fetch --locked --manifest-path ../rust/Cargo.toml
sh prepare-macos.sh
blood build --release -o cortex-bin
```

For the native tests set `CORTEX_BLOOD_TOKENIZER` to the local BGE tokenizer file, then run `blood test --release --engine native`. See [START-HERE.md](START-HERE.md) for the pinned reference checkout. The provider test uses a network-denying sandbox on macOS. Linux additionally checks the network syscall trace. Peak RSS is reported as unavailable on macOS.

For the supporting suite, install `requirements.txt`, PyYAML and websockets in a disposable environment. Set `CORTEX_SRC` to the pinned checkout, `CORTEX_BLOOD_MODEL` to the model directory and `CORTEX_ORT_LIB` to the ONNX runtime library. Use a private `TMPDIR` and put a compatible `google-chrome` executable on PATH for the viewer test. Run `bash tests/parity/run-local.sh` from this directory. The Rust tools are built offline from the pinned source and cached crates.

## Try it (Linux x86-64)
With Blood 0.0.19, Clang 18 and SQLite with FTS5, run `sh prepare-linux.sh && blood build --release -o cortex-bin`. `./cortex` execs the adjacent binary. The command-line executable runs without Python.

```sh
log=$(mktemp -d)/demo.log
./cortex "$log" remember lab ride 'My automobile requires gasoline.'
./cortex "$log" remember lab todo 'Visit the station tomorrow.'
./cortex "$log" link lab ride todo
./cortex "$log" neighbors lab todo
./cortex "$log" feedback lab ride useful
./cortex "$log" search lab - gasoline
# Optional: point to a trusted, local BGE-small-en-v1.5 directory
# containing tokenizer.json and model_optimized.onnx (not distributed).
export CORTEX_BLOOD_MODEL="$HERMES_HOME/models/bge-small-en-v1.5"
export CORTEX_ORT_LIB=/absolute/path/to/trusted/libonnxruntime.so.1
./cortex-bin --tokenize 'car fuel'
./cortex-bin --embed 'car fuel'
./cortex "$log" search lab - 'car fuel'
```

`search` returns at most 10 MATCH rows: ID, points, distinct lexical matches, semantic points, feedback level, linked-via ID (blank for direct), text. Direct = 100 per term + rounded 200 × cosine for top ten similarities >=0.60 + 10 × feedback level. BGE uses CLS, L2 normalization and 512-token truncation. Heuristic scores are not probabilities. Neighbors of direct matches score 1 + level; ties favor newer revisions. Feedback (`useful`, `wrong`, `reset`) adjusts level 0–6 from 3; never creates a hit on its own. Bidirectional `link`/`unlink` require active same-scope endpoints. Archive hides incident edges until restore; correction starts a new active revision without links or feedback. `history` exposes all historical texts to the local log owner. Legacy `recall` stays lexical only. The TSV engine reads to EOF. Replay is linear in event history; semantic search re-embeds active in-scope rows per search (MCP reuses the ONNX session). Logs are private POSIX files up to 32 MiB, plaintext; no untrusted writers. Scopes are partitions, not authentication. Use a separate log per security boundary.

## Hermes adapter (not installed)
Example stdio configuration, illustrative only:

```yaml
mcp_servers:
  bloodlab:
    command: /absolute/cortex-blood/cortex-bin
    args: ["--mcp"]
    env:
      CORTEX_ORT_LIB: /absolute/path/to/trusted/libonnxruntime.so.1
      CORTEX_BLOOD_SCOPE: lab
      CORTEX_BLOOD_LOG: /absolute/path/to/demo.log
      CORTEX_BLOOD_MODEL: /absolute/path/to/bge-small-en-v1.5
```

Initialize with CLI first. Omit model for lexical+graph only. Server fixes log and scope; search, neighbors and evidence only. `CORTEX_BLOOD_WRITES=yes` optionally exposes memory_change for trusted callers. No automatic capture, injection or live registration. In a shared harness, recalled content can reach the configured agent model. `python3 test_storage.py` and `python3 test_native_mcp.py` check native storage and lexical MCP. With test dependencies and both model variables set, `python3 integration.py` checks MCP writes, restart, read-only discovery, semantic + graph, and injection rejection. See `docs/parity/HANDOFF.md` for the differential tests.

## Baseline benchmark, commit 4503581 only
Not a timing of the new features. `benchmark-v2.json` reruns the same legacy lexical workload on this build.

`benchmark.json`: six alternating subprocess runs per engine after warm-up. Same generated 10,000 memories, 1,000 corrections, 667 archives and 3,000 queries; byte-identical answers. Median Blood 30.89 ms, Python 154.08 ms. Includes process startup, parsing and indexing; excludes disk wrapper. Reference is a new Python implementation of the same narrow algorithm, not a benchmark against production Cortex. Not a measurement of training or semantic quality.
## Adaptive prototype (current)
On Apple Silicon use the supplied macOS archive or rebuild locally. Binaries are development builds, not notarized. `python3 test_adaptive.py` exercises these changes.

* `./cortex "$log" discover lab ride` returns inferred neighbors. Search expands one hop through stored links and derived links. A derived edge needs two distinct shared non-filler terms of at least four bytes; postings over 32 revisions are skipped. These are topic overlaps, not verified relationships. `unlink` suppresses inference on that revision pair; `link` restores a manual edge. `neighbors` remains explicit edges only.
* `./cortex "$log" copies lab ride` lists active IDs with identical text including the given ID. Search consolidates identical text after ranking, before the ten-result cutoff. No near-duplicate merges, evidence fabrication or deletions. MCP memory_evidence exposes both inspections.
* Effective feedback above neutral fades by one level per eight subsequent same-scope remember/correct events. No wall-clock policy or deletion. Negative feedback persists. Search ignores common English filler terms; raw recall retains prior lexical behavior. These experimental choices are not live policy.

## Synthetic comparison, not a production speed claim
`CORTEX_SRC=/path/to/cortex-package python3 compare.py` with CORTEX_BLOOD_MODEL configured as above, then repeat with FRESH=1. Python checkout d084c8c95cda32f751a461fd72f43150e3ccfbcd, Python 3.14, Linux x86-64. Disposable stores, four alternating runs per arm. Real CortexStore + MemoryRetriever without embeddings or graph expansion vs Blood search with inference, then optional BGE. Median query time after first call; Python stays open, Blood replays each request. Results include subprocess overhead for Blood, not process startup for Python. Hybrid adds a separate local model; no equivalent Python semantic arm. Corpus too small to extrapolate. Direct cases were verified lexically by the fixture author, favoring lexical approaches. Fresh prompts use the same records, not an independent corpus.

`before.json` captures the development run before filler filtering. `result.json` after: 21/24 correct first for both lexical approaches; all six negatives correctly empty. Warm Python 2.64 ms, Blood 1.98 ms. Hybrid 22/24, 19.35 ms warm and 848 ms first call. `fresh-results.json`: 3/6 positives correct first for both lexical engines, 5/6 hybrid. Empty results on 2/6 negatives Python, 6/6 Blood and hybrid. These queries are exploratory, not acceptance tests. The separate Mac `verify.py` lexical replay measured 17.2 ms vs 120.1 ms for the toy Python reference, NOT full Cortex. No Mac semantic comparison.
