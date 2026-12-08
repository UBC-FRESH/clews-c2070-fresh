(function () {
  'use strict';

  var REVIEW_PATH = 'public/data/yield_curves/v36_review_bc.json';
  var V34_PATH = 'public/data/yield_curves/v34_full_curves.json';
  var LIVE_PATH = 'public/data/yield_curves/v2_bc.json';
  var PSP_PATH = 'public/data/yield_curves/psp_bc.json';
  var EXPECTED_CURVES = 485;
  var V34_CURVES = 485;
  var POINTS_PER_CURVE = 200;
  var AGE_MIN = 1;
  var AGE_MAX = 200;
  var DEFAULT_UID = 772;
  var REVIEW_SCHEMA = 'yield-curves/1';
  var REVIEW_ARTIFACT = 'bc_v36_c2_full_485';
  var CASE_LABELS = {
    all: 'All 485 curves',
    shape_limited: 'Shape-limited',
    c1c2_patch: 'C1/C2 patch rows',
    v200_fail: 'V200/V100 > 1.5',
    decline_fail: 'Decline fail',
    hard_cases: 'Hard cases',
    backend_conflict: 'Backend contract conflict'
  };

  var state = {
    review: null,
    v34: null,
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
    showV36: true,
    showV34: true,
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
    requireTrue(payload && typeof payload === 'object', 'BC v3.6 C2 splice review payload is missing.');
    requireTrue(payload.schema_version === REVIEW_SCHEMA,
      'BC v3.6 C2 splice schema is not ' + REVIEW_SCHEMA + '.');
    requireTrue(payload.artifact === REVIEW_ARTIFACT,
      'BC v3.6 C2 splice artifact is unexpected.');
    requireTrue(Array.isArray(payload.ages) && payload.ages[0] === AGE_MIN && payload.ages[1] === AGE_MAX,
      'BC v3.6 C2 splice age span must be 1-200.');
    requireTrue(payload.curve_count === EXPECTED_CURVES,
      'BC v3.6 C2 splice must contain 485 curves, found ' + payload.curve_count + '.');
    requireTrue(payload.curves && typeof payload.curves === 'object',
      'BC v3.6 C2 splice curves are missing.');
    requireTrue(payload.meta && typeof payload.meta === 'object',
      'BC v3.6 C2 splice metadata is missing.');

    var uids = Object.keys(payload.curves);
    requireTrue(uids.length === EXPECTED_CURVES,
      'BC v3.6 C2 splice curve object must contain 485 entries.');
    requireTrue(Object.keys(payload.meta).length === EXPECTED_CURVES,
      'BC v3.6 C2 splice metadata must contain 485 entries.');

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
        'Curve ' + uid + ' is missing its target T.');
      requireTrue(Number.isFinite(Number(meta.actual_cmai_age)),
        'Curve ' + uid + ' is missing its actual CMAI.');
      requireTrue(Number(meta.zero_2_20_24) === 1,
        'Curve ' + uid + ' must avoid CMAI 2/20/24.');
      requireTrue(Number(meta.raw_preserved) === 1,
        'Curve ' + uid + ' must preserve the raw backend.');
      requireTrue(Number(meta.front_infl) === 1,
        'Curve ' + uid + ' must have one front-end inflection.');
      requireTrue(meta.splice_c1 === 'exact' && meta.splice_c2 === 'exact',
        'Curve ' + uid + ' must be C1/C2 exact at T.');
    });
  }

  function validateV34(payload, review) {
    requireTrue(payload && typeof payload === 'object', 'BC v3.4 comparator payload is missing.');
    requireTrue(payload.curves && typeof payload.curves === 'object',
      'BC v3.4 comparator curves are missing.');
    requireTrue(Object.keys(payload.curves).length === V34_CURVES,
      'BC v3.4 comparator must contain 485 curves.');
    Object.keys(review.meta).forEach(function (uid) {
      var curve = payload.curves[uid];
      requireTrue(Array.isArray(curve) && curve.length === POINTS_PER_CURVE,
        'BC v3.4 comparator UID ' + uid + ' is missing its 200-point curve.');
    });
  }

  function validateLive(payload, review) {
    requireTrue(payload && typeof payload === 'object', 'Raw BC v4.21 payload is missing.');
    requireTrue(payload.province === 'BC', 'Raw payload must be BC.');
    requireTrue(payload.count === V34_CURVES,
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
    return meta.tile || null;
  }

  function matchesCase(meta) {
    if (state.case === 'all') return true;
    if (state.case === 'shape_limited') return Number(meta.is_shape_limited) === 1;
    if (state.case === 'c1c2_patch') return Number(meta.is_negative_raw_slope) === 1;
    if (state.case === 'v200_fail') return Number(meta.is_v200_fail) === 1;
    if (state.case === 'decline_fail') return Number(meta.is_decline_fail) === 1;
    if (state.case === 'hard_cases') return Number(meta.is_hard_case) === 1;
    if (state.case === 'backend_conflict') return Number(meta.is_backend_contract_conflict) === 1;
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

    var totalCounts = summary.counts || {};
    var caseCounts = {
      all: totalCounts.n_curves || EXPECTED_CURVES,
      shape_limited: totalCounts.n_total_infl_gt3,
      c1c2_patch: totalCounts.n_negative_raw_slope,
      v200_fail: totalCounts.n_v200_fail,
      decline_fail: totalCounts.n_decline_fail,
      hard_cases: totalCounts.n_hard_cases,
      backend_conflict: totalCounts.n_backend_contract_conflict
    };
    var caseSelect = $('review-case');
    var caseOptions = [];
    ['all', 'shape_limited', 'c1c2_patch', 'v200_fail', 'decline_fail', 'hard_cases', 'backend_conflict']
      .forEach(function (key) {
        if (caseCounts[key] === undefined) return;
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
    var status = Number(meta.is_shape_limited) === 1 ? 'shape-limited' : 'smooth';
    var backendConflict = Number(meta.is_backend_contract_conflict) === 1;
    var c1Text = meta.splice_c1 === 'exact' ? 'exact' : 'miss';
    var c2Text = meta.splice_c2 === 'exact' ? 'exact' : 'miss';
    var tile = tileFor(meta) || '—';
    var cards = [
      card('UID · species', meta.uid + ' · ' + meta.species,
        meta.species_group + ' · ' + meta.bec + ' · TSA ' + meta.tsa + ' · tile ' + tile),
      card('Case', meta.match_group,
        'hard case ' + fmtBool(meta.is_hard_case) + ' · prior ' + (meta.target_prior || '—') +
        ' (n=' + fmt(meta.target_prior_n, 0) + ')'),
      card('Target T', fmtAge(meta.target_age),
        'v3.3 per-stand-type target · ' + (meta.target_source || meta.target_prior || '—'),
        'yield-meta-item--v36'),
      card('Actual CMAI', fmtAge(meta.actual_cmai_age),
        'gap ' + fmtAge(meta.cmai_gap) + ' · zero 2/20/24 ' + fmtBool(meta.zero_2_20_24),
        'yield-meta-item--v36'),
      card('Raw defect', fmtAge(meta.raw_cmai_age),
        'raw 20+ CMAI · all-age MAI peak ' + fmtAge(meta.raw_mai_peak_age)),
      card('Front / backend inflections', fmt(meta.front_infl, 0) + ' / ' + fmt(meta.backend_infl, 0),
        'total ' + fmt(meta.total_infl, 0) + ' · assembled ' + fmt(meta.assembled_infl, 0),
        (meta.total_infl || 0) > 3 ? 'yield-meta-item--gap' : 'yield-meta-item--v36'),
      card('V200/V100', fmtRatio(meta.v200_v100),
        Number(meta.v200_v100) > 1.5 ? 'fail > 1.5' +
          (Number(meta.v200_v100_infeasible) === 1 ? ' · infeasible at cap' : '') : 'pass ≤ 1.5',
        Number(meta.v200_v100) > 1.5 ? 'yield-meta-item--gap' : ''),
      card('C1/C2 splice', 'C1 ' + c1Text + ' · C2 ' + c2Text,
        'value gap ' + fmt(meta.front_c1_value_gap, 2) + ' · slope gap ' + fmt(meta.front_c1_slope_gap, 2) +
        ' · curvature gap ' + fmt(meta.front_c2_curvature_gap, 2),
        meta.splice_c1 === 'exact' && meta.splice_c2 === 'exact' ? '' : 'yield-meta-item--gap'),
      card('Backend conflict', backendConflict ? 'contract conflict' : 'none',
        'exact MAI conflict ' + fmtBool(meta.is_backend_conflict) +
        (meta.backend_contract_reasons ? ' · ' + meta.backend_contract_reasons : ''),
        backendConflict ? 'yield-meta-item--gap' : ''),
      card('Data-limit flags', flags,
        meta.prior_low_n ? 'prior n < 3' : 'target prior n ≥ 3'),
      card('Front end', fmt(meta.front_base_width, 2) + ' y base + ' + fmt(meta.front_patch_width, 2) + ' y patch',
        's0 ' + fmt(meta.front_s0, 3) + ' · inflection ' + fmtAge(meta.front_inflection_age) +
        ' · MAI margin ' + fmt(meta.front_mai_margin_rel, 5)),
      card('Level', 'V100/raw ' + fmtRatio(meta.v100_ratio_raw),
        'v3.6 V100 ' + fmtVolume(meta.v100) + ' · VT/V100 ' + fmtRatio(meta.vt_v100)),
      card('Gate', status,
        'smooth ' + fmtBool(Number(meta.smoothness_flag) === 'smooth') +
        ' · plausible ' + fmtBool(meta.plausible),
        Number(meta.is_shape_limited) === 1 ? 'yield-meta-item--gap' : 'yield-meta-item--v36'),
      card('Reason', meta.backend_contract_reasons || meta.data_limit_flags || 'none',
        'backend ' + (meta.backend_contract_reasons || 'none') +
        ' · limits ' + (meta.data_limit_flags || 'none'))
    ];
    $('review-meta').innerHTML = cards.join('');
  }

  function renderText(meta) {
    var status = Number(meta.is_shape_limited) === 1 ? 'shape-limited' : 'smooth';
    var tile = tileFor(meta) || '—';
    var reason = meta.backend_contract_reasons || meta.data_limit_flags || 'No data limit recorded.';
    var c1Text = meta.splice_c1 === 'exact' ? 'exact' : 'miss';
    var c2Text = meta.splice_c2 === 'exact' ? 'exact' : 'miss';
    var backendConflict = Number(meta.is_backend_contract_conflict) === 1;

    $('review-source-title').textContent =
      'T ' + fmtAge(meta.target_age) + ' · CMAI ' + fmtAge(meta.actual_cmai_age) + ' · ' + status;
    $('review-source-body').textContent =
      'Raw 20+ CMAI ' + fmtAge(meta.raw_cmai_age) +
      ' (all-age MAI peak ' + fmtAge(meta.raw_mai_peak_age) + '); v3.6 T ' +
      fmtAge(meta.target_age) + ', actual CMAI ' + fmtAge(meta.actual_cmai_age) +
      ', gap ' + fmtAge(meta.cmai_gap) + '. Front end ' + fmt(meta.front_infl, 0) +
      ' inflection; raw backend ' + fmt(meta.backend_infl, 0) +
      ' structural, total ' + fmt(meta.total_infl, 0) +
      ' (assembled ' + fmt(meta.assembled_infl, 0) + '). V200/V100 ' + fmtRatio(meta.v200_v100) +
      '; C1 ' + c1Text + '; C2 ' + c2Text + '; backend contract conflict ' + fmtBool(meta.is_backend_contract_conflict) +
      '; data limits ' + (meta.data_limit_flags || 'none') + '.';
    $('review-source-reason').textContent = reason;

    var flagHtml = '';
    var flagList = [
      'front ' + fmt(meta.front_infl, 0),
      'backend ' + fmt(meta.backend_infl, 0),
      'total ' + fmt(meta.total_infl, 0),
      'C1 ' + c1Text,
      'C2 ' + c2Text,
      'plausible ' + fmtBool(meta.plausible)
    ];
    if (Number(meta.is_hard_case) === 1) flagList.push('hard case');
    if (meta.flag_list && meta.flag_list.length) flagList = flagList.concat(meta.flag_list);
    flagList.forEach(function (flag) {
      var className = 'review-flag';
      if (/shape|limited|fail|negative|conflict/.test(flag)) className += ' is-gap';
      else if (/plausible yes|C1 exact/.test(flag)) className += ' is-empty';
      flagHtml += '<span class="' + className + '">' + esc(flag) + '</span>';
    });
    $('review-flags').innerHTML = flagHtml;

    $('review-gap-title').textContent = Number(meta.is_shape_limited) === 1
      ? 'Shape-limited · total infl ' + fmt(meta.total_infl, 0)
      : (backendConflict ? 'Backend contract conflict' : 'Plausible gate: pass');
    $('review-gap-body').textContent = Number(meta.is_shape_limited) === 1
      ? 'The raw backend itself carries ' + fmt(meta.backend_infl, 0) +
        ' structural inflections; the front end adds one. The backend was not altered. ' +
        'This is the explicit shape limit, not a front-end failure.'
      : (backendConflict
        ? 'The exact backend MAI conflict is ' + fmtBool(meta.is_backend_conflict) +
          ', but the broader splice contract is flagged: ' +
          (meta.backend_contract_reasons || 'see flags') + '.'
        : 'The curve reaches T, preserves the raw backend for a ≥ T, and clears the smooth/plausible gates.');
    $('review-binding').textContent = reason === 'No data limit recorded.'
      ? 'No backend or data-limit binding recorded.'
      : 'Binding: ' + reason;

    $('review-status').textContent =
      EXPECTED_CURVES + ' v3.6 C2 splice curves · selected UID ' + meta.uid +
      ' · T ' + fmtAge(meta.target_age) +
      ' · total infl ' + fmt(meta.total_infl, 0) +
      ' · ' + status +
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
    var actual = finiteNumber(meta.actual_cmai_age);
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
          formatter: 'v3.6 CMAI ' + fmt(actual, 0) + ' y',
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
    var v36 = state.review.curves[String(meta.uid)];
    var v34 = state.v34.curves[String(meta.uid)];
    var rawCurve = state.live.curves[String(meta.uid)];
    var raw = rawCurve && Array.isArray(rawCurve.raw) ? rawCurve.raw : [];
    var psp = state.showPsp ? pspPointsFor(meta) : [];
    var series = [];

    if (state.showV36) {
      var v36Series = chartLineSeries('BC v3.6 C2 splice', v36, '#a94f31', 3, 'solid', 9);
      var marks = chartMarkLines(meta);
      if (marks.length) {
        v36Series.markLine = {
          silent: true,
          symbol: 'none',
          animation: false,
          data: marks
        };
      }
      series.push(v36Series);
    }
    if (state.showV34 && v34) {
      series.push(chartLineSeries('BC v3.4', v34, '#2f6fb0', 2.2, 'dashed', 6));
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
    if (state.showV36) maxima = maxima.concat(v36.map(Number));
    if (state.showV34 && v34) maxima = maxima.concat(v34.map(Number));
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
      color: ['#a94f31', '#2f6fb0', '#7d837c', '#66746c'],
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
    var countsData = summary.counts || {};
    var files = summary.source_files || {};
    var counts = [
      ['v3.6 curves', countsData.n_curves || EXPECTED_CURVES],
      ['Target CMAI exact', (countsData.n_cmai_exact || 0) + ' / 485'],
      ['CMAI 2/20/24', '0 / 485'],
      ['C1 exact at T', (countsData.n_c1_exact || 0) + ' / 485'],
      ['C2 exact at T', (countsData.n_c2_exact || 0) + ' / 485'],
      ['Raw backend exact a≥T', (countsData.n_raw_preserved || 0) + ' / 485'],
      ['Front end one inflection', (countsData.n_front_one_inflection || 0) + ' / 485'],
      ['Total inflections ≤3', (countsData.n_total_infl_le3 || 0) + ' / 485'],
      ['Plausible', (countsData.n_plausible || 0) + ' / 485'],
      ['Shape-limited', (countsData.n_total_infl_gt3 || 0) + ' / 485'],
      ['C1/C2 patch rows', (countsData.n_negative_raw_slope || 0) + ' / 485'],
      ['V200/V100 > 1.5', (countsData.n_v200_fail || 0) + ' / 485'],
      ['Decline fail', (countsData.n_decline_fail || 0) + ' / 485'],
      ['Backend contract conflict', (countsData.n_backend_contract_conflict || 0) + ' / 485']
    ];
    $('review-counts').innerHTML = counts.map(function (pair) {
      return '<div class="review-count"><span>' + esc(pair[0]) + '</span><strong>' + esc(pair[1]) + '</strong></div>';
    }).join('');

    var comparators = (summary.comparators || []).filter(function (row) {
      return row.n !== null;
    });
    if ($('review-comparator-body')) {
      $('review-comparator-body').innerHTML = comparators.map(function (row) {
        return '<tr><td>' + esc(row.label) + '</td>' +
          '<td class="num">' + esc(fmt(row.strict, 0)) + '</td>' +
          '<td class="num">' + esc(fmt(row.plausible, 0)) + '</td>' +
          '<td class="num">' + esc(fmt(row.true_max, 0)) + '</td>' +
          '<td class="num">' + esc(fmt(row.decline, 0)) + '</td>' +
          '<td class="num">' + esc(fmt(row.v200_pass, 0)) + '</td>' +
          '<td class="num">' + esc(fmt(row.zero_bad, 0)) + '</td>' +
          '<td class="num">' + esc(fmt(row.cmai_gap_median, 0)) + '</td></tr>';
      }).join('');
    }

    if ($('review-inflection-body')) {
      $('review-inflection-body').innerHTML = (summary.inflection_summary || []).map(function (row) {
        return '<tr><td>' + esc(row.metric) + '</td>' +
          '<td class="num">' + esc(fmt(row.min, 0)) + '</td>' +
          '<td class="num">' + esc(fmt(row.median, 2)) + '</td>' +
          '<td class="num">' + esc(fmt(row.p95, 2)) + '</td>' +
          '<td class="num">' + esc(fmt(row.max, 0)) + '</td>' +
          '<td class="num">' + esc(fmt(row.count_gt_3, 0)) + '</td></tr>';
      }).join('');
    }

    if ($('review-donor-body')) {
      $('review-donor-body').innerHTML = (summary.donor_summary || []).map(function (row) {
        return '<tr><td>' + esc(row.match_group) + '</td><td>' + esc(row.target_prior) + '</td>' +
          '<td class="num">' + esc(fmt(row.n, 0)) + '</td>' +
          '<td class="num">' + esc(fmt(row.target_median, 0)) + '</td>' +
          '<td class="num">' + esc(fmt(row.target_min, 0)) + '</td>' +
          '<td class="num">' + esc(fmt(row.target_max, 0)) + '</td>' +
          '<td class="num">' + esc(fmt(row.plausible, 0)) + '</td>' +
          '<td class="num">' + esc(fmt(row.backend_contract_conflict, 0)) + '</td></tr>';
      }).join('');
    }

    function shapeRow(uid) {
      var meta = metaFor(uid);
      return '<tr><td class="num"><strong>' + esc(uid) + '</strong></td>' +
        '<td>' + esc(meta.match_group) + '</td>' +
        '<td class="num">' + esc(fmtAge(meta.target_age)) + '</td>' +
        '<td class="num">' + esc(fmt(meta.backend_infl, 0)) + '</td>' +
        '<td class="num">' + esc(fmt(meta.total_infl, 0)) + '</td>' +
        '<td class="num">' + esc(fmtRatio(meta.v100_ratio_raw)) + '</td>' +
        '<td class="num">' + esc(fmtRatio(meta.v200_v100)) + '</td>' +
        '<td class="v35-reason">' + esc(meta.backend_contract_reasons || meta.data_limit_flags || 'none') + '</td></tr>';
    }
    if ($('review-shape-limited-body')) {
      $('review-shape-limited-body').innerHTML = (summary.shape_limited_uids || []).map(shapeRow).join('');
    }

    if ($('review-c1-body')) {
      $('review-c1-body').innerHTML = (summary.negative_raw_slope_uids || []).map(function (uid) {
        var meta = metaFor(uid);
        return '<tr><td class="num"><strong>' + esc(uid) + '</strong></td>' +
          '<td>' + esc(meta.match_group) + '</td>' +
          '<td class="num">' + esc(fmtAge(meta.target_age)) + '</td>' +
          '<td class="num">' + esc(fmt(meta.front_c1_slope_gap, 4)) + '</td>' +
          '<td class="num">' + esc(fmtRatio(meta.v200_v100)) + '</td>' +
          '<td class="num">' + esc(fmtBool(meta.decline_lenient)) + '</td>' +
          '<td class="v35-reason">' + esc(meta.backend_contract_reasons || 'negative_raw_slope_c2_patch') + '</td></tr>';
      }).join('');
    }

    if ($('review-hard-case-body')) {
      $('review-hard-case-body').innerHTML = (summary.hard_case_uids || []).map(function (uid) {
        var meta = metaFor(uid);
        return '<tr><td class="num"><strong>' + esc(uid) + '</strong></td>' +
          '<td>' + esc(meta.match_group) + '</td>' +
          '<td class="num">' + esc(fmtAge(meta.target_age)) + '</td>' +
          '<td class="num">' + esc(fmtRatio(meta.v100_ratio_raw)) + '</td>' +
          '<td class="num">' + esc(fmtRatio(meta.v200_v100)) + '</td>' +
          '<td>' + esc(meta.smoothness_flag) + '</td>' +
          '<td class="v35-reason">' + esc(meta.data_limit_flags || 'none') + '</td></tr>';
      }).join('');
    }

    var fileBits = [];
    ['curves', 'metrics', 'verification', 'comparators'].forEach(function (key) {
      if (files[key]) fileBits.push(key + ' ' + shortHash(files[key].sha256));
    });
    $('review-source-line').textContent =
      'Source tmp/bc_all/v3/v36_c2 · 485 curves · target exact ' +
      (countsData.n_cmai_exact || 0) + '/485 · raw backend exact ' +
      (countsData.n_raw_preserved || 0) + '/485 · front one inflection ' +
      (countsData.n_front_one_inflection || 0) + '/485 · total ≤3 ' +
      (countsData.n_total_infl_le3 || 0) + '/485 · plausible ' +
      (countsData.n_plausible || 0) + '/485' +
      (fileBits.length ? ' · ' + fileBits.join(' · ') : '') + '.';
    $('review-source').textContent = EXPECTED_CURVES +
      ' v3.6 C2 splice curves · raw backend exact a≥T · C1/C2 exact · front end one inflection';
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
    $('review-show-v36').addEventListener('change', function (event) {
      state.showV36 = event.target.checked;
      render();
    });
    $('review-show-v34').addEventListener('change', function (event) {
      state.showV34 = event.target.checked;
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
    errorEl.textContent = 'BC v3.6 C2 splice review failed its data guard: ' + message;
    $('review-loading').hidden = true;
    $('review-status').textContent = 'Review data failed to load.';
    $('review-source').textContent = 'Review data failed to load.';
  }

  async function init() {
    try {
      var payloads = await Promise.all([loadJSON(REVIEW_PATH), loadJSON(V34_PATH), loadJSON(LIVE_PATH)]);
      var review = payloads[0];
      var v34 = payloads[1];
      var live = payloads[2];
      validateReview(review);
      validateV34(v34, review);
      validateLive(live, review);
      state.review = review;
      state.v34 = v34;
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
