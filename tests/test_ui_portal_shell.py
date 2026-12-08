"""Contract tests for the primary tab bar, More menu, and compact header."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INDEX_HTML = ROOT / "ui/index.html"
APP_JS = ROOT / "ui/app.js"
PORTAL_CSS = ROOT / "ui/portal-shell.css"


def test_primary_tabs_and_more_menu_structure() -> None:
    html = INDEX_HTML.read_text(encoding="utf-8")
    assert 'href="portal-shell.css"' in html
    tabbar_start = html.index('<div class="tabbar" role="tablist"')
    menu_start = html.index('<div class="tab-more-menu"', tabbar_start)
    tabbar = html[tabbar_start:menu_start]
    menu = html[menu_start : html.index('<div class="tab-meta"', menu_start)]

    primary = re.findall(
        r'<button class="tab[^"]*"[^>]*\bdata-tab="([^"]+)"', tabbar
    )
    assert primary == [
        "overview",
        "dispatch",
        "yield-curves",
        "map",
        "economics",
        "inputs",
    ]
    assert primary.count("tradeoff") == 0
    assert primary.count("explore") == 0
    assert primary.count("facilities") == 0
    assert primary.count("zones") == 0
    assert primary.count("osecan") == 0
    assert primary.count("run") == 0

    more = re.search(r'<button[^>]*id="tab-more"[^>]*>', html)
    assert more is not None
    more_tag = more.group(0)
    assert 'class="tab-more"' in more_tag
    assert 'aria-haspopup="menu"' in more_tag
    assert 'aria-expanded="false"' in more_tag
    assert 'aria-controls="tab-more-menu"' in more_tag
    assert 'role="tab"' not in more_tag
    assert 'aria-selected' not in more_tag

    assert 'id="tab-more-menu"' in menu
    assert 'role="menu"' in menu
    assert "hidden" in menu
    secondary = re.findall(r'class="tab-more-item"[^>]*\bdata-tab="([^"]+)"', menu)
    assert secondary == [
        "tradeoff",
        "explore",
        "facilities",
        "zones",
        "osecan",
        "run",
    ]
    for tab in secondary:
        assert f'id="tab-{tab}"' in menu
        assert f'aria-controls="panel-{tab}"' in menu
        assert 'role="menuitem"' in menu
    assert 'class="tab" id="tab-tradeoff"' not in html
    assert 'class="tab" id="tab-facilities"' not in html
    assert 'class="tab" id="tab-zones"' not in html

    for tab in ("tradeoff", "explore", "facilities", "zones", "osecan", "run"):
        assert f'id="panel-{tab}"' in html


def test_more_menu_behavior_is_wired() -> None:
    app = APP_JS.read_text(encoding="utf-8")
    for needle in (
        "var MORE_TAB_LABELS",
        "var SECONDARY_TABS",
        "function bindMoreMenu()",
        "function openMoreMenu(",
        "function closeMoreMenu(",
        "function toggleMoreMenu()",
        "bindMoreMenu();",
        "SECONDARY_TABS.indexOf(state.tab) !== -1",
        "moreTab.textContent = moreActive ? 'More · ' + MORE_TAB_LABELS[state.tab] : 'More'",
        "moreTab.setAttribute('aria-current', 'page')",
        "button.setAttribute('aria-expanded', 'true')",
        "button.setAttribute('aria-expanded', 'false')",
        "qsa('.tab[data-tab]').forEach(function (button) {",
        "qsa('.tab').filter(function (item) { return item.offsetParent !== null; })",
        "document.addEventListener('click', function (event) {",
        "document.addEventListener('focusin', function (event) {",
        "closeMoreMenu({ returnFocus: true })",
    ):
        assert needle in app
    assert "activateTab(item.getAttribute('data-tab'))" in app
    assert "closeMoreMenu();" in app[
        app.index("function activateTab(") : app.index("function bindRailToggle(")
    ]


def test_header_keeps_dynamic_status_ids_in_one_compact_line() -> None:
    html = INDEX_HTML.read_text(encoding="utf-8")
    header = html[html.index('<header class="site-header">') : html.index("</header>")]

    assert 'id="header-release"' in header
    assert 'class="release-chip"' in header
    assert "FRESH-side provisional — not C2070 official" in header
    assert 'class="header-status-line"' in header
    status_line = header[
        header.index('<div class="header-status-line"') :
        header.index("</div>", header.index('<div class="header-status-line"'))
    ]
    assert 'id="mode-badge"' in status_line
    assert 'id="mode-badge-text"' in status_line
    assert 'id="role-badge"' in status_line
    assert 'id="role-badge-text"' in status_line
    assert 'id="header-scenario-count"' in header
    assert 'id="header-eligible-count"' in header
    assert "Fleet run" in header
    assert "Horizon" in header
    assert 'id="header-generated"' in header

    css = PORTAL_CSS.read_text(encoding="utf-8")
    assert ".header-status-line" in css
    assert ".header-status-line .mode-badge" in css
    assert ".header-status-line .role-badge" in css
    assert ".header-status-line > * + *::before" in css
    assert ".tab-more-menu" in css
    assert ".tab-more-item.is-active" in css
    assert "@media (max-width: 720px)" in css
