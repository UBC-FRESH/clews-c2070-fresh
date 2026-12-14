#!/usr/bin/env python3
"""Parse Open Canada CKAN package_show payloads for the two provincial FMU layers.

Reports, per package: title, licence fields as actually recorded, and every
resource (name, format, url) so the recorded download URLs can be cited.
"""

import json
import sys
from pathlib import Path

SCRATCH = Path("/tmp/opencode")
PACKAGES = {
    "ontario_forest_management_units": SCRATCH / "ckan_on.json",
    "manitoba_forest_management_boundaries": SCRATCH / "ckan_mb.json",
}

LICENCE_KEYS = (
    "license_title",
    "license_id",
    "license_url",
    "license",
    "access_rights",
    "use_constraints",
    "legal_constraints",
    "rights",
    "licence",
    "license_translated",
)


def load(path: Path) -> dict:
    if not path.exists():
        raise SystemExit(f"missing payload: {path}")
    payload = json.loads(path.read_text())
    if not payload.get("success"):
        raise SystemExit(f"CKAN returned success=false for {path}")
    return payload["result"]


def describe(package_id: str, path: Path) -> None:
    pkg = load(path)
    print(f"\n{'=' * 78}\n{package_id}\n{'=' * 78}")
    print(f"title            : {pkg.get('title')}")
    print(f"name             : {pkg.get('name')}")
    print(f"organization     : {(pkg.get('organization') or {}).get('title')}")
    print(f"metadata_created : {pkg.get('metadata_created')}")
    print(f"metadata_modified: {pkg.get('metadata_modified')}")
    print(f"date_published   : {pkg.get('date_published')}")

    print("\n-- licence / constraint fields as recorded --")
    found_any = False
    for key in LICENCE_KEYS:
        value = pkg.get(key)
        if value not in (None, "", []):
            found_any = True
            print(f"  {key:20s} = {value!r}")
    if not found_any:
        print("  (none of the top-level licence keys are populated)")

    extras = pkg.get("extras") or []
    print("\n-- extras (may carry licence/constraint text) --")
    for extra in extras:
        key = extra.get("key", "")
        value = extra.get("value", "")
        if any(token in key.lower() for token in ("licen", "licen", "constraint", "right", "access", "legal")):
            print(f"  {key:28s} = {str(value)[:400]!r}")

    resources = pkg.get("resources") or []
    print(f"\n-- resources ({len(resources)}) --")
    for index, resource in enumerate(resources, start=1):
        print(f"  [{index}] name   : {resource.get('name')}")
        print(f"      format : {resource.get('format')}")
        print(f"      url    : {resource.get('url')}")
        print(f"      type   : {resource.get('resource_type')}")
        print(f"      size   : {resource.get('size')}")
        if resource.get("language"):
            print(f"      lang   : {resource.get('language')}")


def main() -> int:
    for package_id, path in PACKAGES.items():
        describe(package_id, path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
