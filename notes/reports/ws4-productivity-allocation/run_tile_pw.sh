#!/usr/bin/env bash
# Run one BC tile's productivity-weighted lane end to end and record every exit
# code.  This is the proven /tmp/opencode/bc_province/run_tile.sh with the basis
# key, the scratch root and the prepare/target scripts pointed at the
# productivity-weighted run; every step and every refusal is unchanged.
#
# Usage: run_tile_pw.sh <slug> <run-id> [reuse-prepare]
set -uo pipefail

PW_DIR="/tmp/opencode/pw"
PROVEN_DIR="/tmp/opencode/tsa13-tile-envelope"
PROVEN_TILE_DIR="/tmp/opencode/tsa13-tile-bc"
BASIS_KEY="envelope_bc_productivity"

if [ "$#" -lt 2 ] || [ "$#" -gt 3 ]; then
  echo "usage: run_tile_pw.sh <slug> <run-id> [reuse-prepare]" >&2
  exit 2
fi
SLUG="$1"
RUN_ID="$2"
REUSE="${3:-}"
SCRATCH="${PW_DIR}/tiles/${SLUG}"
LANE_DIR="${SCRATCH}/lanes/${BASIS_KEY}/${RUN_ID}"

mkdir -p "${SCRATCH}" || exit 98

FAILED=""
EXIT_CODES="${SCRATCH}/tile_exit_codes.txt"
: > "${EXIT_CODES}"

record() {
  printf '%s\t%s\n' "$1" "$2" >> "${EXIT_CODES}"
  echo "${SLUG} ${1}: EXIT=${2}"
}

skip() {
  record "$1" "SKIPPED"
}

run_step() {
  local name="$1"
  shift
  "$@" > "${SCRATCH}/${name}.stdout.txt" 2> "${SCRATCH}/${name}.stderr.txt"
  local code=$?
  record "${name}" "${code}"
  if [ "${code}" -ne 0 ] && [ -z "${FAILED}" ]; then FAILED="${name}"; fi
  return "${code}"
}

if [ "${REUSE}" = "reuse-prepare" ]; then
  PREPARE_CODE="$(
    python3 - "${SCRATCH}/prepare_steps.json" <<'PY'
import json
import sys
from pathlib import Path

path = Path(sys.argv[1])
if not path.is_file():
    print("97")
else:
    document = json.loads(path.read_text())
    print("0" if document.get("all_steps_ok") is True else "96")
PY
  )"
  record prepare "${PREPARE_CODE}"
  if [ "${PREPARE_CODE}" -ne 0 ]; then FAILED="prepare"; fi
else
  run_step prepare python3 "${PW_DIR}/prepare_pw.py" "${PW_DIR}/tiles" "${SLUG}"
fi

if [ -z "${FAILED}" ]; then
  LANE_SCRATCH="${SCRATCH}" run_step lane \
    bash "${PROVEN_DIR}/run_lane_derived.sh" "${BASIS_KEY}" "${RUN_ID}"
else skip lane; fi

if [ -z "${FAILED}" ]; then
  run_step derivation \
    python3 "${PW_DIR}/tile_derivation_report_pw.py" "${SCRATCH}" "${RUN_ID}"
else skip derivation; fi

if [ -z "${FAILED}" ]; then
  LANE_SCRATCH="${SCRATCH}" run_step verdict \
    python3 "${PROVEN_DIR}/verdict_derived.py" "${BASIS_KEY}" "${RUN_ID}"
else skip verdict; fi

if [ -z "${FAILED}" ]; then
  run_step verify_seed python3 "${PROVEN_TILE_DIR}/verify_seed_model.py" \
    "${LANE_DIR}/compiled" "${LANE_DIR}/seed.csv" "${LANE_DIR}/run" 200
else skip verify_seed; fi

if [ -z "${FAILED}" ]; then
  LANE_SCRATCH="${SCRATCH}" run_step render \
    python3 "${PW_DIR}/render_lane_results_pw.py" --run "${BASIS_KEY}=${RUN_ID}"
else skip render; fi

if [ -n "${FAILED}" ]; then
  echo "TILE FAILED at step ${FAILED}"
  exit 1
fi
echo "TILE OK: ${SLUG} in ${LANE_DIR}"
exit 0
