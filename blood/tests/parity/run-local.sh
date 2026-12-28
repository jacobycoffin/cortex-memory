#!/usr/bin/env bash
# Run from blood/ with the pinned compiler, Python and Rust oracles.
set -eu
: "${CORTEX_SRC:?pinned reference checkout}" "${TMPDIR:?private scratch}"
model=${CORTEX_BLOOD_MODEL:?local BGE model}
export CORTEX_BLOOD_TOKENIZER="$model/tokenizer.json"
if [[ $(uname -s) == Darwin ]]; then
    # System /var is a symlink. Use a physical scratch path for NOFOLLOW.
    TMPDIR=$(cd "$TMPDIR" && pwd -P)
    export TMPDIR
    sh prepare-macos.sh
fi
ort=${CORTEX_ORT_LIB:?local ONNX Runtime}
unset CORTEX_BLOOD_INDEXED CORTEX_BLOOD_MODEL CORTEX_ORT_LIB CORTEX_BLOOD_DB CORTEX_BLOOD_LOG CORTEX_BLOOD_WRITES CORTEX_VIEW_TOKEN
umask 077
logs=$(mktemp -d "$TMPDIR/blood-suite.XXXXXXXX")
export PYTHONDONTWRITEBYTECODE=1
printf 'logs: %s\n' "$logs"
rust=.blood/rust-target
if [[ ! -f "$rust/source" ]] || [[ $(<"$rust/source") != d084c8c95cda32f751a461fd72f43150e3ccfbcd ]]; then
    bash tests/parity/rust-oracles.sh >&2
fi
(cd "$rust/debug" && sha256sum --check --strict ../digests)
export ORACLE="$PWD/$rust/debug/cortex-cli"
blood --version
blood build --release -o cortex-bin
BLOOD_NO_VERDICT_CACHE=1 blood test --release --engine native
python3 -B docs/parity/verify_coverage.py "$CORTEX_SRC"
passed=0
failed=0
for t in test_*.py verify.py tokenizer_diff.py integration.py tests/parity/*.py; do
    opts=("$t")
    case "$t" in
        tests/parity/viewer.py) opts+=(--browser) ;;
        tests/parity/approval_embedding.py|tests/parity/attention.py|tests/parity/bge.py|tests/parity/lab.py|tests/parity/model_rank.py|integration.py) export CORTEX_BLOOD_MODEL="$model" CORTEX_ORT_LIB="$ort" ;;
        tokenizer_diff.py) export CORTEX_BLOOD_TOKENIZER="$model/tokenizer.json" ;;
    esac
    runner=(python3 -B)
    case "${t##*/}" in
        console.py|dashboard_cli.py|decisions.py|cli_remember.py|lifecycle.py|lookup_cli.py|review_cli.py|proposal_cli.py|pruning_cli.py|mechanics.py|vault_flags.py|history_rank.py|password_reset.py|sleep_cycle.py)
            runner+=(docs/parity/cli_evidence.py "$logs") ;;
    esac
    if "${runner[@]}" "${opts[@]}" >"$logs/${t##*/}.log" 2>&1; then
        passed=$((passed+1))
        printf 'pass %s\n' "$t"
    else
        failed=$((failed+1))
        printf 'FAIL %s\n' "$t"
    fi
    unset CORTEX_BLOOD_MODEL CORTEX_ORT_LIB
done
if [ "$failed" = 0 ]; then
    python3 -B docs/parity/cli_evidence.py "$logs"
    (cd "$logs" && sha256sum cli_evidence.json)
fi
sha256sum cortex-bin
printf '%s scripts passed, %s failed\n' "$passed" "$failed"
test "$failed" = 0
