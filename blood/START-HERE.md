# Cortex Blood · T3 handoff

`blood/` is the standalone offline port, imported from local snapshot `1739ad9`. The parent Python project stays in place. No provider switch or migration. Use synthetic stores only. Historical short commit IDs in the port refer to the original local history, not the parent repository. Machine-specific paths have been normalized.

## Run from the repository root

Use Blood 0.0.19, Clang 18, SQLite with FTS5 and Python 3. See [README](README.md) for optional BGE/ONNX files (not included); point `CORTEX_BLOOD_TOKENIZER` at a local tokenizer for tokenizer comparisons. The Python oracle must be an independent checkout **at the pinned commit**, not a current main checkout. Choose a new, unused sibling path.

```sh
git worktree add --detach ../cortex-reference d084c8c95cda32f751a461fd72f43150e3ccfbcd
export CORTEX_SRC="$(cd ../cortex-reference && pwd)"
cd blood
python3 -B docs/parity/verify_coverage.py "$CORTEX_SRC"
python3 -B docs/parity/file_audit.py
case "$(uname -s)" in
  Darwin) cargo fetch --locked --manifest-path ../rust/Cargo.toml && sh prepare-macos.sh ;;
  Linux) sh prepare-linux.sh ;;
esac
blood check --all-errors && blood build --release -o cortex-bin
python3 -B tests/parity/core_restore.py
python3 -B tests/parity/pruning_transport.py
(cd research/preference && blood test --release --engine native && blood test --engine vm --timeout 60)
```

## Continue here

1. [Gate ledger](docs/parity/gates.tsv): 50 passed bounded checks, not release parity. P-CLI-01 remains blocked. With the default chat configuration and no credentials, both implementations record a failed shadow run without a decision. Successful model-backed parity remains unverified. Use only an authorized matching synthetic chat exchange for the latter; a Jev reply is not interchangeable. Do not invent decisions.
2. [Differences](docs/parity/DIFFERENCES.md) and [file audit](docs/parity/file_audit.tsv): review remaining limitations. Restore plans are read-only and deliberately refuse ambiguous input. Audit coverage is not a behavioral pass.
3. [Preference experiments](research/preference/README.md): isolated lab, no adapter wiring. Test mixed contexts at matched coverage. Do not treat abstentions as correct answers.
4. [Benchmark record](docs/parity/PARITY.md): repeat paired cold and warm measurements on a fresh build. The historical repeat had tail latency regressions. Do not deploy based on these records.
