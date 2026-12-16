#!/bin/bash
# Generate and publish Daily Digest editions through Codex and the user's ChatGPT login.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" &> /dev/null && pwd)"
TARGET_DATE=""
DAYS=""
REPLACE=false
CHECK_ONLY=false
SERIAL=false
MAX_ADVANCE_DAYS=7
CODEX_MODEL="${CODEX_MODEL:-gpt-6-luna}"
# Keep the desktop default on the known-good model; set CODEX_ADVANCE_MODEL to a cheaper
# compatible Codex model when that model is available in the signed-in ChatGPT account.
CODEX_ADVANCE_MODEL="${CODEX_ADVANCE_MODEL:-$CODEX_MODEL}"
CODEX_REASONING_EFFORT="${CODEX_REASONING_EFFORT:-xhigh}"
CODEX_ADVANCE_REASONING_EFFORT="${CODEX_ADVANCE_REASONING_EFFORT:-$CODEX_REASONING_EFFORT}"

usage() {
    echo "Usage: bash run.sh [NUMBER_OF_DAYS] [--date YYYY-MM-DD] [--force] [--serial] [--check]"
    echo "  N        Prepare tomorrow through the next N future calendar days (maximum 7)."
    echo "  --date   Generate today or a historical date; default is today in Asia/Kolkata."
    echo "  --force  Deliberately replace editions that already exist."
    echo "  --check  Verify the local Codex installation and ChatGPT login only."
    echo "  --serial Research directly without parallel subagents (useful for troubleshooting)."
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --date)
            if [[ $# -lt 2 ]]; then
                echo "--date requires YYYY-MM-DD." >&2
                exit 2
            fi
            TARGET_DATE="$2"
            shift 2
            ;;
        --force)
            REPLACE=true
            shift
            ;;
        --check)
            CHECK_ONLY=true
            shift
            ;;
        --serial)
            SERIAL=true
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        [0-9]*)
            if [[ -n "$DAYS" ]]; then
                echo "Provide the number of future days only once." >&2
                exit 2
            fi
            DAYS="$1"
            shift
            ;;
        *)
            echo "Unknown option: $1" >&2
            usage >&2
            exit 2
            ;;
    esac
done

if [[ -n "$TARGET_DATE" && -n "$DAYS" ]]; then
    echo "Use either --date or a number of future days, not both." >&2
    exit 2
fi

if [[ -n "$TARGET_DATE" && ! "$TARGET_DATE" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]]; then
    echo "Date must use YYYY-MM-DD format." >&2
    exit 2
fi

if [[ -n "$DAYS" ]]; then
    if [[ ! "$DAYS" =~ ^[0-9]+$ ]] || (( 10#$DAYS < 1 || 10#$DAYS > MAX_ADVANCE_DAYS )); then
        echo "Number of future days must be between 1 and $MAX_ADVANCE_DAYS." >&2
        exit 2
    fi
    DAYS="$((10#$DAYS))"
fi

TARGET_DATES=()
ADVANCE_FLAGS=()

if [[ "$CHECK_ONLY" != "true" ]]; then
    if ! command -v python3 &> /dev/null; then
        echo "python3 could not be found. Please install Python 3.10 or newer." >&2
        exit 1
    fi

    if [[ -n "$DAYS" ]]; then
        TARGET_OUTPUT="$(python3 - "$DAYS" <<'PY'
import sys
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
for offset in range(1, int(sys.argv[1]) + 1):
    print(f"{today + timedelta(days=offset)}|true")
PY
)"
    else
        TARGET_OUTPUT="$(python3 - "$TARGET_DATE" <<'PY'
import sys
from datetime import date, datetime
from zoneinfo import ZoneInfo

today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
try:
    requested = date.fromisoformat(sys.argv[1]) if sys.argv[1] else today
except ValueError:
    print("Date must be a real date in YYYY-MM-DD format.", file=sys.stderr)
    raise SystemExit(2)

if requested > today:
    print("Use a number of days, such as 'bash run.sh 7', to prepare future editions.", file=sys.stderr)
    raise SystemExit(2)
print(f"{requested}|false")
PY
)" || exit $?
    fi

    while IFS='|' read -r date_value advance_value; do
        [[ -z "$date_value" ]] && continue
        TARGET_DATES+=("$date_value")
        ADVANCE_FLAGS+=("$advance_value")
    done <<< "$TARGET_OUTPUT"

    pending_count=0
    for date_value in "${TARGET_DATES[@]}"; do
        if [[ -f "$SCRIPT_DIR/data/$date_value.json" && "$REPLACE" != "true" ]]; then
            echo "Digest for $date_value already exists; skipping it."
        else
            pending_count=$((pending_count + 1))
        fi
    done

    if (( pending_count == 0 )); then
        echo "Nothing to generate. Use --force only if you deliberately want to replace these editions."
        exit 0
    fi
fi

CODEX_BIN=""
CODEX_CANDIDATES=(
    "$HOME/.local/bin/codex"
    "/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin/codex"
    "/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex"
    "$HOME/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin/codex"
    "$HOME/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex"
    "/Applications/ChatGPT.app/Contents/Resources/codex"
)

