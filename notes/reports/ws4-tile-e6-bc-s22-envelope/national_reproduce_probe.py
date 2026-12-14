#!/usr/bin/env python3
"""One-off probe: does measure_national.measure_tile reproduce its own committed
result for this tile, bit for bit, in this process?"""

import json
import sys
from pathlib import Path

sys.path.insert(0, "/tmp/opencode/national_envelope")
import measure_national as nat  # noqa: E402

committed = json.loads(
    Path("/tmp/opencode/national_envelope/results/E6-BC-S22.json").read_text()
)
fresh = nat.measure_tile("E6-BC-S22")

keys = sorted(set(committed) | set(fresh))
worst = []
for key in keys:
    a = committed.get(key)
    b = fresh.get(key)
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        if a != b:
            worst.append((abs(a - b), key, a, b))
    elif a != b:
        worst.append((float("inf"), key, a, b))
worst.sort(reverse=True)
print(f"{len(worst)} of {len(keys)} keys differ")
for difference, key, a, b in worst[:25]:
    print(f"  {key}: committed={a!r} fresh={b!r} difference={difference!r}")
