#!/usr/bin/env bash
# Shard the 454 built BC tiles across worker processes and measure each tile's
# supply inputs.  Re-running is safe: a tile whose record already exists is
# skipped, so an interrupted run resumes rather than repeating work.
set -uo pipefail

ROOT="/tmp/opencode/pw"
SHARDS="${1:-14}"
SLUGS="${ROOT}/slugs.txt"

python3 - "${SLUGS}" <<'PY'
import json
import sys
from pathlib import Path

allocation = json.loads(Path("/tmp/opencode/bc_province/allocation.json").read_text())
slugs = [row["slug"] for row in allocation["tiles"]]
Path(sys.argv[1]).write_text("\n".join(slugs) + "\n", encoding="utf-8")
print(f"{len(slugs)} slugs")
PY

mkdir -p "${ROOT}/logs"
for shard in $(seq 0 $((SHARDS - 1))); do
  mapfile -t TILES < <(awk -v s="${shard}" -v n="${SHARDS}" 'NR % n == s' "${SLUGS}")
  python3 "${ROOT}/extract_tile_supply.py" "${ROOT}" "${TILES[@]}" \
    > "${ROOT}/logs/shard_${shard}.log" 2>&1 &
done
wait
echo "ALL SHARDS DONE"
grep -l "FAILED" "${ROOT}"/logs/shard_*.log 2>/dev/null | head -20
