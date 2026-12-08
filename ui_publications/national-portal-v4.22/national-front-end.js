(function () {
  'use strict';

  var DATA_ROOT = 'public/data/yield_curves/national_front_end';
  var INDEX_URL = DATA_ROOT + '/index.json';
  var PROVINCE_ROOT = DATA_ROOT + '/province/';
  var SCHEMA_VERSION = 'national-front-end/1';
  var ARTIFACT = 'ui_national_front_end_v1';
  var EXPECTED_CURVES = 3948;
  var EXPECTED_AGES = 200;
  var EXPECTED_PROVINCES = 13;

  var COLORS = {
    ink: '#17251d',
    inkSoft: '#435347',
    muted: '#6c786c',
    line: '#d6c6a5',
    grid: 'rgba(184, 165, 126, 0.24)',
    paper: '#f3ead7',
    white: '#fffdf7',
    pine: '#1b4033',
    pineLight: '#4f7d80',
    raw: '#a94f31',
    chosen: '#1f5c4a',
    amber: '#d98a2b',
    amberBright: '#f2b45c'
  };

  var STATUS_LABELS = {
    built: 'Built · national prior',
    reused_bc: 'Reused BC front end',
    reused_qc: 'Reused QC front end'
  };

  var SOURCE_LABELS = {
    national_natural_transform_prior: 'National transform prior',
    accepted_bc_front_end: 'Accepted BC front end',
    accepted_qc_front_end: 'Accepted QC front end'
  };

  var state = {
    index: null,
    curves: [],
    byKey: Object.create(null),
    haystack: Object.create(null),
    provinceLabels: Object.create(null),
    speciesGroups: Object.create(null),
    filtered: [],
    visibleKeys: [],
    selectedKey: null,
    selectedElement: null,
    chart: null,
    provinceCache: Object.create(null),
    provincePending: Object.create(null)
  };

  var els = {};
  var listSearchTimer = null;
  var freeTextTimer = null;
  var resizeTimer = null;

  function $(id) {
    return document.getElementById(id);
  }

  function requireTrue(condition, message) {
    if (!condition) throw new Error(message);
  }

  function cacheElements() {
    els.main = $('nf-main');
    els.fatal = $('nf-fatal');
    els.caveat = $('nf-caveat');
    els.count = $('nf-count');
    els.province = $('nf-province');
    els.tile = $('nf-tile');
    els.ecozone = $('nf-ecozone');
    els.ecoprovince = $('nf-ecoprovince');
    els.species = $('nf-species');
    els.speciesGroup = $('nf-species-group');
    els.targetSource = $('nf-target-source');
    els.status = $('nf-status');
    els.search = $('nf-search');
    els.curveSearch = $('nf-curve-search');
    els.list = $('nf-curve-list');
    els.listNote = $('nf-list-note');
    els.listEmpty = $('nf-list-empty');
    els.listBadge = $('nf-list-badge');
    els.chart = $('nf-chart');
    els.chartTitle = $('nf-chart-title');
    els.chartCaption = $('nf-chart-caption');
    els.chartMessage = $('nf-chart-message');
    els.metaTitle = $('nf-meta-title');
    els.metaBadges = $('nf-meta-badges');
    els.metaGrid = $('nf-meta-grid');
    els.statCurves = $('nf-stat-curves');
    els.statProvinces = $('nf-stat-provinces');
    els.statTiles = $('nf-stat-tiles');
    els.statSpecies = $('nf-stat-species');
    els.sourceCommit = $('nf-source-commit');
    els.announce = $('nf-announce');
  }

  function fmtNumber(value, digits) {
    var number = Number(value);
    if (!Number.isFinite(number)) return '—';
    return number.toLocaleString('en-CA', {
      minimumFractionDigits: digits,
      maximumFractionDigits: digits
    });
  }

  function fmtInt(value) {
    var number = Number(value);
    return Number.isFinite(number) ? Math.round(number).toLocaleString('en-CA') : '—';
  }

  function fmtAge(value) {
    var number = Number(value);
    if (!Number.isFinite(number)) return '—';
    return (Number.isInteger(number) ? String(number) : fmtNumber(number, 1)) + ' y';
  }

  function fmtVolume(value) {
    return fmtNumber(value, 1) + ' m³/ha';
  }

  function humanize(value) {
    var text = String(value === null || value === undefined ? '' : value).replace(/_/g, ' ');
    return text ? text.charAt(0).toUpperCase() + text.slice(1) : '';
  }

  function statusLabel(value) {
    return STATUS_LABELS[value] || humanize(value);
  }

  function sourceLabel(value) {
    return SOURCE_LABELS[value] || humanize(value);
  }

  function normalizeQuery(value) {
    return String(value || '').toLowerCase().replace(/\s+/g, ' ').trim();
  }

  function validateIndex(payload) {
    requireTrue(payload && typeof payload === 'object', 'National front-end index is not an object.');
    requireTrue(
      payload.schema_version === SCHEMA_VERSION,
      'National front-end index schema changed: ' + payload.schema_version
    );
    requireTrue(
      payload.artifact === ARTIFACT,
      'National front-end index artifact changed: ' + payload.artifact
    );
    requireTrue(
      payload.count === EXPECTED_CURVES,
      'National front-end index count is not ' + EXPECTED_CURVES + '.'
    );
    requireTrue(
      Array.isArray(payload.curves) && payload.curves.length === EXPECTED_CURVES,
      'National front-end index curve list does not carry ' + EXPECTED_CURVES + ' curves.'
    );
    requireTrue(
      payload.ages && payload.ages[0] === 1 && payload.ages[1] === EXPECTED_AGES,
      'National front-end index age span changed.'
    );
    requireTrue(
      payload.filter_domains && Array.isArray(payload.filter_domains.provinces),
      'National front-end filter domains are missing.'
    );

    var seen = Object.create(null);
    payload.curves.forEach(function (curve, index) {
      requireTrue(curve && typeof curve === 'object', 'Curve record ' + index + ' is invalid.');
      requireTrue(typeof curve.cell_key === 'string' && curve.cell_key, 'Curve record ' + index + ' has no cell_key.');
      requireTrue(!seen[curve.cell_key], 'Duplicate cell_key in index: ' + curve.cell_key);
      seen[curve.cell_key] = true;
      requireTrue(curve.uid === index + 1, 'Curve UID is not the 1-based index for ' + curve.cell_key + '.');
      requireTrue(typeof curve.province === 'string' && curve.province, 'Curve ' + curve.cell_key + ' has no province.');
      requireTrue(typeof curve.species === 'string' && curve.species, 'Curve ' + curve.cell_key + ' has no species.');
      requireTrue(typeof curve.tile_id === 'string' && curve.tile_id, 'Curve ' + curve.cell_key + ' has no tile.');
    });
    requireTrue(
      payload.filter_domains.provinces.length === EXPECTED_PROVINCES,
      'National front-end province domain is not 13 jurisdictions.'
    );
  }

  function validateProvincePayload(payload, code) {
    requireTrue(payload && typeof payload === 'object', 'Province payload ' + code + ' is not an object.');
    requireTrue(payload.schema_version === SCHEMA_VERSION, 'Province payload ' + code + ' schema changed.');
    requireTrue(payload.artifact === ARTIFACT, 'Province payload ' + code + ' artifact changed.');
    requireTrue(payload.province === code, 'Province payload ' + code + ' carries the wrong province.');
    requireTrue(
      payload.ages && payload.ages[0] === 1 && payload.ages[1] === EXPECTED_AGES,
      'Province payload ' + code + ' age span changed.'
    );
    requireTrue(payload.curves && typeof payload.curves === 'object', 'Province payload ' + code + ' has no curves.');
    var keys = Object.keys(payload.curves);
    requireTrue(payload.count === keys.length, 'Province payload ' + code + ' count does not conserve.');
    keys.forEach(function (key) {
      var record = payload.curves[key];
      requireTrue(record && Array.isArray(record.raw), 'Curve ' + key + ' has no raw array.');
      requireTrue(Array.isArray(record.chosen), 'Curve ' + key + ' has no chosen array.');
      requireTrue(record.raw.length === EXPECTED_AGES, 'Curve ' + key + ' raw array is not 200 points.');
      requireTrue(record.chosen.length === EXPECTED_AGES, 'Curve ' + key + ' chosen array is not 200 points.');
      var i;
      for (i = 0; i < EXPECTED_AGES; i += 1) {
        requireTrue(
          Number.isFinite(record.raw[i]) && record.raw[i] >= 0,
          'Curve ' + key + ' raw volume is invalid.'
        );
        requireTrue(
          Number.isFinite(record.chosen[i]) && record.chosen[i] >= 0,
          'Curve ' + key + ' chosen volume is invalid.'
        );
      }
    });
  }

  function buildLookups() {
    var index = state.index;
    state.curves = index.curves.slice();
    state.byKey = Object.create(null);
    state.haystack = Object.create(null);
    state.provinceLabels = Object.create(null);
    state.speciesGroups = Object.create(null);

    index.curves.forEach(function (curve) {
      state.byKey[curve.cell_key] = curve;
      state.speciesGroups[curve.species] = curve.species_group;
      state.haystack[curve.cell_key] = [
        curve.cell_key,
        curve.model_id,
        curve.uid,
        curve.province,
        curve.tile_id,
        curve.species,
        curve.species_group,
        curve.ecozone,
        curve.ecoprovince,
        curve.target_source,
        curve.status,
        curve.accepted_uid === null ? '' : curve.accepted_uid,
        curve.accepted_status === null ? '' : curve.accepted_status
      ]
        .join(' ')
        .toLowerCase();
    });

    index.filter_domains.provinces.forEach(function (province) {
      state.provinceLabels[province.code] = province.label;
    });
  }

  function updateHeaderStats() {
    var counts = state.index.counts || {};
    els.statCurves.textContent = fmtInt(state.index.count);
    els.statProvinces.textContent = fmtInt(state.index.filter_domains.provinces.length);
    els.statTiles.textContent = fmtInt(Object.keys(counts.tiles || {}).length);
    els.statSpecies.textContent = fmtInt(Object.keys(counts.species || {}).length);
    els.sourceCommit.textContent =
      state.index.source_commit_short || String(state.index.source_commit || '').slice(0, 7);
    if (state.index.caveat) {
      els.caveat.textContent = '';
      var strong = document.createElement('strong');
      strong.textContent = 'Prior caveat.';
      els.caveat.appendChild(strong);
      els.caveat.appendChild(document.createTextNode(' ' + state.index.caveat));
    }
  }

  function populateSelect(select, allLabel, items, valueOf, labelOf) {
    var previous = select.value;
    var fragment = document.createDocumentFragment();
    var allOption = document.createElement('option');
    allOption.value = '';
    allOption.textContent = allLabel;
    fragment.appendChild(allOption);

    items.forEach(function (item) {
      var option = document.createElement('option');
      option.value = String(valueOf(item));
      option.textContent = labelOf(item);
      fragment.appendChild(option);
    });

    select.textContent = '';
    select.appendChild(fragment);
    var previousStillExists = items.some(function (item) {
      return String(valueOf(item)) === previous;
    });
    select.value = previousStillExists ? previous : '';
  }

  function countBy(curves, field) {
    var counts = Object.create(null);
    curves.forEach(function (curve) {
      counts[curve[field]] = (counts[curve[field]] || 0) + 1;
    });
    return Object.keys(counts)
      .sort()
      .map(function (key) {
        return { id: key, count: counts[key] };
      });
  }

  function aggregateTiles(curves) {
    var tiles = Object.create(null);
    curves.forEach(function (curve) {
      var tile = tiles[curve.tile_id];
      if (!tile) {
        tile = { id: curve.tile_id, provinces: [], count: 0 };
        tiles[curve.tile_id] = tile;
      }
      if (tile.provinces.indexOf(curve.province) < 0) tile.provinces.push(curve.province);
      tile.count += 1;
    });
    var items = Object.keys(tiles).map(function (key) {
      return tiles[key];
    });
    items.forEach(function (tile) {
      tile.provinces.sort();
    });
    items.sort(function (left, right) {
      return left.id.localeCompare(right.id, 'en', { numeric: true });
    });
    return items;
  }

  function rebuildDependentDomains() {
    var province = els.province.value;
    var subset = province
      ? state.curves.filter(function (curve) {
          return curve.province === province;
        })
      : state.curves;

    var tiles = aggregateTiles(subset);
    var ecozones = countBy(subset, 'ecozone');
    var ecoprovinces = countBy(subset, 'ecoprovince');
    var species = countBy(subset, 'species').map(function (item) {
      return {
        id: item.id,
        group: state.speciesGroups[item.id] || '',
        count: item.count
      };
    });
    var groups = countBy(subset, 'species_group');

    populateSelect(
      els.tile,
      'All tiles (' + fmtInt(tiles.length) + ')',
      tiles,
      function (tile) {
        return tile.id;
      },
      function (tile) {
        return tile.id + ' · ' + tile.provinces.join('/') + ' — ' + fmtInt(tile.count);
      }
    );
    populateSelect(
      els.ecozone,
      'All ecozones (' + fmtInt(ecozones.length) + ')',
      ecozones,
      function (item) {
        return item.id;
      },
      function (item) {
        return item.id + ' — ' + fmtInt(item.count);
      }
    );
    populateSelect(
      els.ecoprovince,
      'All ecoprovinces (' + fmtInt(ecoprovinces.length) + ')',
      ecoprovinces,
      function (item) {
        return item.id;
      },
      function (item) {
        return item.id + ' — ' + fmtInt(item.count);
      }
    );
    populateSelect(
      els.species,
      'All species (' + fmtInt(species.length) + ')',
      species,
      function (item) {
        return item.id;
      },
      function (item) {
        return item.id + ' · ' + humanize(item.group) + ' — ' + fmtInt(item.count);
      }
    );
    populateSelect(
      els.speciesGroup,
      'All species groups (' + fmtInt(groups.length) + ')',
      groups,
      function (item) {
        return item.id;
      },
      function (item) {
        return humanize(item.id) + ' — ' + fmtInt(item.count);
      }
    );
  }

  function populateStaticDomains() {
    var domains = state.index.filter_domains;
    populateSelect(
      els.province,
      'All provinces — ' + fmtInt(state.index.count),
      domains.provinces,
      function (province) {
        return province.code;
      },
      function (province) {
        return province.label + ' — ' + fmtInt(province.count);
      }
    );
    populateSelect(
      els.targetSource,
      'All target sources (' + fmtInt(domains.target_sources.length) + ')',
      domains.target_sources,
      function (item) {
        return item.id;
      },
      function (item) {
        return sourceLabel(item.id) + ' — ' + fmtInt(item.count);
      }
    );
    populateSelect(
      els.status,
      'All statuses (' + fmtInt(domains.statuses.length) + ')',
      domains.statuses,
      function (item) {
        return item.id;
      },
      function (item) {
        return statusLabel(item.id) + ' — ' + fmtInt(item.count);
      }
    );
  }

  function readFilters() {
    return {
      province: els.province.value,
      tile: els.tile.value,
      ecozone: els.ecozone.value,
      ecoprovince: els.ecoprovince.value,
      species: els.species.value,
      speciesGroup: els.speciesGroup.value,
      targetSource: els.targetSource.value,
      status: els.status.value,
      query: normalizeQuery(els.search.value)
    };
  }

  function matchesFilters(curve, filters) {
    if (filters.province && curve.province !== filters.province) return false;
    if (filters.tile && curve.tile_id !== filters.tile) return false;
    if (filters.ecozone && curve.ecozone !== filters.ecozone) return false;
    if (filters.ecoprovince && curve.ecoprovince !== filters.ecoprovince) return false;
    if (filters.species && curve.species !== filters.species) return false;
    if (filters.speciesGroup && curve.species_group !== filters.speciesGroup) return false;
    if (filters.targetSource && curve.target_source !== filters.targetSource) return false;
    if (filters.status && curve.status !== filters.status) return false;
    if (filters.query) {
      var haystack = state.haystack[curve.cell_key] || '';
      var tokens = filters.query.split(' ');
      for (var i = 0; i < tokens.length; i += 1) {
        if (haystack.indexOf(tokens[i]) < 0) return false;
      }
    }
    return true;
  }

  function applyFilters() {
    rebuildDependentDomains();
    var filters = readFilters();
    state.filtered = state.curves.filter(function (curve) {
      return matchesFilters(curve, filters);
    });

    els.count.textContent =
      'Showing ' + fmtInt(state.filtered.length) + ' of ' + fmtInt(EXPECTED_CURVES) + ' curves';
    renderCurveList();

    if (!state.filtered.length) {
      clearSelection('No curve matches the active filters.');
      return;
    }
    if (!state.selectedKey || !state.byKey[state.selectedKey] || state.filtered.indexOf(state.byKey[state.selectedKey]) < 0) {
      selectCurve(state.filtered[0].cell_key);
      return;
    }
    syncSelectedOption();
  }

  function renderCurveList() {
    var query = normalizeQuery(els.curveSearch.value);
    var visible = state.filtered.filter(function (curve) {
      return !query || (state.haystack[curve.cell_key] || '').indexOf(query) >= 0;
    });
    state.visibleKeys = visible.map(function (curve) {
      return curve.cell_key;
    });
    state.selectedElement = null;

    var fragment = document.createDocumentFragment();
    visible.forEach(function (curve) {
      var option = document.createElement('li');
      option.className = 'nf-curve-option';
      option.id = 'nf-option-' + curve.uid;
      option.setAttribute('role', 'option');
      option.setAttribute('aria-selected', curve.cell_key === state.selectedKey ? 'true' : 'false');
      option.dataset.key = curve.cell_key;

      var title = document.createElement('span');
      title.className = 'nf-option-title';
      var strong = document.createElement('strong');
      strong.textContent = curve.species;
      title.appendChild(strong);
      title.appendChild(document.createTextNode(' · ' + curve.tile_id + ' · ' + curve.province));

      var meta = document.createElement('span');
      meta.className = 'nf-option-meta';
      meta.textContent =
        curve.ecozone + ' · ' + humanize(curve.species_group) + ' · ' + statusLabel(curve.status);

      var cmai = document.createElement('span');
      cmai.className = 'nf-option-cmai';
      cmai.textContent = 'CMAI ' + fmtInt(curve.cmai_age_chosen) + ' y';

      option.appendChild(title);
      option.appendChild(meta);
      option.appendChild(cmai);
      fragment.appendChild(option);
    });

    els.list.textContent = '';
    els.list.appendChild(fragment);
    els.listEmpty.hidden = visible.length > 0;
    els.listBadge.textContent = fmtInt(visible.length) + ' / ' + fmtInt(state.filtered.length);
    els.listNote.textContent =
      'Showing ' +
      fmtInt(visible.length) +
      ' of ' +
      fmtInt(state.filtered.length) +
      ' filtered curves · ↑/↓ move · Home/End jump · Enter loads the active curve.';
    syncSelectedOption();
  }

  function syncSelectedOption() {
    if (state.selectedElement && state.selectedElement.isConnected) {
      state.selectedElement.setAttribute('aria-selected', 'false');
      state.selectedElement.classList.remove('is-selected');
    }
    state.selectedElement = null;
    if (!state.selectedKey) {
      els.list.removeAttribute('aria-activedescendant');
      return;
    }
    var curve = state.byKey[state.selectedKey];
    if (!curve) {
      els.list.removeAttribute('aria-activedescendant');
      return;
    }
    var option = $('nf-option-' + curve.uid);
    if (!option) {
      els.list.removeAttribute('aria-activedescendant');
      return;
    }
    option.setAttribute('aria-selected', 'true');
    option.classList.add('is-selected');
    state.selectedElement = option;
    els.list.setAttribute('aria-activedescendant', option.id);
  }

  function scrollSelectedOption() {
    if (!state.selectedElement) return;
    state.selectedElement.scrollIntoView({ block: 'nearest' });
  }

  function focusCurveList() {
    if (document.activeElement !== els.list) els.list.focus();
  }

  function isTypingTarget(target) {
    if (!target) return false;
    var tag = String(target.tagName || '').toUpperCase();
    if (tag === 'INPUT' || tag === 'SELECT' || tag === 'TEXTAREA') return true;
    return target.isContentEditable === true;
  }

  function isInteractiveTarget(target) {
    if (!target || !target.closest) return false;
    return !!target.closest('a, button, summary, [role="button"], [role="tab"]');
  }

  function selectVisibleIndex(index) {
    var key = state.visibleKeys[index];
    if (!key) {
      scrollSelectedOption();
      return Promise.resolve();
    }
    if (key === state.selectedKey) {
      scrollSelectedOption();
      return Promise.resolve();
    }
    return selectCurve(key).then(function () {
      scrollSelectedOption();
    });
  }

  function moveVisibleSelection(delta) {
    var keys = state.visibleKeys;
    if (!keys.length) return;
    var current = keys.indexOf(state.selectedKey);
    var next = current < 0 ? 0 : current + delta;
    next = Math.max(0, Math.min(keys.length - 1, next));
    selectVisibleIndex(next);
  }

  function announceLoadedCurve(curve) {
    if (!els.announce) return;
    els.announce.textContent =
      'Loaded ' +
      curve.province +
      ' ' +
      curve.tile_id +
      ' ' +
      curve.species +
      ', CMAI ' +
      fmtInt(curve.cmai_age_chosen) +
      ' years.';
  }

  function leaveCurveList() {
    if (document.activeElement && document.activeElement.blur) {
      document.activeElement.blur();
    }
  }

  function handlePageKeydown(event) {
    if (event.defaultPrevented || event.isComposing) return;
    if (event.altKey || event.ctrlKey || event.metaKey) return;
    var target = event.target;
    var listFocused = target === els.list || els.list.contains(target);
    var searchFocused = target === els.curveSearch;

    if (event.key === 'Escape') {
      if (!listFocused && !searchFocused) return;
      event.preventDefault();
      leaveCurveList();
      return;
    }

    if (isTypingTarget(target)) return;

    if (event.key === '/') {
      event.preventDefault();
      els.curveSearch.focus();
      els.curveSearch.select();
      return;
    }

    if (listFocused) return;
    if (event.shiftKey) return;

    if (event.key === 'Enter') {
      if (isInteractiveTarget(target)) return;
      if (
        !state.selectedKey ||
        state.visibleKeys.indexOf(state.selectedKey) < 0
      ) {
        return;
      }
      event.preventDefault();
      focusCurveList();
      selectCurve(state.selectedKey).then(function () {
        scrollSelectedOption();
      });
      return;
    }

    if (!state.visibleKeys.length) return;

    if (event.key === 'ArrowDown') {
      event.preventDefault();
      focusCurveList();
      moveVisibleSelection(1);
      return;
    }
    if (event.key === 'ArrowUp') {
      event.preventDefault();
      focusCurveList();
      moveVisibleSelection(-1);
      return;
    }
    if (event.key === 'Home') {
      event.preventDefault();
      focusCurveList();
      selectVisibleIndex(0);
      return;
    }
    if (event.key === 'End') {
      event.preventDefault();
      focusCurveList();
      selectVisibleIndex(state.visibleKeys.length - 1);
    }
  }

  function setChartMessage(message, kind) {
    if (!message) {
      els.chartMessage.hidden = true;
      els.chartMessage.textContent = '';
      return;
    }
    els.chartMessage.hidden = false;
    els.chartMessage.className = 'nf-chart-message is-' + kind;
    els.chartMessage.textContent = message;
  }

  function appendMetaRow(label, value, className) {
    var wrapper = document.createElement('div');
    var term = document.createElement('dt');
    var definition = document.createElement('dd');
    term.textContent = label;
    definition.textContent = value;
    if (className) definition.className = className;
    wrapper.appendChild(term);
    wrapper.appendChild(definition);
    els.metaGrid.appendChild(wrapper);
  }

  function renderMetadata(curve) {
    els.metaTitle.textContent = curve.species + ' · ' + curve.tile_id + ' · ' + curve.province;
    els.metaBadges.textContent = '';
    [
      { text: statusLabel(curve.status), className: 'is-' + curve.status },
      {
        text: curve.checks_all_pass ? 'Checks pass' : 'Inherited QC exception',
        className: curve.checks_all_pass ? 'is-built' : 'is-inherited'
      }
    ].forEach(function (badge) {
      var element = document.createElement('span');
      element.className = 'nf-badge ' + badge.className;
      element.textContent = badge.text;
      els.metaBadges.appendChild(element);
    });

    els.metaGrid.textContent = '';
    appendMetaRow('Province', state.provinceLabels[curve.province] + ' (' + curve.province + ')');
    appendMetaRow('Tile', curve.tile_id, 'is-mono');
    appendMetaRow('Species', curve.species + ' · ' + humanize(curve.species_group));
    appendMetaRow('Ecozone', curve.ecozone);
    appendMetaRow('Ecoprovince', curve.ecoprovince);
    appendMetaRow('Target CMAI', fmtAge(curve.target_cmai_age_years), 'is-mono');
    appendMetaRow('Target source', curve.target_source, 'is-mono');
    appendMetaRow(
      'Raw CMAI',
      fmtAge(curve.cmai_age_raw) + ' · ' + fmtVolume(curve.cmai_value_raw),
      'is-mono'
    );
    appendMetaRow(
      'Chosen CMAI',
      fmtAge(curve.cmai_age_chosen) + ' · ' + fmtVolume(curve.cmai_value_chosen),
      'is-mono'
    );
    appendMetaRow('CMAI error', fmtNumber(curve.cmai_age_error_years, 0) + ' y', 'is-mono');
    appendMetaRow(
      'p / s / J',
      fmtNumber(curve.p, 3) + ' / ' + fmtNumber(curve.s, 3) + ' / ' + fmtInt(curve.J),
      'is-mono'
    );
    appendMetaRow('CMAI ratio', fmtNumber(curve.cmai_ratio, 3), 'is-mono');
    appendMetaRow('Status', statusLabel(curve.status));
    appendMetaRow('Checks', curve.checks_all_pass ? 'Pass' : 'Inherited QC exception');
    appendMetaRow('Inflections', fmtInt(curve.inflections), 'is-mono');
    appendMetaRow(
      'Accepted UID',
      curve.accepted_uid === null
        ? '—'
        : String(curve.accepted_uid) +
            (curve.accepted_status ? ' · ' + curve.accepted_status : ''),
      'is-mono'
    );
    appendMetaRow('Curve UID', String(curve.uid), 'is-mono');
    appendMetaRow('Model ID', curve.model_id, 'is-mono');
  }

  function clearSelection(message) {
    state.selectedKey = null;
    state.selectedElement = null;
    els.list.removeAttribute('aria-activedescendant');
    els.chartTitle.textContent = 'No curve selected';
    els.chartCaption.textContent = message;
    els.metaTitle.textContent = 'No curve selected';
    els.metaBadges.textContent = '';
    els.metaGrid.textContent = '';
    appendMetaRow('Filters', message, 'is-empty');
    if (state.chart) state.chart.clear();
    setChartMessage(message, 'empty');
    if (els.announce) els.announce.textContent = message;
  }

  function loadProvince(code) {
    if (state.provinceCache[code]) {
      return Promise.resolve(state.provinceCache[code]);
    }
    if (state.provincePending[code]) {
      return state.provincePending[code];
    }
    var url = PROVINCE_ROOT + code + '.json';
    var pending = fetch(url, { cache: 'no-store' })
      .then(function (response) {
        if (!response.ok) throw new Error('HTTP ' + response.status + ' for ' + url);
        return response.json();
      })
      .then(function (payload) {
        validateProvincePayload(payload, code);
        state.provinceCache[code] = payload;
        delete state.provincePending[code];
        return payload;
      })
      .catch(function (error) {
        delete state.provincePending[code];
        throw error;
      });
    state.provincePending[code] = pending;
    return pending;
  }

  function selectCurve(cellKey) {
    var curve = state.byKey[cellKey];
    if (!curve) return Promise.resolve();

    state.selectedKey = cellKey;
    syncSelectedOption();
    renderMetadata(curve);
    els.chartTitle.textContent = curve.species + ' · ' + curve.tile_id + ' · ' + curve.province;
    els.chartCaption.textContent =
      'Loading ' + state.provinceLabels[curve.province] + ' (' + curve.province + ') curves…';
    if (state.chart) state.chart.clear();
    setChartMessage('Loading ' + curve.province + ' curves…', 'loading');

    return loadProvince(curve.province)
      .then(function (payload) {
        if (state.selectedKey !== cellKey) return;
        if (!payload.curves[cellKey]) {
          throw new Error('Province payload is missing curve ' + cellKey + '.');
        }
        renderChart(curve, payload.curves[cellKey]);
        els.chartCaption.textContent =
          curve.cell_key +
          ' · raw RSYC dashed vs chosen solid · target CMAI ' +
          fmtAge(curve.target_cmai_age_years) +
          '.';
        announceLoadedCurve(curve);
      })
      .catch(function (error) {
        if (state.selectedKey !== cellKey) return;
        setChartMessage(
          'Could not load ' + curve.province + ' curves: ' + error.message,
          'error'
        );
        els.chartCaption.textContent = 'Province payload unavailable.';
        if (els.announce) {
          els.announce.textContent =
            'Could not load ' + curve.province + ' ' + curve.tile_id + ' ' + curve.species + '.';
        }
      });
  }

  function renderChart(curve, arrays) {
    if (!window.echarts) {
      throw new Error('The local ECharts library did not load.');
    }
    if (!state.chart) {
      state.chart = window.echarts.init(els.chart, null, { renderer: 'canvas' });
    }

    var rawPoints = [];
    var chosenPoints = [];
    var age;
    for (age = 1; age <= EXPECTED_AGES; age += 1) {
      rawPoints.push([age, arrays.raw[age - 1]]);
      chosenPoints.push([age, arrays.chosen[age - 1]]);
    }

    var rawAge = curve.cmai_age_raw;
    var chosenAge = curve.cmai_age_chosen;
    var rawValue = arrays.raw[rawAge - 1];
    var chosenValue = arrays.chosen[chosenAge - 1];
    var targetAge = curve.target_cmai_age_years;

    state.chart.setOption(
      {
        animationDuration: 420,
        animationEasing: 'cubicOut',
        textStyle: { fontFamily: 'IBM Plex Sans, Segoe UI, sans-serif', color: COLORS.inkSoft },
        color: [COLORS.raw, COLORS.chosen],
        grid: { left: 66, right: 32, top: 52, bottom: 54 },
        legend: {
          top: 2,
          left: 0,
          itemWidth: 20,
          itemHeight: 3,
          textStyle: { fontFamily: 'IBM Plex Mono, monospace', fontSize: 10, color: COLORS.inkSoft }
        },
        tooltip: {
          trigger: 'axis',
          backgroundColor: '#081712',
          borderWidth: 0,
          padding: [8, 10],
          textStyle: { color: COLORS.paper, fontFamily: 'IBM Plex Mono, monospace', fontSize: 11 },
          formatter: function (params) {
            if (!params || !params.length) return '';
            var lines = ['Age ' + fmtInt(params[0].axisValue) + ' years'];
            params.forEach(function (entry) {
              lines.push(entry.marker + ' ' + entry.seriesName + ': ' + fmtVolume(entry.value[1]));
            });
            return lines.join('<br>');
          }
        },
        xAxis: {
          type: 'value',
          min: 1,
          max: EXPECTED_AGES,
          name: 'Age (years)',
          nameLocation: 'middle',
          nameGap: 32,
          nameTextStyle: { fontFamily: 'IBM Plex Mono, monospace', fontSize: 10, color: COLORS.muted },
          axisLine: { lineStyle: { color: COLORS.line } },
          axisTick: { lineStyle: { color: COLORS.line } },
          axisLabel: { fontFamily: 'IBM Plex Mono, monospace', fontSize: 10, color: COLORS.muted },
          splitLine: { lineStyle: { color: COLORS.grid } }
        },
        yAxis: {
          type: 'value',
          min: 0,
          name: 'Volume (m³/ha)',
          nameTextStyle: { fontFamily: 'IBM Plex Mono, monospace', fontSize: 10, color: COLORS.muted },
          axisLine: { show: false },
          axisTick: { show: false },
          axisLabel: { fontFamily: 'IBM Plex Mono, monospace', fontSize: 10, color: COLORS.muted },
          splitLine: { lineStyle: { color: COLORS.grid } }
        },
        series: [
          {
            name: 'Raw RSYC',
            type: 'line',
            data: rawPoints,
            showSymbol: false,
            smooth: false,
            lineStyle: { width: 1.4, type: 'dashed', color: COLORS.raw },
            itemStyle: { color: COLORS.raw },
            emphasis: { focus: 'series' },
            markPoint: {
              symbol: 'diamond',
              symbolSize: 10,
              itemStyle: { color: COLORS.raw },
              label: {
                show: true,
                position: 'top',
                distance: 6,
                color: COLORS.raw,
                fontFamily: 'IBM Plex Mono, monospace',
                fontSize: 9,
                formatter: 'Raw CMAI'
              },
              data: [{ name: 'Raw CMAI', coord: [rawAge, rawValue], value: rawValue }]
            }
          },
          {
            name: 'Chosen front end',
            type: 'line',
            data: chosenPoints,
            showSymbol: false,
            smooth: false,
            lineStyle: { width: 2.2, color: COLORS.chosen },
            itemStyle: { color: COLORS.chosen },
            emphasis: { focus: 'series' },
            markLine: {
              silent: true,
              symbol: 'none',
              lineStyle: { color: COLORS.chosen, type: 'dotted', width: 1.4 },
              label: {
                show: true,
                position: 'insideEndTop',
                color: COLORS.chosen,
                fontFamily: 'IBM Plex Mono, monospace',
                fontSize: 9,
                formatter: 'Target ' + fmtAge(targetAge)
              },
              data: [{ xAxis: targetAge }]
            },
            markPoint: {
              symbol: 'circle',
              symbolSize: 10,
              itemStyle: { color: COLORS.chosen, borderColor: COLORS.white, borderWidth: 1.5 },
              label: {
                show: true,
                position: 'top',
                distance: 6,
                color: COLORS.chosen,
                fontFamily: 'IBM Plex Mono, monospace',
                fontSize: 9,
                formatter: 'Chosen CMAI'
              },
              data: [{ name: 'Chosen CMAI', coord: [chosenAge, chosenValue], value: chosenValue }]
            }
          }
        ]
      },
      true
    );
    setChartMessage(null, 'loading');
    state.chart.resize();
  }

  function showFatal(error) {
    var message = error && error.message ? error.message : String(error);
    els.fatal.hidden = false;
    els.fatal.textContent = 'Could not load the national front-end payload: ' + message;
    els.main.setAttribute('aria-busy', 'false');
    els.count.textContent = 'Showing — of ' + fmtInt(EXPECTED_CURVES) + ' curves';
    els.listBadge.textContent = '—';
    els.listNote.textContent = 'The curve list is unavailable until the index loads.';
    els.chartTitle.textContent = 'Index unavailable';
    els.chartCaption.textContent = 'The static index did not load.';
    setChartMessage('The national front-end index failed to load.', 'error');
    els.metaTitle.textContent = 'No curve selected';
    els.metaGrid.textContent = '';
    appendMetaRow('Error', message, 'is-empty');
  }

  function loadIndex() {
    return fetch(INDEX_URL, { cache: 'no-store' })
      .then(function (response) {
        if (!response.ok) throw new Error('HTTP ' + response.status + ' for ' + INDEX_URL);
        return response.json();
      })
      .then(function (payload) {
        validateIndex(payload);
        state.index = payload;
        buildLookups();
        updateHeaderStats();
        populateStaticDomains();
        rebuildDependentDomains();
        els.main.setAttribute('aria-busy', 'false');
        applyFilters();
      });
  }

  function handleListKeydown(event) {
    var keys = state.visibleKeys;
    if (!keys.length) return;
    var current = keys.indexOf(state.selectedKey);
    var nextIndex = null;

    if (event.key === 'ArrowDown') {
      nextIndex = current < 0 ? 0 : Math.min(current + 1, keys.length - 1);
    } else if (event.key === 'ArrowUp') {
      nextIndex = current <= 0 ? 0 : current - 1;
    } else if (event.key === 'Home') {
      nextIndex = 0;
    } else if (event.key === 'End') {
      nextIndex = keys.length - 1;
    } else if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      var enterIndex = current < 0 ? 0 : current;
      selectCurve(keys[enterIndex]).then(scrollSelectedOption);
      return;
    } else {
      return;
    }

    event.preventDefault();
    var nextKey = keys[nextIndex];
    if (!nextKey) return;
    selectCurve(nextKey).then(scrollSelectedOption);
  }

  function bindEvents() {
    els.province.addEventListener('change', applyFilters);
    [
      els.tile,
      els.ecozone,
      els.ecoprovince,
      els.species,
      els.speciesGroup,
      els.targetSource,
      els.status
    ].forEach(function (select) {
      select.addEventListener('change', applyFilters);
    });

    els.search.addEventListener('input', function () {
      window.clearTimeout(freeTextTimer);
      freeTextTimer = window.setTimeout(applyFilters, 120);
    });

    els.curveSearch.addEventListener('input', function () {
      window.clearTimeout(listSearchTimer);
      listSearchTimer = window.setTimeout(renderCurveList, 90);
    });

    els.list.addEventListener('keydown', handleListKeydown);
    els.list.addEventListener('click', function (event) {
      var option = event.target.closest ? event.target.closest('li[data-key]') : null;
      if (!option) return;
      selectCurve(option.dataset.key);
      els.list.focus();
    });
    document.addEventListener('keydown', handlePageKeydown);

    window.addEventListener('resize', function () {
      window.clearTimeout(resizeTimer);
      resizeTimer = window.setTimeout(function () {
        if (state.chart) state.chart.resize();
      }, 120);
    });
  }

  function init() {
    cacheElements();
    bindEvents();
    loadIndex().catch(showFatal);
  }

  init();
})();
