#!/usr/bin/env bash
# Run the five lane steps for one derived target in a fresh, run-specific directory.
#
# Usage: run_lane_derived.sh <basis-key> [run-id]
#
# Every step writes into lanes/<key>/<run-id>/ so a failed seed can never leave a
# stale schedule for a later run to consume. The first failing step stops the
# lane: the remaining steps are recorded as "skipped" and the script returns
# nonzero. lane_status.json binds the run to the hashes of the profile, the
# targets, the compiled dataset and the seed schedule, so a verdict can refuse to
# describe artifacts it did not produce.
set -u
cd /tmp/opencode/scanfi-tile-bc || exit 99

KEY="${1:?usage: run_lane_derived.sh <basis-key> [run-id]}"
RUN_ID="${2:-$(date -u +%Y%m%dT%H%M%SZ)}"
WS4=/tmp/opencode/venv-ws4-main/bin/ws4
LANE_DIR="/tmp/opencode/scanfi-tile-bc/lanes/${KEY}/${RUN_ID}"

PROFILE="profile_${KEY}.csv"
TARGETS="targets_${KEY}.yaml"

mkdir -p "${LANE_DIR}" || exit 98
cd "${LANE_DIR}" || exit 98

STATUS_FILE="lane_status.json"
STEPS=(build validate seed simulate report)

declare -A STATUS
FAILED=""

record() {
  local name="$1" code="$2"
  echo "EXIT=${code}" > "${name}.exit.txt"
  if [ "${code}" -eq 0 ]; then STATUS["${name}"]="ok"; else STATUS["${name}"]="failed"; fi
}

skip() {
  local name="$1"
  echo "SKIPPED" > "${name}.exit.txt"
  STATUS["${name}"]="skipped"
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

hash_file() {
  sha256sum "$1" | cut -d' ' -f1
}

# --- steps -------------------------------------------------------------------
if [ -z "${FAILED}" ]; then
  run_step build "$WS4" build --xml /tmp/opencode/scanfi-tile-bc/forestmodel.xml \
      --fragments /tmp/opencode/scanfi-tile-bc/fragments_proxy.parquet --out compiled
else skip build; fi

if [ -z "${FAILED}" ]; then
  run_step validate "$WS4" validate --dataset compiled
else skip validate; fi

if [ -z "${FAILED}" ]; then
  run_step seed python3 /tmp/opencode/scanfi-tile-bc/build_profile_schedule.py \
      --dataset compiled --profile "/tmp/opencode/scanfi-tile-bc/${PROFILE}" \
      --out seed.csv --summary seed.summary.json
else skip seed; fi

if [ -z "${FAILED}" ]; then
  run_step simulate "$WS4" simulate --dataset compiled --schedule seed.csv \
      --years 200 --out run
else skip simulate; fi

if [ -z "${FAILED}" ]; then
  run_step report "$WS4" report --run run \
      --targets "/tmp/opencode/scanfi-tile-bc/${TARGETS}"
else skip report; fi

# --- hashes ------------------------------------------------------------------
PROFILE_SHA=""; TARGETS_SHA=""; SCHEDULE_SHA=""; COMPILED_SHA=""
if [ -f "/tmp/opencode/scanfi-tile-bc/${PROFILE}" ]; then
  PROFILE_SHA="$(hash_file "/tmp/opencode/scanfi-tile-bc/${PROFILE}")"
fi
if [ -f "/tmp/opencode/scanfi-tile-bc/${TARGETS}" ]; then
  TARGETS_SHA="$(hash_file "/tmp/opencode/scanfi-tile-bc/${TARGETS}")"
fi
if [ -f seed.csv ]; then SCHEDULE_SHA="$(hash_file seed.csv)"; fi
if [ -f compiled/manifest.json ]; then
  COMPILED_SHA="$(hash_file compiled/manifest.json)"
fi

TABLE_HASHES="{}"
if [ -d compiled ]; then
  TABLE_HASHES="$(python3 - <<'PY'
import hashlib, json, pathlib
root = pathlib.Path("compiled")
out = {}
for name in ("fragments", "treatments", "products", "features", "curves"):
    path = root / f"{name}.parquet"
    if path.is_file():
        out[name] = hashlib.sha256(path.read_bytes()).hexdigest()
print(json.dumps(out, sort_keys=True))
PY
)"
fi

# --- status ------------------------------------------------------------------
python3 - "$STATUS_FILE" "$KEY" "$RUN_ID" "$LANE_DIR" "$PROFILE_SHA" "$TARGETS_SHA" \
  "$SCHEDULE_SHA" "$COMPILED_SHA" "$TABLE_HASHES" \
  "${STATUS[build]:-not run}" "${STATUS[validate]:-not run}" "${STATUS[seed]:-not run}" \
  "${STATUS[simulate]:-not run}" "${STATUS[report]:-not run}" <<'PY'
import json, sys
(out, key, run_id, lane_dir, profile_sha, targets_sha, schedule_sha, compiled_sha,
 table_hashes, build, validate, seed, simulate, report) = sys.argv[1:15]
statuses = {"build": build, "validate": validate, "seed": seed,
            "simulate": simulate, "report": report}
all_ok = all(value == "ok" for value in statuses.values())
document = {
    "key": key,
    "run_id": run_id,
    "lane_dir": lane_dir,
    "statuses": statuses,
    "all_steps_ok": all_ok,
    "failed_step": None if all_ok else next(
        (name for name, value in statuses.items() if value != "ok"), None),
    "hashes": {
        "profile_sha256": profile_sha or None,
        "targets_sha256": targets_sha or None,
        "schedule_sha256": schedule_sha or None,
        "compiled_manifest_sha256": compiled_sha or None,
        "compiled_tables_sha256": json.loads(table_hashes),
    },
}
open(out, "w", encoding="utf-8").write(json.dumps(document, indent=2) + "\n")
PY

if [ -n "${FAILED}" ]; then
  echo "LANE FAILED at step ${FAILED}; downstream steps recorded as skipped"
  exit 1
fi

echo "LANE OK: all five steps succeeded in ${LANE_DIR}"
exit 0
