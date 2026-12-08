(function () {
  'use strict';

  var REVIEW_PATH = 'public/data/yield_curves/v33_review_bc.json';
  var V32_PATH = 'public/data/yield_curves/v32_review_bc.json';
  var LIVE_PATH = 'public/data/yield_curves/v2_bc.json';
  var PSP_PATH = 'public/data/yield_curves/psp_bc.json';
  var EXPECTED_CURVES = 191;
  var V32_CURVES = 485;
  var POINTS_PER_CURVE = 200;
  var AGE_MIN = 1;
  var AGE_MAX = 200;
  var DEFAULT_UID = 772;
  var REVIEW_SCHEMA = 'yield-curves/1';
  var REVIEW_ARTIFACT = 'bc_v33_targeted_test_curves';
  var MATURE_LOG_BAR = 0.20;
  var LATE_LOG_BAR = 0.20;
  var CASE_LABELS = {
    all: 'All targeted rows',
    shape_limited: 'Shape-limited',
    hard_cases: 'Hard cases',
    donor_examples: 'Donor examples',
    donor_group: 'Donor / species-absent',
    v31_a_failures: 'v3.1 A failures'
  };

  var state = {
    review: null,
    v32: null,
    live: null,
    psp: null,
    pspByTile: null,
    pspError: null,
    pspLoading: false,
    uids: [],
    uid: null,
    match: 'all',
    case: 'all',
    species: 'all',
    showV33: true,
    showV32: true,
    showRaw: true,
    showPsp: true,
    chart: null
  };

  function $(id) {
    return document.getElementById(id);
  }

  function requireTrue(condition, message) {
    if (!condition) throw new Error(message);
  }

  async function loadJSON(path) {
    var response = await fetch(path, { cache: 'no-store' });
    if (!response.ok) {
      throw new Error('Could not load ' + path + ' (HTTP ' + response.status + ').');
    }
    return response.json();
  }

  function esc(value) {
    return String(value === null || value === undefined ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function finiteNumber(value) {
    var number = Number(value);
    return Number.isFinite(number) ? number : null;
  }

  function fmt(value, digits, fallback) {
    var number = finiteNumber(value);
    if (number === null) return fallback === undefined ? '—' : fallback;
    return number.toLocaleString('en-CA', {
      minimumFractionDigits: digits,
      maximumFractionDigits: digits
    });
  }

  function fmtVolume(value) {
    var number = finiteNumber(value);
    return number === null ? '—' : fmt(number, 1) + ' m³/ha';
  }

  function fmtAge(value) {
    var number = finiteNumber(value);
    return number === null ? '—' : fmt(number, 0) + ' yr';
  }

  function fmtRatio(value) {
    var number = finiteNumber(value);
    return number === null ? '—' : fmt(number, 3);
  }

  function shortHash(value) {
    var text = String(value || '');
    return text.length > 12 ? text.slice(0, 12) + '…' : text || '—';
  }

  function shortText(value, max) {
    var text = String(value || '—');
    return text.length > max ? text.slice(0, max - 1) + '…' : text;
  }

  function validateReview(payload) {
    requireTrue(payload && typeof payload === 'object', 'BC v3.3 test review payload is missing.');
    requireTrue(payload.schema_version === REVIEW_SCHEMA,
      'BC v3.3 test schema is not ' + REVIEW_SCHEMA + '.');
    requireTrue(payload.artifact === REVIEW_ARTIFACT,
      'BC v3.3 test artifact is unexpected.');
    requireTrue(Array.isArray(payload.ages) && payload.ages[0] === AGE_MIN && payload.ages[1] === AGE_MAX,
      'BC v3.3 test age span must be 1-200.');
    requireTrue(payload.curve_count === EXPECTED_CURVES,
      'BC v3.3 test must contain 191 curves, found ' + payload.curve_count + '.');
    requireTrue(payload.curves && typeof payload.curves === 'object',
      'BC v3.3 test curves are missing.');
    requireTrue(payload.meta && typeof payload.meta === 'object',
      'BC v3.3 test metadata is missing.');

    var uids = Object.keys(payload.curves);
    requireTrue(uids.length === EXPECTED_CURVES,
      'BC v3.3 test curve object must contain 191 entries.');
    requireTrue(Object.keys(payload.meta).length === EXPECTED_CURVES,
      'BC v3.3 test metadata must contain 191 entries.');

    uids.forEach(function (uid) {
      var curve = payload.curves[uid];
      var meta = payload.meta[uid];
      requireTrue(Array.isArray(curve) && curve.length === POINTS_PER_CURVE,
        'Curve ' + uid + ' must have 200 points.');
      requireTrue(curve.every(function (value) {
        return Number.isFinite(Number(value)) && Number(value) >= 0;
      }), 'Curve ' + uid + ' contains a non-finite or negative value.');
      requireTrue(meta && Number(meta.uid) === Number(uid),
        'Curve ' + uid + ' metadata UID does not match its key.');
      requireTrue(typeof meta.match_group === 'string' && meta.match_group.length > 0,
        'Curve ' + uid + ' is missing its match class.');
      requireTrue(Number.isFinite(Number(meta.target_age)),
        'Curve ' + uid + ' is missing its target CMAI.');
      requireTrue(Number.isFinite(Number(meta.v33_cmai_age)),
        'Curve ' + uid + ' is missing its v3.3 CMAI.');
      requireTrue(Number(meta.v33_strict) === 1,
        'Curve ' + uid + ' must pass the strict gate.');
      requireTrue(Number(meta.v33_plausible) === 0 || Number(meta.v33_plausible) === 1,
        'Curve ' + uid + ' is missing its plausible flag.');
    });
  }

  function validateV32(payload, review) {
    requireTrue(payload && typeof payload === 'object', 'BC v3.2 comparator payload is missing.');
    requireTrue(payload.curves && typeof payload.curves === 'object',
      'BC v3.2 comparator curves are missing.');
    requireTrue(Object.keys(payload.curves).length === V32_CURVES,
      'BC v3.2 comparator must contain 485 curves.');
    Object.keys(review.meta).forEach(function (uid) {
      var curve = payload.curves[uid];
      requireTrue(Array.isArray(curve) && curve.length === POINTS_PER_CURVE,
        'BC v3.2 comparator UID ' + uid + ' is missing its 200-point curve.');
    });
  }

  function validateLive(payload, review) {
    requireTrue(payload && typeof payload === 'object', 'Raw BC v4.21 payload is missing.');
    requireTrue(payload.province === 'BC', 'Raw payload must be BC.');
    requireTrue(payload.count === V32_CURVES,
      'Raw BC v4.21 payload must contain 485 curves.');
    requireTrue(payload.curves && typeof payload.curves === 'object',
      'Raw BC v4.21 curves are missing.');
    Object.keys(review.meta).forEach(function (uid) {
      var curve = payload.curves[uid];
      requireTrue(curve && typeof curve === 'object',
        'Raw BC v4.21 is missing UID ' + uid + '.');
      requireTrue(Array.isArray(curve.raw) && curve.raw.length === POINTS_PER_CURVE,
        'Raw BC v4.21 UID ' + uid + ' is missing its 200-point raw RSYC curve.');
    });
  }

  function indexPsp(payload) {
    requireTrue(payload && Array.isArray(payload.tiles),
      'PSP payload is missing its tile list.');
    requireTrue(Array.isArray(payload.points),
      'PSP payload is missing its point list.');
    var byTile = new Map();
    payload.tiles.forEach(function (tile) {
      byTile.set(String(tile.tile_id), []);
    });
    payload.points.forEach(function (point) {
      var bucket = byTile.get(String(point.tile_id));
      if (bucket) bucket.push(point);
    });
    return byTile;
  }

  function metaFor(uid) {
    return state.review.meta[String(uid)] || null;
  }

  function tileFor(meta) {
    if (meta.tile) return meta.tile;
    var v32Meta = state.v32 && state.v32.meta ? state.v32.meta[String(meta.uid)] : null;
    return v32Meta && v32Meta.tile ? v32Meta.tile : null;
  }

  function matchesCase(meta) {
    if (state.case === 'all') return true;
    if (state.case === 'shape_limited') return Number(meta.is_shape_limited) === 1;
    if (state.case === 'hard_cases') return Number(meta.is_hard_case) === 1;
    if (state.case === 'donor_examples') return Number(meta.is_donor_example) === 1;
    if (state.case === 'donor_group') return Number(meta.is_donor_group) === 1;
    if (state.case === 'v31_a_failures') return Number(meta.is_v31_a_failure) === 1;
    return true;
  }

  function filteredUids() {
    return state.uids.filter(function (uid) {
      var meta = metaFor(uid);
      if (state.match !== 'all' && meta.match_group !== state.match) return false;
      if (!matchesCase(meta)) return false;
      if (state.species !== 'all' && meta.species !== state.species) return false;
      return true;
    });
  }

  function selectedUidInScope() {
    var options = filteredUids();
    if (!options.length) return null;
    if (options.some(function (uid) { return uid === state.uid; })) return state.uid;
    return options[0];
  }

  function stepCurve(delta) {
    if (!state.review) return false;
    var options = filteredUids();
    if (options.length < 2) return false;
    var current = options.indexOf(state.uid);
    if (current < 0) current = 0;
    var next = (current + delta + options.length) % options.length;
    state.uid = options[next];
    var select = $('review-curve');
    if (select) select.value = String(state.uid);
    render();
    return true;
  }

  function readUidFromQuery() {
    var requested = Number(new URLSearchParams(window.location.search).get('uid'));
    if (Number.isInteger(requested) && state.review.meta[String(requested)]) return requested;
    if (state.review.meta[String(DEFAULT_UID)]) return DEFAULT_UID;
    return state.uids[0];
  }

  function writeUidToQuery(uid) {
    if (!window.history || !window.history.replaceState) return;
    var url = new URL(window.location.href);
    url.searchParams.set('uid', String(uid));
    window.history.replaceState(null, '', url);
  }

  function populateFilters() {
    var review = state.review;
    var summary = review.summary || {};
    var matchCounts = {};
    var speciesCounts = {};

    state.uids.forEach(function (uid) {
      var meta = metaFor(uid);
      matchCounts[meta.match_group] = (matchCounts[meta.match_group] || 0) + 1;
      speciesCounts[meta.species] = (speciesCounts[meta.species] || 0) + 1;
    });

    var matchSelect = $('review-match');
    var matchOptions = ['<option value="all">All match classes (' + EXPECTED_CURVES + ')</option>'];
    Object.keys(matchCounts).sort().forEach(function (key) {
      matchOptions.push('<option value="' + esc(key) + '">' + esc(key) + ' (' + esc(matchCounts[key]) + ')</option>');
    });
    matchSelect.innerHTML = matchOptions.join('');

    var caseCounts = summary.case_counts || {};
    var caseSelect = $('review-case');
    var caseOptions = [];
    ['all', 'shape_limited', 'hard_cases', 'donor_examples', 'donor_group', 'v31_a_failures']
      .forEach(function (key) {
        if (!caseCounts[key]) return;
        caseOptions.push('<option value="' + esc(key) + '">' + esc(CASE_LABELS[key]) +
          ' (' + esc(caseCounts[key]) + ')</option>');
      });
    caseSelect.innerHTML = caseOptions.join('');

    var speciesSelect = $('review-species');
    var speciesOptions = ['<option value="all">All species &amp; groups (' + EXPECTED_CURVES + ')</option>'];
    Object.keys(speciesCounts).sort().forEach(function (species) {
      speciesOptions.push('<option value="' + esc(species) + '">' + esc(species) +
        ' (' + esc(speciesCounts[species]) + ')</option>');
    });
    speciesSelect.innerHTML = speciesOptions.join('');
  }

  function populateCurveOptions() {
    var select = $('review-curve');
    var options = filteredUids();
    select.innerHTML = options.map(function (uid) {
      var meta = metaFor(uid);
      return '<option value="' + esc(uid) + '">' + esc(uid) + ' · ' + esc(meta.species) + ' · ' +
        esc(meta.bec) + ' · TSA ' + esc(meta.tsa) + ' · target ' + esc(meta.target_age) + ' y</option>';
    }).join('');
    select.disabled = options.length === 0;
    var canStep = options.length > 1;
    ['review-prev-curve', 'review-next-curve'].forEach(function (id) {
      var button = $(id);
      if (button) button.disabled = !canStep;
    });
    var hint = $('review-key-hint');
    if (hint) hint.hidden = !canStep;
    var selected = selectedUidInScope();
    if (selected === null) {
      state.uid = null;
      select.value = '';
      return null;
    }
    state.uid = selected;
    select.value = String(selected);
    return selected;
  }

  function pspPointsFor(meta) {
    if (!state.pspByTile) return [];
    var tile = tileFor(meta);
    if (!tile) return [];
    var bucket = state.pspByTile.get(String(tile)) || [];
    return bucket.filter(function (point) {
      var age = finiteNumber(point.age);
      return age !== null && age >= AGE_MIN && age <= AGE_MAX;
    });
  }

  function pspVolume(point) {
    var wholeStem = finiteNumber(point.volume_wsV);
    if (wholeStem !== null) return wholeStem;
    var total = finiteNumber(point.volume_total);
    return total === null ? 0 : total;
  }

  function fmtBool(value) {
    return Number(value) === 1 ? 'yes' : 'no';
  }

  function card(label, value, sub, className) {
    return '<div class="yield-meta-item' + (className ? ' ' + className : '') + '">' +
      '<span>' + esc(label) + '</span>' +
      '<strong>' + esc(value) + '</strong>' +
      '<small>' + esc(sub) + '</small>' +
      '</div>';
  }

  function renderMeta(meta) {
    var flags = meta.flag_list && meta.flag_list.length ? meta.flag_list.join(' · ') : 'none';
    var status = Number(meta.is_shape_limited) === 1 ? 'shape-limited' : 'plausible';
    var tile = tileFor(meta) || '—';
    var cards = [
      card('UID · species', meta.uid + ' · ' + meta.species,
        meta.species_group + ' · ' + meta.bec + ' · TSA ' + meta.tsa + ' · tile ' + tile),
      card('Case', meta.match_group,
        'hard case ' + fmtBool(meta.is_hard_case) + ' · subset ' + (meta.subset_reasons || '—')),
      card('Target CMAI', fmtAge(meta.target_age),
        'prior ' + (meta.target_prior || '—') + ' · n ' + fmt(meta.target_prior_n, 0)),
      card('v3.3 CMAI', fmtAge(meta.v33_cmai_age),
        'gap ' + fmtAge(meta.v33_cmai_gap) + ' · all-age peak ' + fmtAge(meta.v33_mai_peak_age_all),
        'yield-meta-item--v33'),
      card('Raw defect', fmtAge(meta.raw_cmai_age),
        'raw 20+ CMAI · all-age MAI peak ' + fmtAge(meta.raw_mai_peak_age_all)),
      card('v3.2 baseline', fmtAge(meta.v32_cmai_age),
        meta.v32_source + ' · all-age peak ' + fmtAge(meta.v32_mai_peak_age_all)),
      card('Level scale', fmt(meta.v33_s, 3),
        'basis ' + (meta.v33_s_basis || '—') + ' · V100/raw ' + fmtRatio(meta.v33_v100_ratio_raw)),
      card('V100 / raw', fmtRatio(meta.v33_v100_ratio_raw),
        'v3.3 V100 ' + fmtVolume(meta.v33_v100) + ' · raw V100 ' + fmtVolume(meta.raw_v100)),
      card('Mature / late', fmt(meta.v33_mature_rel, 3) + ' / ' + fmt(meta.v33_late_rel, 3),
        'relative loss · plausible bars ' + fmt(MATURE_LOG_BAR, 2) + ' / ' + fmt(LATE_LOG_BAR, 2),
        'yield-meta-item--raw'),
      card('Gate', 'strict pass · ' + (status === 'plausible' ? 'plausible pass' : 'SHAPE-LIMITED'),
        'V200/V100 ' + fmtRatio(meta.v33_v200_v100) + ' · peak ' + fmtAge(meta.v33_peak_age),
        status === 'plausible' ? 'yield-meta-item--v33' : 'yield-meta-item--gap'),
      card('Shape', meta.v33_family || '—',
        'factor ' + fmt(meta.v33_factor, 2) + ' · late decay ' + fmt(meta.v33_late_decay, 2) +
        ' · s basis ' + (meta.v33_s_basis || '—')),
      card('Reason', meta.v33_binding_issue || 'none',
        meta.v33_gate_reasons || 'no gate reason recorded'),
      card('Flags', flags, 'subset ' + (meta.subset_reasons || '—'))
    ];
    $('review-meta').innerHTML = cards.join('');
  }

  function renderText(meta) {
    var status = Number(meta.is_shape_limited) === 1 ? 'shape-limited' : 'plausible';
    var tile = tileFor(meta) || '—';
    var reason = meta.v33_gate_reasons || meta.v33_binding_issue || 'No gate issue recorded.';

    $('review-source-title').textContent =
      'Target ' + fmtAge(meta.target_age) + ' · v3.3 CMAI ' + fmtAge(meta.v33_cmai_age) +
      ' · ' + (status === 'plausible' ? 'plausible pass' : 'shape-limited');
    $('review-source-body').textContent =
      'Raw 20+ CMAI ' + fmtAge(meta.raw_cmai_age) +
      ' (all-age MAI peak ' + fmtAge(meta.raw_mai_peak_age_all) + '); v3.2 CMAI ' +
      fmtAge(meta.v32_cmai_age) + ' (' + meta.v32_source + '); v3.3 target ' +
      fmtAge(meta.target_age) + ', actual ' + fmtAge(meta.v33_cmai_age) +
      ', gap ' + fmtAge(meta.v33_cmai_gap) + ', all-age peak ' + fmtAge(meta.v33_mai_peak_age_all) +
      '. Level s=' + fmt(meta.v33_s, 3) + ' (' + (meta.v33_s_basis || '—') + ')' +
      '; V100/raw ' + fmtRatio(meta.v33_v100_ratio_raw) +
      '; mature/late relative loss ' + fmt(meta.v33_mature_rel, 3) + ' / ' + fmt(meta.v33_late_rel, 3) +
      '; strict ' + fmtBool(meta.v33_strict) + '; plausible ' + fmtBool(meta.v33_plausible) + '.';
    $('review-source-reason').textContent = reason + ' · subset: ' + (meta.subset_reasons || '—');

    var flagHtml = '';
    var flagList = ['strict ' + fmtBool(meta.v33_strict),
      'plausible ' + fmtBool(meta.v33_plausible)];
    if (Number(meta.is_hard_case) === 1) flagList.push('hard case');
    if (Number(meta.is_donor_example) === 1) flagList.push('donor example');
    if (meta.flag_list && meta.flag_list.length) flagList = flagList.concat(meta.flag_list);
    flagList.forEach(function (flag) {
      var className = 'review-flag';
      if (flag === 'plausible no' || flag === 'shape-limited') className += ' is-gap';
      else if (flag === 'strict yes') className += ' is-empty';
      flagHtml += '<span class="' + className + '">' + esc(flag) + '</span>';
    });
    $('review-flags').innerHTML = flagHtml;

    $('review-gap-title').textContent = status === 'plausible'
      ? 'Plausible gate: pass'
      : 'Shape-limited · data limit';
    $('review-gap-body').textContent = status === 'plausible'
      ? 'The v3.3 curve reaches its target and clears both the strict and plausible-shape gates. ' +
        'Mature/late relative loss ' + fmt(meta.v33_mature_rel, 3) + ' / ' + fmt(meta.v33_late_rel, 3) +
        '; V100/raw ' + fmtRatio(meta.v33_v100_ratio_raw) + '.'
      : 'The curve reaches its target and clears the strict gate, but is shape-limited: ' +
        'mature/late relative loss ' + fmt(meta.v33_mature_rel, 3) + ' / ' + fmt(meta.v33_late_rel, 3) +
        ', V100/raw ' + fmtRatio(meta.v33_v100_ratio_raw) +
        '. This is the explicit data limit, not a win.';
    $('review-binding').textContent = meta.v33_binding_issue
      ? 'Binding issue: ' + meta.v33_binding_issue
      : 'Binding issue: none reported.';

    $('review-status').textContent =
      EXPECTED_CURVES + ' v3.3 test curves · selected UID ' + meta.uid +
      ' · target ' + fmtAge(meta.target_age) +
      ' · strict pass · ' + (status === 'plausible' ? 'plausible pass' : 'shape-limited') +
      (state.pspByTile ? ' · PSP ' + pspPointsFor(meta).length + ' points in tile ' + tile
        : (state.pspError ? ' · PSP unavailable' : ' · PSP loading'));
  }

  function chartLineSeries(name, values, color, width, type, z) {
    return {
      name: name,
      type: 'line',
      yAxisIndex: 0,
      data: values.map(function (value, index) {
        return [index + 1, finiteNumber(value) === null ? 0 : Number(value)];
      }),
      showSymbol: false,
      smooth: false,
      lineStyle: { color: color, width: width, type: type },
      itemStyle: { color: color },
      emphasis: { focus: 'series' },
      z: z
    };
  }

  function chartMarkLines(meta) {
    var marks = [];
    var target = finiteNumber(meta.target_age);
    var actual = finiteNumber(meta.v33_cmai_age);
    var rawCmai = finiteNumber(meta.raw_cmai_age);
    if (target !== null) {
      marks.push({
        xAxis: target,
        lineStyle: { color: '#d98a2b', type: 'dashed', width: 1.1, opacity: 0.85 },
        label: {
          show: true,
          position: 'insideEndTop',
          formatter: 'target ' + fmt(target, 0) + ' y',
          color: '#8a5a12',
          fontFamily: 'IBM Plex Mono, monospace',
          fontSize: 9
        }
      });
    }
    if (actual !== null && Math.abs(actual - (target === null ? -1 : target)) > 0.5) {
      marks.push({
        xAxis: actual,
        lineStyle: { color: '#a94f31', type: 'dotted', width: 1.1, opacity: 0.85 },
        label: {
          show: true,
          position: 'insideStartTop',
          formatter: 'v3.3 CMAI ' + fmt(actual, 0) + ' y',
          color: '#7e3823',
          fontFamily: 'IBM Plex Mono, monospace',
          fontSize: 9
        }
      });
    }
    if (rawCmai !== null && Math.abs(rawCmai - (target === null ? -1 : target)) > 0.5) {
      marks.push({
        xAxis: rawCmai,
        lineStyle: { color: '#7d837c', type: 'dotted', width: 1.0, opacity: 0.55 },
        label: {
          show: true,
          position: 'insideStartBottom',
          formatter: 'raw 20+ CMAI ' + fmt(rawCmai, 0) + ' y',
          color: '#6c786c',
          fontFamily: 'IBM Plex Mono, monospace',
          fontSize: 8
        }
      });
    }
    return marks;
  }

  function isPspParam(param) {
    return !!(param && param.data && param.data.psp) ||
      /^PSP points/.test(String(param && param.seriesName ? param.seriesName : ''));
  }

  function tooltipRow(label, value, color) {
    var row = document.createElement('div');
    row.className = 'review-tip-row';
    var name = document.createElement('span');
    if (typeof color === 'string' && color) {
      var swatch = document.createElement('i');
      swatch.className = 'review-tip-swatch';
      swatch.style.backgroundColor = color;
      name.appendChild(swatch);
    }
    name.appendChild(document.createTextNode(label));
    var amount = document.createElement('b');
    amount.textContent = value;
    row.appendChild(name);
    row.appendChild(amount);
    return row;
  }

  function tooltipExtra(text) {
    var extra = document.createElement('div');
    extra.className = 'review-tip-extra';
    extra.textContent = text;
    return extra;
  }

  function tooltipNode(age, rows, extras) {
    var root = document.createElement('div');
    root.className = 'review-tip';
    var head = document.createElement('div');
    head.className = 'review-tip-head';
    head.textContent = 'AGE ' + fmt(age, 0) + ' YR';
    root.appendChild(head);
    rows.forEach(function (row) { root.appendChild(row); });
    extras.forEach(function (text) { root.appendChild(tooltipExtra(text)); });
    return root;
  }

  function renderChart(meta) {
    var chartEl = $('review-chart');
    if (!window.echarts) {
      throw new Error('ECharts failed to load. Check vendor/echarts.min.js.');
    }
    var v33 = state.review.curves[String(meta.uid)];
    var v32 = state.v32.curves[String(meta.uid)];
    var rawCurve = state.live.curves[String(meta.uid)];
    var raw = rawCurve && Array.isArray(rawCurve.raw) ? rawCurve.raw : [];
    var psp = state.showPsp ? pspPointsFor(meta) : [];
    var series = [];

    if (state.showV33) {
      var v33Series = chartLineSeries('BC v3.3 test curve', v33, '#a94f31', 3, 'solid', 9);
      var marks = chartMarkLines(meta);
      if (marks.length) {
        v33Series.markLine = {
          silent: true,
          symbol: 'none',
          animation: false,
          data: marks
        };
      }
      series.push(v33Series);
    }
    if (state.showV32 && v32) {
      series.push(chartLineSeries('BC v3.2 hybrid', v32, '#2f6fb0', 2.2, 'dashed', 6));
    }
    if (state.showRaw && raw.length) {
      series.push(chartLineSeries('Raw RSYC', raw, '#7d837c', 1.7, 'dotted', 4));
    }
    if (state.showPsp && psp.length) {
      series.push({
        name: 'PSP points (' + psp.length + ')',
        type: 'scatter',
        yAxisIndex: 0,
        data: psp.map(function (point) {
          return { value: [Number(point.age), pspVolume(point)], psp: point };
        }),
        symbolSize: 6.2,
        itemStyle: {
          color: '#66746c',
          opacity: 0.7,
          borderColor: '#fbf6e9',
          borderWidth: 0.6
        },
        emphasis: {
          itemStyle: { color: '#1f3128', opacity: 1, borderColor: '#fbf6e9', borderWidth: 1 }
        },
        z: 5
      });
    }

    if (!series.length) {
      if (state.chart) state.chart.clear();
      $('review-scale-warning').hidden = false;
      $('review-scale-warning').textContent = 'All sources are hidden. Turn on at least one source.';
      return;
    }

    var maxima = [];
    if (state.showV33) maxima = maxima.concat(v33.map(Number));
    if (state.showV32 && v32) maxima = maxima.concat(v32.map(Number));
    if (state.showRaw) maxima = maxima.concat(raw.map(Number));
    var pspValues = psp.map(pspVolume).filter(function (value) {
      return Number.isFinite(value);
    });
    if (pspValues.length) {
      pspValues.sort(function (a, b) { return a - b; });
      maxima.push(pspValues[Math.min(pspValues.length - 1, Math.floor((pspValues.length - 1) * 0.95))]);
    }
    var maxValue = Math.max.apply(null, maxima.filter(function (value) {
      return Number.isFinite(value) && value > 0;
    }).concat([10]));
    var yMax = Math.ceil(maxValue / 50) * 50;
    var warning = $('review-scale-warning');
    warning.hidden = true;

    if (!state.chart) {
      state.chart = window.echarts.init(chartEl, null, { renderer: 'canvas' });
    }
    $('review-loading').hidden = true;
    state.chart.setOption({
      animationDuration: 320,
      textStyle: { fontFamily: 'IBM Plex Sans, Segoe UI, sans-serif', color: '#435347' },
      color: ['#a94f31', '#7d837c', '#2f6fb0', '#66746c'],
      grid: { left: 14, right: 18, top: 58, bottom: 44, containLabel: true },
      legend: {
        type: 'scroll',
        top: 4,
        left: 'center',
        width: '96%',
        itemWidth: 14,
        itemHeight: 8,
        itemGap: 12,
        textStyle: {
          fontFamily: 'IBM Plex Mono, monospace',
          fontSize: 10,
          color: '#435347'
        },
        pageIconColor: '#a94f31'
      },
      tooltip: {
        trigger: 'axis',
        confine: true,
        axisPointer: { type: 'line', lineStyle: { color: '#b8a57e', type: 'dashed' } },
        backgroundColor: '#0c1f19',
        borderColor: '#d98a2b',
        borderWidth: 1,
        padding: 0,
        textStyle: {
          color: '#f3ead7',
          fontFamily: 'IBM Plex Sans, sans-serif',
          fontSize: 12
        },
        formatter: function (params) {
          if (!params || !params.length) return '';
          var age = finiteNumber(params[0].axisValue);
          var rows = [];
          var extras = [];
          var seen = {};
          var pspValues = [];
          var pspPoints = [];

          params.forEach(function (param) {
            if (!param) return;
            var pointAge = Array.isArray(param.value) ? finiteNumber(param.value[0]) : null;
            var rawValue = Array.isArray(param.value) ? param.value[1] : param.value;
            if (isPspParam(param)) {
              if (age === null || pointAge === null || Math.abs(pointAge - age) > 0.51) return;
              var pspValue = finiteNumber(rawValue);
              if (pspValue === null) return;
              pspValues.push(pspValue);
              if (param.data && param.data.psp) {
                pspPoints.push({ point: param.data.psp, value: pspValue });
              }
              return;
            }
            var name = String(param.seriesName || '');
            if (!name || seen[name]) return;
            seen[name] = true;
            var value = finiteNumber(rawValue);
            if (value === null) return;
            rows.push(tooltipRow(name, fmt(value, 1) + ' m³/ha',
              typeof param.color === 'string' ? param.color : null));
          });

          if (pspValues.length === 1 && pspPoints.length === 1) {
            var point = pspPoints[0].point;
            rows.push(tooltipRow(
              'PSP · plot ' + (point.plot_id || '—') + ' · visit ' + (point.visit || '—'),
              fmt(pspValues[0], 1) + ' m³/ha',
              '#66746c'
            ));
          } else if (pspValues.length > 1) {
            var sorted = pspValues.slice().sort(function (a, b) { return a - b; });
            var mid = Math.floor(sorted.length / 2);
            var median = sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2;
            rows.push(tooltipRow(
              'PSP (' + pspValues.length + ' pts at age ' + fmt(age, 0) + ')',
              'median ' + fmt(median, 1) + ' m³/ha',
              '#66746c'
            ));
            extras.push('PSP range ' + fmt(sorted[0], 1) + '–' +
              fmt(sorted[sorted.length - 1], 1) + ' m³/ha');
          }

          return tooltipNode(age, rows, extras);
        }
      },
      xAxis: {
        type: 'value',
        min: AGE_MIN,
        max: AGE_MAX,
        name: 'Age (yr)',
        nameLocation: 'middle',
        nameGap: 28,
        nameTextStyle: {
          fontFamily: 'IBM Plex Mono, monospace',
          fontSize: 10,
          color: '#6c786c'
        },
        axisLabel: {
          fontFamily: 'IBM Plex Mono, monospace',
          fontSize: 10,
          color: '#6c786c'
        },
        splitLine: { lineStyle: { color: 'rgba(184, 165, 126, 0.28)' } }
      },
      yAxis: {
        type: 'value',
        min: 0,
        max: yMax,
        name: 'Volume (m³/ha)',
        nameTextStyle: {
          fontFamily: 'IBM Plex Mono, monospace',
          fontSize: 10,
          color: '#6c786c'
        },
        axisLabel: {
          fontFamily: 'IBM Plex Mono, monospace',
          fontSize: 10,
          color: '#6c786c',
          formatter: function (value) { return fmt(value, 0); }
        },
        splitLine: { lineStyle: { color: 'rgba(184, 165, 126, 0.28)' } }
      },
      series: series
    }, true);
  }

  function render() {
    if (!state.review) return;
    var uid = state.uid;
    if (uid === null) {
      if (state.chart) state.chart.clear();
      $('review-meta').innerHTML = '';
      $('review-loading').hidden = true;
      $('review-error').hidden = true;
      $('review-status').textContent = 'No curves match the current filters.';
      $('review-source-title').textContent = 'No curve selected';
      $('review-source-body').textContent = 'Choose another match class, case or species.';
      $('review-source-reason').textContent = '—';
      $('review-flags').innerHTML = '';
      $('review-gap-title').textContent = '—';
      $('review-gap-body').textContent = '—';
      $('review-binding').textContent = '—';
      return;
    }
    var meta = metaFor(uid);
    writeUidToQuery(uid);
    renderMeta(meta);
    renderText(meta);
    renderChart(meta);
  }

  function renderSummary() {
    var summary = state.review.summary || {};
    var raw = summary.raw_distribution || {};
    var retentionAll = (summary.v32_retention || {}).TOTAL || {};
    var v33 = summary.v33 || {};
    var comparators = summary.comparators || {};
    var files = summary.source_files || {};
    var counts = [
      ['Targeted rows', EXPECTED_CURVES],
      ['Raw all-age peak age 2', (raw.peak_all_age_2 || 0) + ' / 485'],
      ['Raw 20+ CMAI age 20', (raw.cmai_20plus_age_20 || 0) + ' / 485'],
      ['Raw 20+ CMAI age 24', (raw.cmai_20plus_age_24 || 0) + ' / 485'],
      ['v3.2 retained raw', (retentionAll.identical_raw_curve || 0) + ' / 485'],
      ['v3.3 target CMAI', (v33.all_age_peak_at_target || 0) + ' / 191'],
      ['v3.3 CMAI 2/20/24', '0 / 191'],
      ['Shape plausible', (v33.plausible_pass || 0) + ' / 191'],
      ['Shape-limited', (v33.plausible_fail || 0) + ' / 191'],
      ['Hard cases', (summary.case_counts || {}).hard_cases || 0],
      ['Donor examples', (summary.case_counts || {}).donor_examples || 0],
      ['Full 485 scaling', 'in progress']
    ];
    $('review-counts').innerHTML = counts.map(function (pair) {
      return '<div class="review-count"><span>' + esc(pair[0]) + '</span><strong>' + esc(pair[1]) + '</strong></div>';
    }).join('');

    var comparatorRows = [
      ['raw RSYC', comparators.raw],
      ['v3.1 emitted', comparators.v31],
      ['v3.2 emitted', comparators.v32],
      ['v3.3 test', comparators.v33]
    ].map(function (pair) {
      var data = pair[1] || {};
      return '<tr><td>' + esc(pair[0]) + '</td>' +
        '<td class="num">' + esc(data.strict_pass === undefined ? '—' : data.strict_pass) + '</td>' +
        '<td class="num">' + esc(data.plausible_pass === undefined ? '—' : data.plausible_pass) + '</td>' +
        '<td class="num">' + esc(data.cmai_gap_median === undefined ? '—' : data.cmai_gap_median) + '</td>' +
        '<td class="num">' + esc(data.decline_count === undefined ? '—' : data.decline_count) + '</td></tr>';
    }).join('');
    if ($('review-comparator-body')) $('review-comparator-body').innerHTML = comparatorRows;

    var rawRows = [
      ['all-age MAI peak age 2', (raw.peak_all_age_2 || 0) + ' / 485'],
      ['all-age MAI peak <= 5', (raw.peak_all_le5 || 0) + ' / 485'],
      ['20+ CMAI age 20', (raw.cmai_20plus_age_20 || 0) + ' / 485'],
      ['20+ CMAI age 24', (raw.cmai_20plus_age_24 || 0) + ' / 485'],
      ['20+ CMAI 20–30', (raw.cmai_20plus_20_30 || 0) + ' / 485'],
      ['v3.2 identical to raw', (retentionAll.identical_raw_curve || 0) + ' / 485'],
      ['v3.2 all-age peak age 2', (retentionAll.all_age_peak_2 || 0) + ' / 485'],
      ['v3.2 20+ CMAI age 24', (retentionAll.cmai_24 || 0) + ' / 485'],
      ['v3.3 strict pass', (v33.strict_pass || 0) + ' / 191'],
      ['v3.3 plausible pass', (v33.plausible_pass || 0) + ' / 191'],
      ['v3.3 shape-limited', (v33.plausible_fail || 0) + ' / 191']
    ].map(function (pair) {
      return '<tr><td>' + esc(pair[0]) + '</td><td class="num">' + esc(pair[1]) + '</td></tr>';
    }).join('');
    if ($('review-raw-body')) $('review-raw-body').innerHTML = rawRows;

    var shapeLimited = state.uids.filter(function (uid) {
      return Number(metaFor(uid).is_shape_limited) === 1;
    }).sort(function (a, b) { return a - b; });
    var shapeRows = shapeLimited.map(function (uid) {
      var meta = metaFor(uid);
      var reason = meta.v33_binding_issue || meta.v33_gate_reasons || '—';
      return '<tr><td class="num"><strong>' + esc(uid) + '</strong></td>' +
        '<td>' + esc(meta.match_group) + '</td>' +
        '<td class="num">' + esc(fmtAge(meta.target_age)) + '</td>' +
        '<td class="num">' + esc(fmtAge(meta.v33_cmai_age)) + '</td>' +
        '<td class="num">' + esc(fmtRatio(meta.v33_v100_ratio_raw)) + '</td>' +
        '<td class="num">' + esc(fmt(meta.v33_mature_rel, 3)) + '</td>' +
        '<td class="num">' + esc(fmt(meta.v33_late_rel, 3)) + '</td>' +
        '<td class="v33-reason" title="' + esc(reason) + '">' + esc(shortText(reason, 72)) + '</td></tr>';
    }).join('');
    if ($('review-shape-limited-body')) $('review-shape-limited-body').innerHTML = shapeRows;

    var donorExamples = state.uids.filter(function (uid) {
      return Number(metaFor(uid).is_donor_example) === 1;
    }).sort(function (a, b) { return a - b; });
    var donorRows = donorExamples.map(function (uid) {
      var meta = metaFor(uid);
      var reason = meta.v33_binding_issue || '—';
      return '<tr><td class="num"><strong>' + esc(uid) + '</strong></td>' +
        '<td>' + esc(meta.species) + '</td><td>' + esc(meta.bec) + '</td>' +
        '<td>' + esc(meta.target_prior) + ' (n=' + esc(meta.target_prior_n) + ')</td>' +
        '<td class="num">' + esc(fmtAge(meta.target_age)) + '</td>' +
        '<td class="num">' + esc(fmtAge(meta.v33_cmai_age)) + '</td>' +
        '<td class="num">' + esc(fmtRatio(meta.v33_v100_ratio_raw)) + '</td>' +
        '<td>' + esc(Number(meta.is_shape_limited) === 1 ? 'shape-limited' : 'plausible') + '</td>' +
        '<td class="v33-reason" title="' + esc(reason) + '">' + esc(shortText(reason, 72)) + '</td></tr>';
    }).join('');
    if ($('review-donor-example-body')) $('review-donor-example-body').innerHTML = donorRows;

    var fileBits = [];
    if (files.curves) fileBits.push('curves ' + shortHash(files.curves.sha256));
    if (files.metrics) fileBits.push('metrics ' + shortHash(files.metrics.sha256));
    if (files.report) fileBits.push('report ' + shortHash(files.report.sha256));
    if (files.verification) fileBits.push('verification ' + shortHash(files.verification.sha256));
    $('review-source-line').textContent =
      'Source tmp/bc_all/v3/v33_test · 191 targeted rows · full 485 scaling in progress' +
      ' · strict ' + (v33.strict_pass || 0) + '/191' +
      ' · plausible ' + (v33.plausible_pass || 0) + '/191' +
      ' · shape-limited ' + (v33.plausible_fail || 0) + '/191' +
      (fileBits.length ? ' · ' + fileBits.join(' · ') : '') + '.';
    $('review-source').textContent = EXPECTED_CURVES +
      ' targeted curves · BC v3.3 test · full 485 scaling in progress';
  }

  function bindControls() {
    $('review-match').addEventListener('change', function (event) {
      state.match = event.target.value;
      populateCurveOptions();
      render();
    });
    $('review-case').addEventListener('change', function (event) {
      state.case = event.target.value;
      populateCurveOptions();
      render();
    });
    $('review-species').addEventListener('change', function (event) {
      state.species = event.target.value;
      populateCurveOptions();
      render();
    });
    $('review-curve').addEventListener('change', function (event) {
      var uid = Number(event.target.value);
      if (!Number.isInteger(uid) || !state.review.meta[String(uid)]) return;
      state.uid = uid;
      render();
    });
    $('review-prev-curve').addEventListener('click', function () {
      stepCurve(-1);
    });
    $('review-next-curve').addEventListener('click', function () {
      stepCurve(1);
    });
    $('review-show-v33').addEventListener('change', function (event) {
      state.showV33 = event.target.checked;
      render();
    });
    $('review-show-v32').addEventListener('change', function (event) {
      state.showV32 = event.target.checked;
      render();
    });
    $('review-show-raw').addEventListener('change', function (event) {
      state.showRaw = event.target.checked;
      render();
    });
    $('review-show-psp').addEventListener('change', function (event) {
      state.showPsp = event.target.checked;
      if (state.showPsp && !state.pspByTile && !state.pspError && !state.pspLoading) loadPsp();
      render();
    });
    window.addEventListener('keydown', function (event) {
      if (event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
      if (event.key !== 'ArrowUp' && event.key !== 'ArrowDown') return;
      var target = document.activeElement;
      if (isReviewTextTarget(target) && !isCurveNavTarget(target)) return;
      if (stepCurve(event.key === 'ArrowDown' ? 1 : -1)) {
        event.preventDefault();
        event.stopPropagation();
      }
    }, true);
  }

  function isCurveNavTarget(target) {
    if (!target) return false;
    if (target === $('review-curve')) return true;
    return typeof target.closest === 'function' && target.closest('.review-curve-nav') !== null;
  }

  function isReviewTextTarget(target) {
    if (!target) return false;
    var tag = String(target.tagName || '').toUpperCase();
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || tag === 'BUTTON') return true;
    return target.isContentEditable === true;
  }

  async function loadPsp() {
    if (state.pspLoading) return;
    state.pspLoading = true;
    try {
      var payload = await loadJSON(PSP_PATH);
      state.psp = payload;
      state.pspByTile = indexPsp(payload);
      state.pspError = null;
    } catch (error) {
      state.pspError = error && error.message ? error.message : String(error);
      state.pspByTile = null;
    } finally {
      state.pspLoading = false;
    }
    render();
  }

  function showFatal(error) {
    var message = error && error.message ? error.message : String(error);
    var errorEl = $('review-error');
    errorEl.hidden = false;
    errorEl.textContent = 'BC v3.3 test review failed its data guard: ' + message;
    $('review-loading').hidden = true;
    $('review-status').textContent = 'Review data failed to load.';
    $('review-source').textContent = 'Review data failed to load.';
  }

  async function init() {
    try {
      var payloads = await Promise.all([loadJSON(REVIEW_PATH), loadJSON(V32_PATH), loadJSON(LIVE_PATH)]);
      var review = payloads[0];
      var v32 = payloads[1];
      var live = payloads[2];
      validateReview(review);
      validateV32(v32, review);
      validateLive(live, review);
      state.review = review;
      state.v32 = v32;
      state.live = live;
      state.uids = Object.keys(review.curves).map(Number).sort(function (a, b) { return a - b; });
      state.uid = readUidFromQuery();
      populateFilters();
      bindControls();
      state.uid = populateCurveOptions();
      renderSummary();
      render();
      loadPsp();
    } catch (error) {
      showFatal(error);
    }
  }

  init();
})();
