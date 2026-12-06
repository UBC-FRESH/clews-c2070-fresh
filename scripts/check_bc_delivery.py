#!/usr/bin/env python3
"""Pre-delivery validator for the final BC yield-curve layer.

The gate is deliberately hard.  Exit status 0 means the page, payload, and
panel package satisfy the delivery directive; exit status 1 means one or more
checks failed and the exact failure list is printed at the end.

Required delivery contract
--------------------------
* Page: HTTP 200, the versioned ``final-bc-layer.js?v=final-20261206g`` script
  reference, a ``data-chart-build`` marker, exactly 1,647 key options, and a
  live 200-point ECharts curve from age 1 through 200.  The browser console
  and page error lists must be empty, and the chart screenshot must be
  nonblank.
* Payload: 1,647 unique keys covering 47,523,330.7 ha, no unmatched key,
  finite whole-key VRI comparison fields, finite stocked-subset fields where a
  stocked subset exists (a null stocked ratio is permitted only on
  ``stocked_status=no_stocked_subset`` keys), and a 200-point finite chosen
  curve for every curve.  The only permitted source labels are ``tile_exact``,
  ``cross_tile_exact``, and ``cross_tile_group``; those labels must account
  for 100% of mapped area.  No curve may have CMAI age 2, 20, or 24.
* Panels: the current RYSC overview, outlier panel, and ``PANELS.md`` under
  ``tmp/bc_all/vri_full_join/final/panels_rysc`` must exist.  ``PANELS.md``
  must be the current ``Final RYSC curve panels`` document and contain a
  ``## Human inspection`` section with a non-empty defect list.  Aesthetics
  are intentionally not judged here.

Usage
-----
Run from the repository root.  The page gate requires Playwright in the
active interpreter, so use the repository virtual environment in this
workspace::

    python scripts/check_bc_delivery.py
    python scripts/check_bc_delivery.py \
        --url http://127.0.0.1:8131/bc-v310-review.html
    python scripts/check_bc_delivery.py --self-test
    python scripts/check_bc_delivery.py --dashboard

    .venv/bin/python scripts/check_bc_delivery.py

``--self-test`` runs the same checks against the current artifacts and prints
the expected current-state failures; it does not write page or data files.
The only write is the required chart screenshot under the panels directory.
``--dashboard`` is opt-in because the dashboard workflow can be slow.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import struct
import subprocess
import sys
import urllib.error
import urllib.request
import zlib
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_URL = "http://127.0.0.1:8012/bc-v310-review.html"
DEFAULT_JSON = REPO_ROOT / "ui/public/data/yield_curves/final_bc_layer.json"
DEFAULT_PANELS = REPO_ROOT / "tmp/bc_all/vri_full_join/final/panels_rysc"
SCREENSHOT_FILENAME = "validator_chart.png"

EXPECTED_KEYS = 1_647
EXPECTED_AREA_HA = 47_523_330.7
EXPECTED_CURVE_POINTS = 200
SCRIPT_MARKER = "final-bc-layer.js?v=final-20261206g"
CHART_BUILD_MARKER = "data-chart-build"
STOCKED_PRIMARY_MARKER = 'id="final-meta-stocked-ratio"'
WHOLE_KEY_DIAGNOSTIC_MARKER = "Whole-key mean ratio"
NO_STOCKED_CAPTION = "No stocked subset; stand-level scaled curve only."
NO_STOCKED_STATUS = "no_stocked_subset"
STOCKED_STATUS_VALUES = frozenset({"stocked_subset", NO_STOCKED_STATUS})
ALLOWED_SOURCES = ("tile_exact", "cross_tile_exact", "cross_tile_group")
FORBIDDEN_CMAI_AGES = frozenset({2, 20, 24})
CMAI_BIN_UPPER_BOUNDS = (
    ("0-19", 20),
    ("20-39", 40),
    ("40-59", 60),
    ("60-79", 80),
    ("80-99", 100),
    ("100-119", 120),
    ("120-139", 140),
    ("140-159", 160),
    ("160-179", 180),
    ("180-200", 201),
)
CMAI_BIN_LABELS = tuple(label for label, _ in CMAI_BIN_UPPER_BOUNDS) + ("201+",)
VRI_COMPARISON_FIELDS = (
    "vri_age_mean",
    "vri_volume_m3ha",
    "curve_volume_at_vri_age_m3ha",
    "ratio",
)
STOCKED_FINITE_FIELDS = (
    "stocked_area_ha",
    "stocked_pct",
    "sparse_share_pct",
)
STOCKING_FIELDS = (
    "stocking_factor",
    "stocking_factor_median",
    "scaled_curve_at_vri_age",
    "scaled_merch_at_vri_age",
    "scaled_merch_at_rotation",
    "ws4_rotation_age",
)
STOCKING_NOTE_MARKER = "Scaled by per-stand stocking"
STOCKING_DECISION_MARKER = (
    "Accepted Option A: stand-level calibration in WS4; raw RSYC curve "
    "exact; extends to provinces with VRI but no PSP/curve data"
)
STOCKING_BASIS = "psp_dwb_12_5_over_wsv_7_5"
STOCKING_CAP = 10.0
STOCKING_BASIS_NOTE_MARKERS = ("12.5 cm net", "PSP")
STOCKING_CAP_NOTE_MARKERS = ("bounded 0–10", "can exceed 2", "not refit")
H4_KEY = "H4|SBPS|PINU.CON"
H4_STOCKED_RATIO_MIN = 1.04
H4_STOCKED_RATIO_MAX = 1.06
H4_CURVE_ID = "rsyc_volume_national_tile_pinu_con_h4"
H4_SOURCE_LABEL = "tile_exact"
H4_NOTE = "tile_model_no_bec"
REQUIRED_PANEL_FILES = ("all_curves_overview.png", "outliers.png", "PANELS.md")
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
PANELS_CURRENT_MARKER = "Final RYSC curve panels"
HUMAN_INSPECTION_HEADING = re.compile(r"(?m)^##[ \t]+Human inspection[ \t]*$")
NEXT_SECTION_HEADING = re.compile(r"(?m)^#{1,2}[ \t]+\S")
MARKDOWN_LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])[ \t]+(.+?)\s*$")
NON_DEFECT_VALUES = frozenset(
    {
        "none",
        "none.",
        "no defect",
        "no defects",
        "no defect found",
        "no defects found",
        "n/a",
        "na",
        "nil",
        "tbd",
        "todo",
        "pending",
    }
)

BROWSER_STATE_JS = r"""
() => {
  const container = document.getElementById('final-curve-chart');
  const select = document.getElementById('final-key');
  const state = {
    ready: container ? container.getAttribute('data-ready') : null,
    error: container ? container.getAttribute('data-error') : null,
    keyOptions: select ? select.options.length : 0,
    chartExists: Boolean(container),
    series: null,
    seriesError: null
  };
  if (!container) {
    state.seriesError = '#final-curve-chart is missing';
    return state;
  }
  if (!window.echarts || typeof window.echarts.getInstanceByDom !== 'function') {
    state.seriesError = 'ECharts is unavailable';
    return state;
  }
  const chart = window.echarts.getInstanceByDom(container);
  if (!chart) {
    state.seriesError = 'ECharts instance is missing';
    return state;
  }
  const option = chart.getOption();
  const series = option && option.series && option.series[0] && option.series[0].data;
  if (!Array.isArray(series)) {
    state.seriesError = 'series[0].data is missing';
    return state;
  }
  state.series = series;
  return state;
}
"""


@dataclass(frozen=True)
class CheckResult:
    """One named gate result."""

    check_id: str
    ok: bool
    detail: str


class Report:
    """Collect gate results and print them in a stable, readable format."""

    def __init__(self) -> None:
        self.results: list[CheckResult] = []

    def add(self, check_id: str, ok: bool, detail: str) -> bool:
        result = CheckResult(check_id=check_id, ok=bool(ok), detail=detail)
        self.results.append(result)
        self._print_result(result)
        return result.ok

    def note(self, message: str) -> None:
        print(f"INFO  {message}")

    @property
    def failures(self) -> list[CheckResult]:
        return [result for result in self.results if not result.ok]

    @staticmethod
    def _print_result(result: CheckResult) -> None:
        lines = result.detail.splitlines() or [""]
        print(f"{'PASS' if result.ok else 'FAIL'}  {result.check_id}: {lines[0]}")
        for line in lines[1:]:
            print(f"      {line}")


def finite_number(value: Any) -> float | None:
    """Return a finite float, or None when the value is not a real number."""

    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def format_number_list(items: list[str], limit: int = 8) -> str:
    """Format a bounded list of names for a failure message."""

    shown = items[:limit]
    suffix = f" (+{len(items) - limit} more)" if len(items) > limit else ""
    return ", ".join(shown) + suffix


def format_source_area(
    label: str, stats: dict[str, float | int], total_area: float
) -> str:
    """Format one non-RYSC source row for the share failure message."""

    area = float(stats["area"])
    share = (
        f"{100.0 * area / total_area:.4f}%"
        if total_area > 0
        else "share unavailable (zero area)"
    )
    return (
        f"- {label}: {int(stats['keys']):,} keys, "
        f"{area:,.1f} ha, {share}"
    )


def resolve_cli_path(path: Path) -> Path:
    """Resolve an explicit relative path against the invocation directory."""

    return path if path.is_absolute() else (Path.cwd() / path).resolve()


def fetch_page(url: str) -> tuple[int | None, str, str | None]:
    """Fetch one page, returning status, decoded body, and transport error."""

    try:
        with urllib.request.urlopen(url, timeout=30) as response:
            body = response.read()
            return response.status, body.decode("utf-8", errors="replace"), None
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        return exc.code, body, f"HTTP {exc.code}"
    except Exception as exc:  # noqa: BLE001 - report all transport failures
        return None, "", f"{type(exc).__name__}: {exc}"


def check_page(url: str, screenshot: Path, report: Report) -> None:
    """Run the HTTP/HTML contract and the Playwright chart checks."""

    print("\n== PAGE ==")
    status, html, error = fetch_page(url)
    if status is None:
        report.add(
            "page.http",
            False,
            f"request to {url} failed: {error}",
        )
        return

    report.add(
        "page.http",
        status == 200,
        f"HTTP {status} from {url}",
    )
    if status != 200:
        return

    report.add(
        "page.body",
        bool(html.strip()),
        f"{len(html):,} characters of HTML",
    )
    report.add(
        "page.script_version",
        SCRIPT_MARKER in html,
        (
            f"found {SCRIPT_MARKER!r}"
            if SCRIPT_MARKER in html
            else f"missing required script reference {SCRIPT_MARKER!r}"
        ),
    )
    report.add(
        "page.chart_build",
        CHART_BUILD_MARKER in html,
        (
            f"found {CHART_BUILD_MARKER!r}"
            if CHART_BUILD_MARKER in html
            else f"missing required {CHART_BUILD_MARKER!r} marker"
        ),
    )
    report.add(
        "page.stocked_primary",
        STOCKED_PRIMARY_MARKER in html and WHOLE_KEY_DIAGNOSTIC_MARKER in html,
        (
            "stocked ratio is the primary metadata field and the whole-key "
            "mean ratio is labelled as the diagnostic"
            if STOCKED_PRIMARY_MARKER in html and WHOLE_KEY_DIAGNOSTIC_MARKER in html
            else "the stocked ratio is not the primary metadata field or the "
            "whole-key diagnostic label is missing"
        ),
    )
    report.add(
        "page.no_stocked_caption",
        NO_STOCKED_CAPTION in html,
        (
            f"found {NO_STOCKED_CAPTION!r}"
            if NO_STOCKED_CAPTION in html
            else f"missing no-stocked-subset caption {NO_STOCKED_CAPTION!r}"
        ),
    )
    report.add(
        "page.stocking_note",
        STOCKING_NOTE_MARKER in html,
        (
            f"found {STOCKING_NOTE_MARKER!r}"
            if STOCKING_NOTE_MARKER in html
            else f"missing required stocking note {STOCKING_NOTE_MARKER!r}"
        ),
    )
    report.add(
        "page.stocking_decision",
        STOCKING_DECISION_MARKER in html,
        (
            "page states the accepted Option A WS4/estate calibration"
            if STOCKING_DECISION_MARKER in html
            else "page lacks the accepted Option A decision note"
        ),
    )
    missing_basis = [
        marker for marker in STOCKING_BASIS_NOTE_MARKERS if marker not in html
    ]
    report.add(
        "page.stocking_basis",
        not missing_basis,
        (
            "page states the 12.5 cm net/PSP stocking basis"
            if not missing_basis
            else "page lacks stocking basis markers: "
            + format_number_list(missing_basis)
        ),
    )
    missing_cap_note = [
        marker for marker in STOCKING_CAP_NOTE_MARKERS if marker not in html
    ]
    report.add(
        "page.stocking_cap_note",
        not missing_cap_note,
        (
            "page states the 0–10 level/stocking factor bound, the >2 case, "
            "and that the raw curve is not refit"
            if not missing_cap_note
            else "page lacks stocking cap-note markers: "
            + format_number_list(missing_cap_note)
        ),
    )
    check_page_playwright(url, screenshot, report)


def check_page_playwright(url: str, screenshot: Path, report: Report) -> None:
    """Load the page in headless Chromium and inspect the live chart."""

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        report.add(
            "page.playwright",
            False,
            "Playwright is not installed in this interpreter; run with "
            ".venv/bin/python so the browser checks can execute",
        )
        return

    console_errors: list[str] = []
    page_errors: list[str] = []
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            try:
                page = browser.new_page(viewport={"width": 1440, "height": 1100})
                page.on(
                    "console",
                    lambda message: console_errors.append(message.text)
                    if message.type == "error"
                    else None,
                )
                page.on("pageerror", lambda exception: page_errors.append(str(exception)))
                page.goto(url, wait_until="domcontentloaded", timeout=45_000)

                wait_error: str | None = None
                try:
                    page.wait_for_function(
                        """
                        () => {
                          const el = document.getElementById('final-curve-chart');
                          return Boolean(el) && (
                            el.getAttribute('data-ready') === 'true' ||
                            el.getAttribute('data-error') === 'true'
                          );
                        }
                        """,
                        timeout=45_000,
                    )
                except Exception as exc:  # noqa: BLE001 - report browser timeout
                    wait_error = str(exc).splitlines()[0]

                state = page.evaluate(BROWSER_STATE_JS)
                check_browser_state(state, wait_error, report)

                page.wait_for_timeout(750)
                try:
                    screenshot.parent.mkdir(parents=True, exist_ok=True)
                    page.locator("#final-curve-chart").screenshot(
                        path=str(screenshot), timeout=20_000
                    )
                    report.add("page.screenshot", True, str(screenshot))
                    nonblank, detail = png_is_nonblank(screenshot)
                    report.add("page.screenshot_nonblank", nonblank, detail)
                except Exception as exc:  # noqa: BLE001 - report browser failure
                    report.add(
                        "page.screenshot",
                        False,
                        f"{screenshot}: {type(exc).__name__}: {exc}",
                    )
                    report.add(
                        "page.screenshot_nonblank",
                        False,
                        "not evaluated because the screenshot failed",
                    )

                report.add(
                    "page.console_errors",
                    not console_errors,
                    (
                        "0 console errors"
                        if not console_errors
                        else f"{len(console_errors)} console errors: "
                        + format_number_list(console_errors)
                    ),
                )
                report.add(
                    "page.page_errors",
                    not page_errors,
                    (
                        "0 page errors"
                        if not page_errors
                        else f"{len(page_errors)} page errors: "
                        + format_number_list(page_errors)
                    ),
                )
            finally:
                browser.close()
    except Exception as exc:  # noqa: BLE001 - report launch/session failure
        report.add(
            "page.playwright",
            False,
            f"headless Chromium session failed: {type(exc).__name__}: {exc}",
        )


def check_browser_state(
    state: dict[str, Any], wait_error: str | None, report: Report
) -> None:
    """Validate the browser state returned by ``BROWSER_STATE_JS``."""

    ready = state.get("ready") == "true"
    chart_error = state.get("error") == "true"
    if ready:
        readiness_detail = "chart signalled data-ready"
    elif chart_error:
        readiness_detail = "chart signalled data-error while loading the payload"
    else:
        readiness_detail = "chart did not reach data-ready"
        if wait_error:
            readiness_detail += f" ({wait_error})"
    report.add("page.chart_ready", ready, readiness_detail)

    key_options = state.get("keyOptions")
    key_options = key_options if isinstance(key_options, int) else 0
    report.add(
        "page.key_options",
        key_options == EXPECTED_KEYS,
        f"{key_options:,} #final-key options (expected {EXPECTED_KEYS:,})",
    )

    chart_exists = bool(state.get("chartExists"))
    report.add(
        "page.chart_exists",
        chart_exists,
        "#final-curve-chart present" if chart_exists else "#final-curve-chart missing",
    )

    series = state.get("series")
    if not isinstance(series, list):
        report.add(
            "page.series_length",
            False,
            f"series[0].data unavailable: {state.get('seriesError') or 'unknown error'}",
        )
        return

    report.add(
        "page.series_length",
        len(series) == EXPECTED_CURVE_POINTS,
        f"{len(series)} points (expected {EXPECTED_CURVE_POINTS})",
    )

    points: list[tuple[float, float]] = []
    malformed: list[int] = []
    for index, point in enumerate(series):
        if not isinstance(point, (list, tuple)) or len(point) < 2:
            malformed.append(index)
            continue
        x_value = finite_number(point[0])
        y_value = finite_number(point[1])
        if x_value is None or y_value is None:
            malformed.append(index)
            continue
        points.append((x_value, y_value))

    report.add(
        "page.series_points",
        not malformed,
        (
            f"all {len(points)} points are finite [x, y] pairs"
            if not malformed
            else f"{len(malformed)} malformed/non-finite points at indexes "
            + format_number_list([str(index) for index in malformed])
        ),
    )

    first_ok = bool(points) and points[0][0] == 1.0
    last_ok = bool(points) and points[-1][0] == float(EXPECTED_CURVE_POINTS)
    first_text = f"({points[0][0]:g}, {points[0][1]:g})" if points else "missing"
    last_text = f"({points[-1][0]:g}, {points[-1][1]:g})" if points else "missing"
    report.add(
        "page.series_endpoints",
        first_ok and last_ok,
        f"first={first_text}, last={last_text}; expected x=1 and x=200",
    )

    diagonal = [
        (index, x_value, y_value)
        for index, (x_value, y_value) in enumerate(points)
        if x_value == y_value
    ]
    report.add(
        "page.series_diagonal",
        not diagonal,
        (
            "no point has x == y"
            if not diagonal
            else f"{len(diagonal)} points have x == y, first at index "
            f"{diagonal[0][0]} ({diagonal[0][1]:g}, {diagonal[0][2]:g})"
        ),
    )

    if points:
        y_values = [point[1] for point in points]
        y_min = min(y_values)
        y_max = max(y_values)
        y_span = y_max - y_min
    else:
        y_min = y_max = y_span = 0.0
    report.add(
        "page.series_y_range",
        y_span > 10.0,
        f"y range {y_span:.3f} m3/ha (min {y_min:.3f}, max {y_max:.3f}); "
        "expected > 10",
    )


def _unfilter_png_row(
    row: bytearray, previous: bytearray, filter_type: int, bytes_per_pixel: int
) -> None:
    """Reverse one PNG scanline filter in place."""

    stride = len(row)
    if filter_type == 0:
        return
    if filter_type == 1:
        for index in range(bytes_per_pixel, stride):
            row[index] = (row[index] + row[index - bytes_per_pixel]) & 0xFF
        return
    if filter_type == 2:
        for index in range(stride):
            row[index] = (row[index] + previous[index]) & 0xFF
        return
    if filter_type == 3:
        for index in range(stride):
            left = row[index - bytes_per_pixel] if index >= bytes_per_pixel else 0
            row[index] = (row[index] + ((left + previous[index]) >> 1)) & 0xFF
        return
    if filter_type == 4:
        for index in range(stride):
            left = row[index - bytes_per_pixel] if index >= bytes_per_pixel else 0
            above = previous[index]
            upper_left = previous[index - bytes_per_pixel] if index >= bytes_per_pixel else 0
            estimate = left + above - upper_left
            distance_left = abs(estimate - left)
            distance_above = abs(estimate - above)
            distance_upper_left = abs(estimate - upper_left)
            if distance_left <= distance_above and distance_left <= distance_upper_left:
                predictor = left
            elif distance_above <= distance_upper_left:
                predictor = above
            else:
                predictor = upper_left
            row[index] = (row[index] + predictor) & 0xFF
        return
    raise ValueError(f"unsupported PNG filter type {filter_type}")


def _png_luma_stats(path: Path) -> tuple[int, int, int, int, int]:
    """Decode a non-interlaced 8-bit PNG and return basic pixel statistics."""

    payload = path.read_bytes()
    if not payload.startswith(PNG_SIGNATURE):
        raise ValueError("bad PNG signature")

    offset = len(PNG_SIGNATURE)
    width = height = None
    bit_depth = color_type = interlace = None
    compressed = bytearray()
    while offset + 12 <= len(payload):
        length = struct.unpack(">I", payload[offset : offset + 4])[0]
        chunk_type = payload[offset + 4 : offset + 8]
        chunk = payload[offset + 8 : offset + 8 + length]
        if len(chunk) != length:
            raise ValueError("truncated PNG chunk")
        offset += 12 + length
        if chunk_type == b"IHDR":
            if length != 13:
                raise ValueError("bad IHDR length")
            (
                width,
                height,
                bit_depth,
                color_type,
                compression,
                filtering,
                interlace,
            ) = struct.unpack(">IIBBBBB", chunk)
            if compression != 0 or filtering != 0:
                raise ValueError("unsupported PNG compression/filter method")
        elif chunk_type == b"IDAT":
            compressed.extend(chunk)
        elif chunk_type == b"IEND":
            break

    if width is None or height is None or bit_depth is None or color_type is None:
        raise ValueError("PNG is missing IHDR")
    if width <= 0 or height <= 0:
        raise ValueError("PNG has no pixels")
    if bit_depth != 8:
        raise ValueError(f"unsupported PNG bit depth {bit_depth}")
    channels = {0: 1, 2: 3, 4: 2, 6: 4}.get(color_type)
    if channels is None:
        raise ValueError(f"unsupported PNG color type {color_type}")
    if interlace != 0:
        raise ValueError("interlaced PNG is not supported")

    raw = zlib.decompress(bytes(compressed))
    stride = width * channels
    expected_size = height * (stride + 1)
    if len(raw) < expected_size:
        raise ValueError("PNG image data is truncated")

    previous = bytearray(stride)
    min_luma = 255
    max_luma = 0
    colors: set[tuple[int, int, int]] = set()
    cursor = 0
    for _ in range(height):
        filter_type = raw[cursor]
        cursor += 1
        row = bytearray(raw[cursor : cursor + stride])
        cursor += stride
        _unfilter_png_row(row, previous, filter_type, channels)
        for x_index in range(width):
            base = x_index * channels
            if channels in (1, 2):
                red = green = blue = row[base]
            else:
                red, green, blue = row[base], row[base + 1], row[base + 2]
            luma = (299 * red + 587 * green + 114 * blue) // 1000
            min_luma = min(min_luma, luma)
            max_luma = max(max_luma, luma)
            if len(colors) < 4096:
                colors.add((red, green, blue))
        previous = row

    return width, height, min_luma, max_luma, len(colors)


def png_is_nonblank(path: Path) -> tuple[bool, str]:
    """Return whether a PNG has real pixel variation rather than one flat fill."""

    try:
        width, height, min_luma, max_luma, color_count = _png_luma_stats(path)
    except (OSError, ValueError, struct.error, zlib.error) as exc:
        return False, f"{path}: not a readable PNG ({type(exc).__name__}: {exc})"

    nonblank = (
        width >= 50
        and height >= 50
        and (max_luma - min_luma) >= 8
        and color_count >= 4
    )
    return nonblank, (
        f"{path}: {width}x{height}, luma {min_luma}..{max_luma}, "
        f"{color_count} distinct sampled colours"
    )


def load_payload(path: Path, report: Report) -> dict[str, Any] | None:
    """Read the payload and enforce only the structural boundary contract."""

    if not path.is_file():
        report.add("payload.file", False, f"missing payload: {path}")
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        report.add(
            "payload.file",
            False,
            f"{path}: {type(exc).__name__}: {exc}",
        )
        return None

    if not isinstance(payload, dict):
        report.add("payload.schema", False, "payload root is not a JSON object")
        return None
    keys = payload.get("keys")
    curves = payload.get("curves")
    if not isinstance(keys, list) or not isinstance(curves, dict):
        report.add(
            "payload.schema",
            False,
            "payload must contain a 'keys' list and a 'curves' object",
        )
        return None
    for index, record in enumerate(keys):
        if (
            not isinstance(record, dict)
            or not isinstance(record.get("key"), str)
            or not isinstance(record.get("curve_id"), str)
        ):
            report.add(
                "payload.schema",
                False,
                f"keys[{index}] must be an object with string 'key' and 'curve_id'",
            )
            return None

    report.add(
        "payload.file",
        True,
        f"{path} ({path.stat().st_size:,} bytes)",
    )
    return payload


def check_stocked_comparison(keys: list[dict[str, Any]], report: Report) -> None:
    """Validate the stocked-subset fields that replace the whole-key ratio."""

    print("\n== STOCKED VRI COMPARISON ==")
    for field in STOCKED_FINITE_FIELDS:
        bad = [
            record["key"]
            for record in keys
            if finite_number(record.get(field)) is None
        ]
        report.add(
            f"payload.field.{field}",
            not bad,
            (
                f"all {len(keys):,} keys have a finite {field}"
                if not bad
                else f"{len(bad)} keys lack a finite {field}: "
                + format_number_list(bad)
            ),
        )

    out_of_range = [
        record["key"]
        for record in keys
        if not (
            0.0
            <= (finite_number(record.get("stocked_pct")) or 0.0)
            <= 100.0
            and 0.0
            <= (finite_number(record.get("sparse_share_pct")) or 0.0)
            <= 100.0
        )
    ]
    report.add(
        "payload.stocked_share_range",
        not out_of_range,
        (
            "stocked_pct and sparse_share_pct are within 0..100"
            if not out_of_range
            else f"{len(out_of_range)} keys have an out-of-range share: "
            + format_number_list(out_of_range)
        ),
    )

    share_mismatch = []
    for record in keys:
        area = finite_number(record.get("area_ha"))
        stocked_area = finite_number(record.get("stocked_area_ha"))
        stocked_pct = finite_number(record.get("stocked_pct"))
        if area is None or stocked_area is None or stocked_pct is None or area <= 0:
            continue
        if abs(stocked_pct - 100.0 * stocked_area / area) > 0.01:
            share_mismatch.append(record["key"])
    report.add(
        "payload.stocked_share_identity",
        not share_mismatch,
        (
            "stocked_pct matches stocked_area_ha / area_ha"
            if not share_mismatch
            else f"{len(share_mismatch)} keys have an inconsistent stocked_pct: "
            + format_number_list(share_mismatch)
        ),
    )

    with_subset = [
        record
        for record in keys
        if (finite_number(record.get("stocked_area_ha")) or 0.0) > 0.0
    ]
    without_subset = len(keys) - len(with_subset)
    bad_status = [
        record["key"]
        for record in keys
        if record.get("stocked_status") not in STOCKED_STATUS_VALUES
    ]
    report.add(
        "payload.stocked_status",
        not bad_status,
        (
            f"all {len(keys):,} keys carry a valid stocked_status "
            "(stocked_subset or no_stocked_subset)"
            if not bad_status
            else f"{len(bad_status)} keys have an invalid stocked_status: "
            + format_number_list(bad_status)
        ),
    )
    status_mismatch = [
        record["key"]
        for record in keys
        if (
            (finite_number(record.get("stocked_area_ha")) or 0.0) > 0.0
            and record.get("stocked_status") != "stocked_subset"
        )
        or (
            (finite_number(record.get("stocked_area_ha")) or 0.0) <= 0.0
            and record.get("stocked_status") != NO_STOCKED_STATUS
        )
    ]
    report.add(
        "payload.stocked_status_identity",
        not status_mismatch,
        (
            "stocked_status matches whether the key has a stocked polygon"
            if not status_mismatch
            else f"{len(status_mismatch)} keys have a status/area mismatch: "
            + format_number_list(status_mismatch)
        ),
    )
    bad_null_policy = [
        record["key"]
        for record in keys
        if (
            record.get("stocked_ratio") is None
            and record.get("stocked_status") != NO_STOCKED_STATUS
        )
        or (
            record.get("stocked_status") == NO_STOCKED_STATUS
            and record.get("stocked_ratio") is not None
        )
    ]
    report.add(
        "payload.stocked_ratio_null_policy",
        not bad_null_policy,
        (
            f"a null stocked_ratio occurs only on {NO_STOCKED_STATUS} keys "
            f"({without_subset:,} keys), and every other key has a finite ratio"
            if not bad_null_policy
            else f"{len(bad_null_policy)} keys violate the null-ratio policy: "
            + format_number_list(bad_null_policy)
        ),
    )
    missing_median = [
        record["key"]
        for record in with_subset
        if finite_number(record.get("stocked_age_median")) is None
        or finite_number(record.get("stocked_volume_median")) is None
    ]
    report.add(
        "payload.stocked_median",
        not missing_median,
        (
            f"{len(with_subset):,} keys have a stocked subset with a finite "
            f"median age and volume; {without_subset:,} keys have no stocked "
            "polygon"
            if not missing_median
            else f"{len(missing_median)} stocked keys lack a median: "
            + format_number_list(missing_median)
        ),
    )

    missing_ratio = [
        record["key"]
        for record in with_subset
        if finite_number(record.get("stocked_curve_at_age")) is None
        or finite_number(record.get("stocked_ratio")) is None
    ]
    report.add(
        "payload.stocked_ratio",
        not missing_ratio,
        (
            f"{len(with_subset):,} stocked keys have a finite curve at the "
            "stocked median age and a finite stocked ratio"
            if not missing_ratio
            else f"{len(missing_ratio)} stocked keys lack a stocked ratio: "
            + format_number_list(missing_ratio)
        ),
    )

    ratio_identity = []
    for record in with_subset:
        curve_value = finite_number(record.get("stocked_curve_at_age"))
        volume = finite_number(record.get("stocked_volume_median"))
        ratio = finite_number(record.get("stocked_ratio"))
        if curve_value is None or volume is None or ratio is None or volume <= 0:
            continue
        if abs(curve_value / volume - ratio) > 0.001:
            ratio_identity.append(record["key"])
    report.add(
        "payload.stocked_ratio_identity",
        not ratio_identity,
        (
            "stocked_ratio equals curve at stocked median age / stocked median volume"
            if not ratio_identity
            else f"{len(ratio_identity)} keys have an inconsistent stocked ratio: "
            + format_number_list(ratio_identity)
        ),
    )

    high_volume_missing = [
        record["key"]
        for record in keys
        if (finite_number(record.get("high_volume_area_ha")) or 0.0) > 0.0
        and finite_number(record.get("high_volume_ratio")) is None
    ]
    high_volume_keys = sum(
        1
        for record in keys
        if (finite_number(record.get("high_volume_area_ha")) or 0.0) > 0.0
    )
    report.add(
        "payload.high_volume_ratio",
        not high_volume_missing,
        (
            f"{high_volume_keys:,} keys have a VRI >= 150 m3/ha subset with a "
            "finite high_volume_ratio"
            if not high_volume_missing
            else f"{len(high_volume_missing)} high-volume keys lack a ratio: "
            + format_number_list(high_volume_missing)
        ),
    )

    stocked_gt2_keys = [
        record
        for record in keys
        if (finite_number(record.get("stocked_ratio")) or 0.0) > 2.0
    ]
    stocked_gt2_curves = {str(record["curve_id"]) for record in stocked_gt2_keys}
    whole_gt2_keys = [
        record
        for record in keys
        if (finite_number(record.get("ratio")) or 0.0) > 2.0
    ]
    whole_gt2_curves = {str(record["curve_id"]) for record in whole_gt2_keys}
    report.note(
        "stocked ratio > 2: "
        f"{len(stocked_gt2_keys):,} keys / {len(stocked_gt2_curves):,} curves; "
        "whole-key ratio > 2: "
        f"{len(whole_gt2_keys):,} keys / {len(whole_gt2_curves):,} curves"
    )

    h4 = next((record for record in keys if record["key"] == H4_KEY), None)
    if h4 is None:
        report.add("payload.h4_reference", False, f"{H4_KEY} is missing")
        return
    h4_ratio = finite_number(h4.get("stocked_ratio"))
    h4_ok = (
        h4_ratio is not None
        and H4_STOCKED_RATIO_MIN <= h4_ratio <= H4_STOCKED_RATIO_MAX
    )
    report.add(
        "payload.h4_stocked_ratio",
        h4_ok,
        (
            f"{H4_KEY} stocked_ratio={h4_ratio} "
            f"(expected {H4_STOCKED_RATIO_MIN}-{H4_STOCKED_RATIO_MAX})"
            if h4_ok
            else f"{H4_KEY} stocked_ratio={h4_ratio}, expected "
            f"{H4_STOCKED_RATIO_MIN}-{H4_STOCKED_RATIO_MAX}"
        ),
    )
    h4_fields = (
        "stocked_area_ha",
        "stocked_pct",
        "stocked_age_median",
        "stocked_volume_median",
        "stocked_curve_at_age",
        "stocked_ratio",
        "high_volume_ratio",
        "sparse_share_pct",
    )
    h4_missing = [
        field for field in h4_fields if finite_number(h4.get(field)) is None
    ]
    report.add(
        "payload.h4_stocked_fields",
        not h4_missing,
        (
            f"{H4_KEY} has all eight stocked/high-volume fields; "
            f"stocked_ratio={h4_ratio}, whole-key ratio={h4.get('ratio')}"
            if not h4_missing
            else f"{H4_KEY} lacks finite fields: {', '.join(h4_missing)}"
        ),
    )
    h4_local_ok = (
        h4.get("curve_id") == H4_CURVE_ID
        and h4.get("source_label") == H4_SOURCE_LABEL
        and h4.get("note") == H4_NOTE
    )
    report.add(
        "payload.h4_local_curve",
        h4_local_ok,
        (
            f"{H4_KEY} uses curve_id={H4_CURVE_ID}, "
            f"source_label={H4_SOURCE_LABEL}, note={H4_NOTE}"
            if h4_local_ok
            else f"{H4_KEY} uses curve_id={h4.get('curve_id')}, "
            f"source_label={h4.get('source_label')}, note={h4.get('note')}"
        ),
    )


def check_stocking_basis(payload: dict[str, Any], report: Report) -> None:
    """Verify the payload declares the corrected 12.5 cm net basis."""

    stocking = payload.get("stocking")
    is_object = isinstance(stocking, dict)
    basis = stocking.get("basis") if is_object else None
    report.add(
        "payload.stocking_basis",
        is_object and basis == STOCKING_BASIS,
        (
            f"stocking basis is {STOCKING_BASIS!r}"
            if is_object and basis == STOCKING_BASIS
            else f"stocking basis is {basis!r}, expected {STOCKING_BASIS!r}"
        ),
    )
    required = (
        "vri_volume_basis",
        "curve_volume_basis",
        "conversion",
        "ratio_source",
        "factor_cap",
    )
    missing = (
        [field for field in required if stocking.get(field) in (None, "")]
        if is_object
        else list(required)
    )
    report.add(
        "payload.stocking_basis_fields",
        is_object and not missing,
        (
            "stocking metadata carries the basis, conversion and ratio source"
            if is_object and not missing
            else "stocking metadata lacks: " + format_number_list(missing)
        ),
    )
    factor_cap = stocking.get("factor_cap") if is_object else None
    report.add(
        "payload.stocking_cap",
        finite_number(factor_cap) == STOCKING_CAP,
        (
            f"stocking factor cap is {STOCKING_CAP:g}"
            if finite_number(factor_cap) == STOCKING_CAP
            else f"stocking factor cap is {factor_cap!r}, expected {STOCKING_CAP:g}"
        ),
    )


def check_stocking_scaler(keys: list[dict[str, Any]], report: Report) -> None:
    """Verify the key-level stocking fields are finite and bounded."""

    missing = [
        (record.get("key"), field)
        for record in keys
        for field in STOCKING_FIELDS
        if finite_number(record.get(field)) is None
    ]
    report.add(
        "payload.stocking_fields",
        not missing,
        (
            f"all {len(keys):,} keys have finite {', '.join(STOCKING_FIELDS)}"
            if not missing
            else f"{len(missing)} missing stocking values: "
            + format_number_list(
                [f"{key}:{field}" for key, field in missing]
            )
        ),
    )
    bad_factor = [
        (record.get("key"), finite_number(record.get("stocking_factor")))
        for record in keys
        if finite_number(record.get("stocking_factor")) is None
        or not 0.0
        <= float(finite_number(record.get("stocking_factor")))
        <= STOCKING_CAP
    ]
    report.add(
        "payload.stocking_factor_range",
        not bad_factor,
        (
            f"every stocking_factor is within 0..{STOCKING_CAP:g}"
            if not bad_factor
            else f"{len(bad_factor)} factors are outside 0..{STOCKING_CAP:g}: "
            + format_number_list(
                [f"{key} ({value})" for key, value in bad_factor]
            )
        ),
    )
    bad_scaled = [
        record.get("key")
        for record in keys
        if (
            finite_number(record.get("scaled_curve_at_vri_age")) is None
            or finite_number(record.get("scaled_curve_at_vri_age")) < 0.0
        )
    ]
    report.add(
        "payload.stocking_scaled",
        not bad_scaled,
        (
            "every scaled_curve_at_vri_age is finite and non-negative"
            if not bad_scaled
            else f"{len(bad_scaled)} keys have an invalid scaled curve: "
            + format_number_list(bad_scaled)
        ),
    )
    scaled_over_cap = [
        record.get("key")
        for record in keys
        if (
            finite_number(record.get("scaled_curve_at_vri_age")) is not None
            and finite_number(record.get("curve_volume_at_vri_age_m3ha")) is not None
            and float(finite_number(record.get("scaled_curve_at_vri_age")))
            > STOCKING_CAP
            * float(finite_number(record.get("curve_volume_at_vri_age_m3ha")))
            + 1e-6
        )
    ]
    report.add(
        "payload.stocking_scaled_cap",
        not scaled_over_cap,
        (
            f"every scaled curve is within {STOCKING_CAP:g}x the unscaled curve"
            if not scaled_over_cap
            else f"{len(scaled_over_cap)} keys exceed the {STOCKING_CAP:g}x cap: "
            + format_number_list(scaled_over_cap)
        ),
    )
    bad_rotation = [
        record.get("key")
        for record in keys
        if finite_number(record.get("ws4_rotation_age")) is None
        or not 1.0 <= float(finite_number(record.get("ws4_rotation_age"))) <= 200.0
    ]
    report.add(
        "payload.stocking_rotation",
        not bad_rotation,
        (
            "every ws4_rotation_age is within 1..200"
            if not bad_rotation
            else f"{len(bad_rotation)} keys have an invalid rotation age: "
            + format_number_list(bad_rotation)
        ),
    )


def check_payload(path: Path, report: Report) -> None:
    """Validate key coverage, VRI comparison, curves, sources, and CMAI."""

    print("\n== PAYLOAD ==")
    payload = load_payload(path, report)
    if payload is None:
        return

    keys: list[dict[str, Any]] = payload["keys"]
    curves: dict[str, Any] = payload["curves"]

    report.add(
        "payload.key_count",
        len(keys) == EXPECTED_KEYS,
        f"{len(keys):,} keys (expected {EXPECTED_KEYS:,})",
    )

    key_names = [record["key"] for record in keys]
    duplicate_keys = sorted(
        name for name, count in Counter(key_names).items() if count > 1
    )
    report.add(
        "payload.key_unique",
        not duplicate_keys,
        (
            f"{len(key_names):,} unique key names"
            if not duplicate_keys
            else f"{len(duplicate_keys)} duplicate key names: "
            + format_number_list(duplicate_keys)
        ),
    )

    missing_area = [record["key"] for record in keys if finite_number(record.get("area_ha")) is None]
    total_area = sum(finite_number(record.get("area_ha")) or 0.0 for record in keys)
    area_delta = total_area - EXPECTED_AREA_HA
    report.add(
        "payload.area_sum",
        not missing_area and abs(area_delta) <= 0.1,
        (
            f"{total_area:,.1f} ha (expected {EXPECTED_AREA_HA:,.1f} ha, "
            f"delta {area_delta:+.1f} ha)"
            if not missing_area
            else f"{len(missing_area)} keys lack a finite area_ha: "
            + format_number_list(missing_area)
        ),
    )

    unmatched = [record["key"] for record in keys if record["curve_id"] not in curves]
    report.add(
        "payload.unmatched",
        not unmatched,
        (
            f"0 unmatched keys ({len(keys):,} keys map into {len(curves):,} curves)"
            if not unmatched
            else f"{len(unmatched)} keys have no curve: "
            + format_number_list(unmatched)
        ),
    )

    for field in VRI_COMPARISON_FIELDS:
        bad_values = [
            record["key"]
            for record in keys
            if finite_number(record.get(field)) is None
        ]
        report.add(
            f"payload.field.{field}",
            not bad_values,
            (
                f"all {len(keys):,} keys have a finite {field}"
                if not bad_values
                else f"{len(bad_values)} keys lack a finite {field}: "
                + format_number_list(bad_values)
            ),
        )

    check_stocked_comparison(keys, report)
    check_stocking_basis(payload, report)
    check_stocking_scaler(keys, report)

    bad_lengths: list[tuple[str, int | None]] = []
    bad_values: list[str] = []
    for curve_id, curve in curves.items():
        chosen = curve.get("chosen") if isinstance(curve, dict) else None
        if not isinstance(chosen, list) or len(chosen) != EXPECTED_CURVE_POINTS:
            bad_lengths.append(
                (str(curve_id), len(chosen) if isinstance(chosen, list) else None)
            )
            continue
        if any(finite_number(value) is None for value in chosen):
            bad_values.append(str(curve_id))

    report.add(
        "payload.curve_length",
        not bad_lengths,
        (
            f"all {len(curves):,} curves have {EXPECTED_CURVE_POINTS} points"
            if not bad_lengths
            else f"{len(bad_lengths)} curves do not have {EXPECTED_CURVE_POINTS} points: "
            + format_number_list(
                [f"{curve_id} (n={length})" for curve_id, length in bad_lengths]
            )
        ),
    )
    report.add(
        "payload.curve_finite",
        not bad_values,
        (
            f"all {len(curves):,} chosen curves are finite"
            if not bad_values
            else f"{len(bad_values)} chosen curves contain non-finite values: "
            + format_number_list(bad_values)
        ),
    )

    source_stats: dict[str, dict[str, float | int]] = {}
    for record in keys:
        raw_label = record.get("source_label")
        label = raw_label if isinstance(raw_label, str) and raw_label else "<missing>"
        stats = source_stats.setdefault(label, {"keys": 0, "area": 0.0})
        stats["keys"] = int(stats["keys"]) + 1
        area = finite_number(record.get("area_ha"))
        if area is not None:
            stats["area"] = float(stats["area"]) + area

    allowed_area = sum(
        float(stats["area"])
        for label, stats in source_stats.items()
        if label in ALLOWED_SOURCES
    )
    non_rysc = sorted(
        (label, stats)
        for label, stats in source_stats.items()
        if label not in ALLOWED_SOURCES
    )
    non_rysc_area = sum(float(stats["area"]) for _, stats in non_rysc)
    area_denominator = total_area if total_area else 0.0
    allowed_share = (
        100.0 * allowed_area / area_denominator if area_denominator else 0.0
    )
    non_rysc_share = (
        100.0 * non_rysc_area / area_denominator if area_denominator else 0.0
    )
    source_ok = not non_rysc and abs(allowed_share - 100.0) < 1e-9

    if source_ok:
        source_detail = (
            f"{allowed_share:.4f}% of {total_area:,.1f} ha is RYSC+sigmoid "
            f"({', '.join(ALLOWED_SOURCES)}); no donor, new-fit, or proxy source"
        )
    else:
        detail_lines = [
            f"RYSC+sigmoid area share is {allowed_share:.4f}%, expected 100.0000%.",
            (
                f"Non-RYSC sources: {len(non_rysc)} labels / "
                f"{non_rysc_area:,.1f} ha ({non_rysc_share:.4f}%):"
            ),
        ]
        detail_lines.extend(
            format_source_area(label, stats, area_denominator)
            for label, stats in non_rysc
        )
        source_detail = "\n".join(detail_lines)

    report.add("payload.source_share", source_ok, source_detail)

    curve_cmai: list[float] = []
    forbidden_cmai: list[tuple[str, float]] = []
    missing_cmai: list[str] = []
    for curve_id, curve in curves.items():
        cmai = finite_number(curve.get("cmai_age")) if isinstance(curve, dict) else None
        if cmai is None:
            missing_cmai.append(str(curve_id))
            continue
        curve_cmai.append(cmai)
        if cmai in FORBIDDEN_CMAI_AGES:
            forbidden_cmai.append((str(curve_id), cmai))

    cmai_ok = not forbidden_cmai and not missing_cmai
    if cmai_ok:
        cmai_detail = (
            f"no curve has CMAI age 2, 20, or 24 "
            f"({len(curve_cmai):,} curves checked)"
        )
    else:
        pieces = []
        if forbidden_cmai:
            pieces.append(
                f"{len(forbidden_cmai)} curves have forbidden CMAI age: "
                + format_number_list(
                    [f"{curve_id} (CMAI {age:g})" for curve_id, age in forbidden_cmai]
                )
            )
        if missing_cmai:
            pieces.append(
                f"{len(missing_cmai)} curves have no finite cmai_age: "
                + format_number_list(missing_cmai)
            )
        cmai_detail = "\n".join(pieces)
    report.add("payload.cmai_hard", cmai_ok, cmai_detail)

    if curve_cmai:
        bins = Counter()
        for value in curve_cmai:
            for label, upper_bound in CMAI_BIN_UPPER_BOUNDS:
                if value < upper_bound:
                    bins[label] += 1
                    break
            else:
                bins["201+"] += 1
        distribution = ", ".join(
            f"{label}={bins[label]}" for label in CMAI_BIN_LABELS
        )
        report.note(
            f"CMAI age distribution: min={min(curve_cmai):g}, "
            f"max={max(curve_cmai):g}, n={len(curve_cmai):,}; {distribution}"
        )
    else:
        report.note("CMAI age distribution: no finite curve CMAI ages")


def human_inspection_defects(text: str) -> tuple[list[str], str | None]:
    """Return the defect list from the required human-inspection section."""

    heading = HUMAN_INSPECTION_HEADING.search(text)
    if heading is None:
        return [], "missing required '## Human inspection' section"

    remainder = text[heading.end() :]
    next_heading = NEXT_SECTION_HEADING.search(remainder)
    section = remainder[: next_heading.start()] if next_heading else remainder
    defects: list[str] = []
    for line in section.splitlines():
        match = MARKDOWN_LIST_ITEM.match(line)
        if match is None:
            continue
        item = match.group(1).strip()
        normalized = re.sub(r"[*_`~]", "", item).strip().rstrip(".").lower()
        if not normalized:
            continue
        if normalized in NON_DEFECT_VALUES or normalized.startswith("none"):
            continue
        if normalized.startswith("no defect"):
            continue
        defects.append(item)

    if not defects:
        return [], (
            "'## Human inspection' exists but has no non-empty defect list "
            "(use at least one Markdown list item)"
        )
    return defects, None


def check_panels(directory: Path, report: Report) -> None:
    """Require the generated panels and a human inspection defect list."""

    print("\n== PANELS ==")
    for filename in REQUIRED_PANEL_FILES:
        path = directory / filename
        exists = path.is_file()
        size = path.stat().st_size if exists else 0
        report.add(
            f"panels.file.{filename}",
            exists and size > 0,
            (
                f"{path} ({size:,} bytes)"
                if exists and size > 0
                else f"{path} (missing or empty)"
            ),
        )

    panels_md = directory / "PANELS.md"
    if not panels_md.is_file():
        report.add(
            "panels.human_inspection",
            False,
            f"{panels_md} is missing, so the manual inspection note cannot be read",
        )
        return

    text = panels_md.read_text(encoding="utf-8")
    is_current = PANELS_CURRENT_MARKER in text
    report.add(
        "panels.current_layer",
        is_current,
        (
            f"{panels_md}: current RYSC panel document"
            if is_current
            else f"{panels_md}: missing current-layer marker "
            f"{PANELS_CURRENT_MARKER!r}; this is not the current RYSC human inspection"
        ),
    )

    defects, reason = human_inspection_defects(text)
    if reason is not None:
        report.add("panels.human_inspection", False, f"{panels_md}: {reason}")
        return
    report.add(
        "panels.human_inspection",
        True,
        f"{panels_md}: {len(defects)} human inspection defect item(s); "
        + format_number_list(defects, limit=3),
    )


def run_dashboard(enabled: bool, report: Report) -> None:
    """Print, and optionally run, the dashboard workflow gate."""

    print("\n== WORKFLOW GATE ==")
    command = "python scripts/dashboard.py"
    report.note(f"workflow gate command: {command} (cwd {REPO_ROOT})")
    if not enabled:
        report.note("workflow gate: skipped; rerun with --dashboard to execute it")
        return

    script = REPO_ROOT / "scripts/dashboard.py"
    if not script.is_file():
        report.add(
            "workflow.dashboard",
            False,
            f"{command} cannot run: missing {script}",
        )
        return
    try:
        completed = subprocess.run(
            [sys.executable, "scripts/dashboard.py"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=3600,
            check=False,
        )
    except subprocess.TimeoutExpired:
        report.add(
            "workflow.dashboard",
            False,
            f"{command} timed out after 3600 seconds",
        )
        return

    output = ((completed.stdout or "") + (completed.stderr or "")).strip()
    tail = "\n".join(output.splitlines()[-10:])
    detail = f"{command} exit status {completed.returncode}"
    if tail:
        detail += "\n" + tail
    report.add("workflow.dashboard", completed.returncode == 0, detail)


def build_parser() -> argparse.ArgumentParser:
    """Build the command-line surface and its documented examples."""

    parser = argparse.ArgumentParser(
        description=(
            "Pre-delivery validator for the final BC yield-curve layer. "
            "Exit 0 only when every page, payload, and panel check passes."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""\
Exit status:
  0  every check passes
  1  one or more checks fail; the exact failure list is printed at the end

Commands:
  python scripts/check_bc_delivery.py
  python scripts/check_bc_delivery.py --url http://127.0.0.1:8131/bc-v310-review.html
  python scripts/check_bc_delivery.py --self-test
  python scripts/check_bc_delivery.py --dashboard
  .venv/bin/python scripts/check_bc_delivery.py

The page gate needs Playwright in the active interpreter.  In this repository
the checked-in .venv provides it; the system interpreter does not.  The
screenshot is written to
tmp/bc_all/vri_full_join/final/panels_rysc/validator_chart.png.
""",
    )
    parser.add_argument(
        "--url",
        default=DEFAULT_URL,
        help=f"review page URL (default: {DEFAULT_URL})",
    )
    parser.add_argument(
        "--json",
        dest="json_path",
        type=Path,
        default=DEFAULT_JSON,
        help=f"final BC layer payload (default: {DEFAULT_JSON})",
    )
    parser.add_argument(
        "--panels",
        type=Path,
        default=DEFAULT_PANELS,
        help=f"panel directory (default: {DEFAULT_PANELS})",
    )
    parser.add_argument(
        "--dashboard",
        action="store_true",
        help="run `python scripts/dashboard.py` as the optional workflow gate",
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help=(
            "run the checks against current artifacts and print the expected "
            "current-state failures without modifying page or data"
        ),
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    json_path = resolve_cli_path(args.json_path)
    panels_dir = resolve_cli_path(args.panels)
    screenshot = panels_dir / SCREENSHOT_FILENAME

    print("BC delivery validator")
    print(f"  repo:       {REPO_ROOT}")
    print(f"  page:       {args.url}")
    print(f"  payload:    {json_path}")
    print(f"  panels:     {panels_dir}")
    print(f"  screenshot: {screenshot}")
    if args.self_test:
        print(
            "SELF-TEST: running the same hard checks against the current "
            "artifacts; page and data files are not modified."
        )

    report = Report()
    check_page(args.url, screenshot, report)
    check_payload(json_path, report)
    check_panels(panels_dir, report)
    run_dashboard(args.dashboard, report)

    failures = report.failures
    print("\n== RESULT ==")
    if failures:
        heading = "EXPECTED CURRENT-SET FAILURES" if args.self_test else "FAILURES"
        print(f"{heading} ({len(failures)}):")
        for failure in failures:
            lines = failure.detail.splitlines() or [""]
            print(f"- {failure.check_id}: {lines[0]}")
            for line in lines[1:]:
                print(f"    {line}")
        print("RESULT: FAIL")
        if args.self_test:
            print(
                f"SELF-TEST: validator detected {len(failures)} expected "
                "failure(s) in the current artifacts."
            )
        return 1

    print("RESULT: PASS")
    if args.self_test:
        print("SELF-TEST: no failures detected; current artifacts satisfy the gate.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
