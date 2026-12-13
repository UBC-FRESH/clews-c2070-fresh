#!/usr/bin/env bash
# Run the five lane steps for one derived target in a fresh, exclusively created
# run directory.
#
# Usage: run_lane_derived.sh <basis-key> [run-id]
#
# Isolation rules:
#
# * the run directory is created with an exclusive mkdir, so a reused run id or a
#   second start in the same UTC second can never share outputs;
# * the profile, the targets, the recipe, the fragments and the scheduler are
#   snapshotted into <run>/inputs/ BEFORE the first step and every step consumes
#   the snapshot, so replacing a scratch input mid-run cannot be recorded as this
#   run's input;
# * a failed step stops the lane, the remaining steps are recorded as "skipped"
#   and the script returns nonzero;
# * lane_status.json is published by publish_lane_status.py, whose exit status is
#   checked; the script reports success only when the published manifest says
#   every step was ok.
#
# Environment overrides (all optional, used by the regression suite):
#   LANE_SCRATCH           working root            (default /tmp/opencode/scanfi-tile-bc)
#   LANE_WS4               ws4 executable          (default the venv console script)
#   LANE_WS4_PYTHON        interpreter for ws4 metadata
#   LANE_STATUS_PUBLISHER  status publisher script (default the sibling of this file)
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRATCH="${LANE_SCRATCH:-/tmp/opencode/scanfi-tile-bc}"
WS4="${LANE_WS4:-/tmp/opencode/venv-ws4-main/bin/ws4}"
WS4_PYTHON="${LANE_WS4_PYTHON:-$(dirname "${WS4}")/python}"
STATUS_PUBLISHER="${LANE_STATUS_PUBLISHER:-${SCRIPT_DIR}/publish_lane_status.py}"

die() {
  local code="$1"
  shift
  echo "LANE REFUSED: $*" >&2
  exit "${code}"
}

if [ "$#" -lt 1 ]; then
  die 2 "usage: run_lane_derived.sh <basis-key> [run-id]"
fi
KEY="$1"
RUN_ID="${2:-$(date -u +%Y%m%dT%H%M%SZ)}"

# A key or run id becomes a path component, so it must be a single safe segment.
for component in "${KEY}" "${RUN_ID}"; do
  case "${component}" in
    ""|.|..|-*|*/*|*\\*) die 2 "unsafe path component: ${component@Q}" ;;
  esac
  [[ "${component}" =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ ]] \
    || die 2 "unsafe path component: ${component@Q}"
done

[ -d "${SCRATCH}" ] || die 99 "no scratch root: ${SCRATCH}"

PARENT="${SCRATCH}/lanes/${KEY}"
LANE_DIR="${PARENT}/${RUN_ID}"
if [ -e "${LANE_DIR}" ] || [ -L "${LANE_DIR}" ]; then
  die 98 "run directory already exists: ${LANE_DIR}"
fi
mkdir -p "${PARENT}" || die 98 "cannot create ${PARENT}"
mkdir "${LANE_DIR}" || die 98 "cannot create ${LANE_DIR} exclusively"

cd "${LANE_DIR}" || die 98 "cannot enter ${LANE_DIR}"

STATUS_FILE="lane_status.json"
FAILED=""

# The exit-code files are the single source of truth for step status:
# publish_lane_status.py derives the published statuses from them.
record() {
  local name="$1" code="$2"
  echo "EXIT=${code}" > "${name}.exit.txt" || die 97 "cannot record ${name}"
}

skip() {
  local name="$1"
  echo "SKIPPED" > "${name}.exit.txt" || die 97 "cannot record ${name}"
}

run_step() {
  local name="$1"
  shift
  "$@" > "${name}.stdout.txt" 2> "${name}.stderr.txt"
  local code=$?
  record "${name}" "${code}"
  echo "${name}: EXIT=${code}"
  if [ "${code}" -ne 0 ] && [ -z "${FAILED}" ]; then FAILED="${name}"; fi
  return "${code}"
}

# --- input snapshot ----------------------------------------------------------
# Taken before any step runs and consumed by every step, so the run is bound to
# the inputs it actually read rather than to whatever the scratch holds later.
mkdir inputs || die 97 "cannot create the input snapshot directory"
snapshot() {
  local source="$1" name="$2"
  [ -f "${source}" ] || die 97 "missing lane input: ${source}"
  cp -- "${source}" "inputs/${name}" || die 97 "cannot snapshot ${source}"
}
snapshot "${SCRATCH}/profile_${KEY}.csv" profile.csv
snapshot "${SCRATCH}/targets_${KEY}.yaml" targets.yaml
snapshot "${SCRATCH}/forestmodel.xml" forestmodel.xml
snapshot "${SCRATCH}/fragments_proxy.parquet" fragments_proxy.parquet
snapshot "${SCRATCH}/build_profile_schedule.py" build_profile_schedule.py

# --- steps -------------------------------------------------------------------
if [ -z "${FAILED}" ]; then
  run_step build "${WS4}" build --xml inputs/forestmodel.xml \
      --fragments inputs/fragments_proxy.parquet --out compiled
else skip build; fi

if [ -z "${FAILED}" ]; then
  run_step validate "${WS4}" validate --dataset compiled
else skip validate; fi

if [ -z "${FAILED}" ]; then
  run_step seed python3 inputs/build_profile_schedule.py \
      --dataset compiled --profile inputs/profile.csv \
      --out seed.csv --summary seed.summary.json
else skip seed; fi

if [ -z "${FAILED}" ]; then
  run_step simulate "${WS4}" simulate --dataset compiled --schedule seed.csv \
      --years 200 --out run
else skip simulate; fi

if [ -z "${FAILED}" ]; then
  run_step report "${WS4}" report --run run --targets inputs/targets.yaml
else skip report; fi

# --- tool identity -----------------------------------------------------------
WS4_VERSION=""
WS4_ORIGIN=""
if [ -x "${WS4_PYTHON}" ]; then
  WS4_VERSION="$("${WS4_PYTHON}" -c 'import importlib.metadata as m; print(m.version("ws4"))' 2>/dev/null || true)"
  WS4_ORIGIN="$("${WS4_PYTHON}" -c 'import importlib.util as u; s = u.find_spec("ws4"); print(s.origin if s else "")' 2>/dev/null || true)"
fi
WS4_SOURCE_REVISION=""
if [ -n "${WS4_ORIGIN}" ] && command -v git >/dev/null 2>&1; then
  WS4_SOURCE_REVISION="$(git -C "$(dirname "${WS4_ORIGIN}")" rev-parse HEAD 2>/dev/null || true)"
fi

# --- status ------------------------------------------------------------------
PUBLISHED="$(
  python3 "${STATUS_PUBLISHER}" "${LANE_DIR}" "${KEY}" "${RUN_ID}" \
    --ws4-path "${WS4}" \
    --ws4-version "${WS4_VERSION}" \
    --ws4-source-revision "${WS4_SOURCE_REVISION}"
)" || die 97 "lane_status.json could not be published"

[ -s "${STATUS_FILE}" ] || die 97 "lane_status.json was not written"

case "${PUBLISHED}" in
  *ALL_STEPS_OK=1*) ;;
  *) echo "LANE FAILED at step ${FAILED:-unknown}; downstream steps recorded as skipped"
     exit 1 ;;
esac

echo "LANE OK: all five steps succeeded in ${LANE_DIR}"
exit 0
