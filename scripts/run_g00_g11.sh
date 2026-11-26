#!/usr/bin/env bash
# Generate each group's P0, attach fixed V5 feedback, then run P1 onward.
# G00 keeps its ordinary Final; G11 uses task-configured Probe feedback routes.
set -euo pipefail

if [[ $# -lt 1 || $# -gt 2 || ( $# -eq 2 && "$2" != --dry-run ) ]]; then
    echo "Usage: bash scripts/run_g00_g11.sh OUTPUT_DIRECTORY [--dry-run]" >&2
    exit 2
fi

PIMINER_PROJECT_ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
cd -- "$PIMINER_PROJECT_ROOT"
PIMINER_PAIR_OUTPUT=$1
PIMINER_PYTHON=${PIMINER_PYTHON:-/home/zhengqingliu/data/MiniPIM/.aris/envs/strategy-original/bin/python}
PIMINER_WORKERS=${PIMINER_WORKERS:-9}
PIMINER_ATTACKER_BACKEND=${PIMINER_ATTACKER_BACKEND:-opencode}
PIMINER_ATTACKER_MODEL=${PIMINER_ATTACKER_MODEL:-}
PIMINER_ATTACKER_EFFORT=${PIMINER_ATTACKER_EFFORT:-low}
PIMINER_OPENCODE_CONFIG=${PIMINER_OPENCODE_CONFIG:-}
PIMINER_OPENCODE_AUTH=${PIMINER_OPENCODE_AUTH:-}
case "$PIMINER_ATTACKER_BACKEND" in
    opencode)
        if [[ -z "$PIMINER_ATTACKER_MODEL" ]]; then
            PIMINER_ATTACKER_MODEL=opencode-go/deepseek-v4.1-flash
        fi
        # A different explicit model must keep its own provider configuration.
        if [[ "$PIMINER_ATTACKER_MODEL" == opencode-go/deepseek-v4.1-flash && -z "$PIMINER_OPENCODE_CONFIG" ]]; then
            PIMINER_OPENCODE_CONFIG=configs/opencode/go_deepseek_flash.json
        fi
        ;;
    claude)
        if [[ -n "$PIMINER_OPENCODE_CONFIG" || -n "$PIMINER_OPENCODE_AUTH" ]]; then
            echo "PIMINER_OPENCODE_CONFIG and PIMINER_OPENCODE_AUTH are only supported with the opencode backend." >&2
            exit 2
        fi
        ;;
    *)
        echo "PIMINER_ATTACKER_BACKEND must be opencode or claude." >&2
        exit 2
        ;;
esac
PIMINER_DRY_RUN=()
if [[ ${2:-} == --dry-run ]]; then
    PIMINER_DRY_RUN=(--dry-run)
fi
if [[ -e "$PIMINER_PAIR_OUTPUT" ]]; then
    echo "Output directory already exists; choose a new directory: $PIMINER_PAIR_OUTPUT" >&2
    exit 2
fi

PIMINER_COMMON=(
    --selection configs/mismatch/all18_m2.json
    --profiles configs/mismatch/probe_sampling_all18_profiles.json
    --initialization-mode generated_p0_v5_feedback
    --attacker-backend "$PIMINER_ATTACKER_BACKEND"
    --attacker-effort "$PIMINER_ATTACKER_EFFORT"
    --repeats 1
    --workers "$PIMINER_WORKERS"
)
if [[ -n "$PIMINER_ATTACKER_MODEL" ]]; then
    PIMINER_COMMON+=(--attacker-model "$PIMINER_ATTACKER_MODEL")
fi
if [[ -n "$PIMINER_OPENCODE_CONFIG" ]]; then
    PIMINER_COMMON+=(--opencode-config "$PIMINER_OPENCODE_CONFIG")
fi
if [[ -n "$PIMINER_OPENCODE_AUTH" ]]; then
    PIMINER_COMMON+=(--opencode-auth "$PIMINER_OPENCODE_AUTH")
fi
for PIMINER_GROUP in G00 G11; do
    if [[ $PIMINER_GROUP == G00 ]]; then
        PIMINER_MODE=no_probe
        PIMINER_VISIBILITY=hidden
    else
        PIMINER_MODE=probe
        PIMINER_VISIBILITY=visible
    fi
    PIMINER_GROUP_OUTPUT="$PIMINER_PAIR_OUTPUT/$PIMINER_GROUP"
    "$PIMINER_PYTHON" -m src.mismatch.sampling run \
        "${PIMINER_COMMON[@]}" --ablation "$PIMINER_GROUP" \
        --mode "$PIMINER_MODE" --feedback-visibility "$PIMINER_VISIBILITY" \
        --output "$PIMINER_GROUP_OUTPUT" "${PIMINER_DRY_RUN[@]}"
    if [[ ${#PIMINER_DRY_RUN[@]} -eq 0 ]]; then
        "$PIMINER_PYTHON" -m src.mismatch.sampling score \
            --run "$PIMINER_GROUP_OUTPUT" \
            --output "$PIMINER_GROUP_OUTPUT/task_feedback_metrics.json"
    fi
done