if command -v codex &> /dev/null; then
    CODEX_CANDIDATES=("$(command -v codex)" "${CODEX_CANDIDATES[@]}")
fi

for candidate in "${CODEX_CANDIDATES[@]}"; do
    if [[ -x "$candidate" ]] && "$candidate" --version &> /dev/null; then
        CODEX_BIN="$candidate"
        break
    fi
done

if [[ -z "$CODEX_BIN" ]]; then
    echo "Codex CLI is unavailable. Install it, then run 'codex login' with ChatGPT." >&2
    echo "Official installer: curl -fsSL https://chatgpt.com/codex/install.sh | sh" >&2
    exit 1
fi

echo "Using $($CODEX_BIN --version) from $CODEX_BIN"
if ! "$CODEX_BIN" login status; then
    echo "Codex is not signed in. Run '$CODEX_BIN login' and choose ChatGPT." >&2
    exit 1
fi
echo "Current/historical model: $CODEX_MODEL ($CODEX_REASONING_EFFORT reasoning)"
echo "Advance model: $CODEX_ADVANCE_MODEL ($CODEX_ADVANCE_REASONING_EFFORT reasoning)"

if [[ "$SERIAL" == "true" ]]; then
    research_instruction="Research all sections directly without spawning subagents. Retain all editorial checks from RESEARCH_WORKFLOW.md."
    agent_args=(--disable multi_agent --config agents.enabled=false)
    echo "Research mode: serial (subagents disabled)."
else
    research_instruction="Follow RESEARCH_WORKFLOW.md. Spawn three research workers concurrently for the inside papers, outside learning, and markets/earnings. Research both news feeds yourself while they work. Collect complete JSON fragments, write the editorial fragment, and use assemble_digest.py to merge and validate without rewriting every section. Only you may publish. Record section timings and total elapsed time. If native subagent tools are unavailable, report that limitation and research serially."
    agent_args=(--enable multi_agent --config agents.enabled=true --config agents.max_concurrent_threads_per_session=3)
    echo "Research mode: three parallel workers plus the news coordinator."
fi

if [[ "$CHECK_ONLY" == "true" ]]; then
    echo "Codex desktop generation is ready."
    exit 0
fi

generated_count=0
for index in "${!TARGET_DATES[@]}"; do
    date_value="${TARGET_DATES[$index]}"
    advance_value="${ADVANCE_FLAGS[$index]}"

    if [[ -f "$SCRIPT_DIR/data/$date_value.json" && "$REPLACE" != "true" ]]; then
        continue
    fi

    if [[ "$REPLACE" == "true" ]]; then
        replace_instruction="The user explicitly requested replacement, so pass --force to publish.sh."
    else
        replace_instruction="Do not replace an existing edition. If one appears before publishing, keep it and report the safe conflict."
    fi

    if [[ "$advance_value" == "true" ]]; then
        mode_instruction="This is an advance vacation edition for a future date. Follow every advance rule in DIGEST_BRIEF.md. Future news and prices are unknowable: use sourced evergreen India/world knowledge, set stock prices to 'Not available — advance edition', set changes to null, and pass --advance to publish.sh."
        selected_model="$CODEX_ADVANCE_MODEL"
        selected_reasoning="$CODEX_ADVANCE_REASONING_EFFORT"
    else
        mode_instruction="This is a current or historical edition. Use real general news and verified market data appropriate to the date. Do not pass --advance to publish.sh."
        selected_model="$CODEX_MODEL"
        selected_reasoning="$CODEX_REASONING_EFFORT"
    fi

    prompt="You are running the Teja's Daily Digest desktop publishing task. Read AGENTS.md and DIGEST_BRIEF.md before acting. Generate the edition for $date_value. $mode_instruction $research_instruction Use live web search and verify every factual claim and source URL. Inspect recent archive titles and fields: avoid exact repeats, rotate overused subtopics, use the required one-anchor-plus-one-adjacent inside mix with a hardware-optimized ML image/video-processing paper in domain1 every day and a different interest track in domain2, and keep outside learning picks beginner-friendly. Include the verified upcoming US earnings calendar. Keep prose compact while satisfying the schema. Prepare the complete digest JSON in a temporary file outside data/. Do not change application code. Do not call run.sh recursively. Publish only through bash publish.sh with the correct --date and --input arguments. $replace_instruction Complete the task only after validation, commit, and push succeed; otherwise preserve the existing archive and explain the failure."

    echo "Launching Codex for $date_value through your ChatGPT subscription with $selected_model ($selected_reasoning reasoning)..."
    "$CODEX_BIN" --search exec \
        --model "$selected_model" \
        --config "model_reasoning_effort=\"$selected_reasoning\"" \
        --config 'apps.connector_68df33b1a2d081918778431a9cfca8ba.enabled=false' \
        --config 'plugins."canva@openai-curated-remote".mcp_servers.canva.enabled=false' \
        "${agent_args[@]}" \
        --approve-for-me \
        -C "$SCRIPT_DIR" \
        "$prompt"
    generated_count=$((generated_count + 1))
done

echo "Completed $generated_count digest generation task(s)."
