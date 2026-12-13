#!/usr/bin/env bash
# Run the five lane steps in order, writing an exit file for every one of them.
set -u
cd /tmp/opencode/scanfi-tile-mf || exit 99
WS4=/tmp/opencode/venv-ws4-main/bin/ws4

run_step() {
  local name="$1"
  shift
  "$@" > "${name}.stdout.txt" 2> "${name}.stderr.txt"
  local code=$?
  echo "EXIT=${code}" > "${name}.exit.txt"
  echo "${name}: EXIT=${code}"
  return 0
}

run_step build "$WS4" build --xml forestmodel.xml --fragments fragments_proxy.parquet --out compiled
run_step validate "$WS4" validate --dataset compiled
run_step seed python3 build_profile_schedule.py --dataset compiled --profile profile.csv --out seed.csv --summary seed.summary.json
run_step simulate "$WS4" simulate --dataset compiled --schedule seed.csv --years 200 --out run
run_step report "$WS4" report --run run --targets targets.yaml
