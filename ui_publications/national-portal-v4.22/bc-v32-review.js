(function () {
  'use strict';

  var REVIEW_PATH = 'public/data/yield_curves/v32_review_bc.json';
  var LIVE_PATH = 'public/data/yield_curves/v2_bc.json';
  var PSP_PATH = 'public/data/yield_curves/psp_bc.json';
  var EXPECTED_CURVES = 485;
  var POINTS_PER_CURVE = 200;
  var AGE_MIN = 1;
  var AGE_MAX = 200;
  var DEFAULT_UID = 772;
  var REVIEW_SCHEMA = 'yield-curves/v32-hybrid';
  var REVIEW_ARTIFACT = 'bc_v32_hybrid_485';
  var MATURE_LOG_BAR = 0.10;
  var LATE_LOG_BAR = 0.15;
  var SOURCE_LABELS = {
    v3_current: 'current v3',
    v31_si: 'v3.1 same-stratum A',
    v31_si_pool: 'v3.1 same-zone pool A',
    v31_observed_cmai_gap: 'v3.1 observed raw (CMAI gap)',
    v31_observed_donor: 'v3.1 observed raw (donor)',
    observed_raw: 'observed raw RSYC'
  };

  var state = {
    review: null,
    live: null,
    psp: null,
    pspByTile: null,
    pspError: null,
    pspLoading: false,
    uids: [],
    uid: null,
    match: 'all',
    source: 'all',
    species: 'all',
    showV32: true,
    showRaw: true,
    showLive: true,
    showPsp: true,
    includeLiveScale: true,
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

  function fmtCmai(value) {
    var number = finiteNumber(value);
    return number === null ? '—' : fmt(number, 2) + ' m³/ha/yr';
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

  function validateReview(payload) {
    requireTrue(payload && typeof payload === 'object', 'BC v3.2 hybrid review payload is missing.');
    requireTrue(payload.schema_version === REVIEW_SCHEMA,
      'BC v3.2 hybrid review schema is not ' + REVIEW_SCHEMA + '.');
    requireTrue(payload.artifact === REVIEW_ARTIFACT,
      'BC v3.2 hybrid review artifact is unexpected.');
    requireTrue(Array.isArray(payload.ages) && payload.ages[0] === AGE_MIN && payload.ages[1] === AGE_MAX,
      'BC v3.2 hybrid review age span must be 1-200.');
    requireTrue(payload.curve_count === EXPECTED_CURVES,
      'BC v3.2 hybrid review must contain 485 curves, found ' + payload.curve_count + '.');
    requireTrue(payload.curves && typeof payload.curves === 'object',
      'BC v3.2 hybrid review curves are missing.');
    requireTrue(payload.meta && typeof payload.meta === 'object',
      'BC v3.2 hybrid review metadata is missing.');

    var uids = Object.keys(payload.curves);
    requireTrue(uids.length === EXPECTED_CURVES,
      'BC v3.2 hybrid review curve object must contain 485 entries.');
    requireTrue(Object.keys(payload.meta).length === EXPECTED_CURVES,
      'BC v3.2 hybrid review metadata must contain 485 entries.');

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
      requireTrue(typeof meta.source === 'string' && meta.source.length > 0,
        'Curve ' + uid + ' is missing its v3.2 source.');
      requireTrue(typeof meta.reason === 'string' && meta.reason.length > 0,
        'Curve ' + uid + ' is missing its v3.2 selection reason.');
      requireTrue(typeof meta.selected_label === 'string' && meta.selected_label.length > 0,
        'Curve ' + uid + ' is missing its v3.2 source label.');
      requireTrue(typeof meta.match_group === 'string' && meta.match_group.length > 0,
        'Curve ' + uid + ' is missing its match class.');
      requireTrue(Number.isFinite(Number(meta.cmai_age)),
        'Curve ' + uid + ' is missing its CMAI age.');
      requireTrue(Number.isFinite(Number(meta.v100)),
        'Curve ' + uid + ' is missing its V100.');
      requireTrue(Number(meta.pass_all3) === 0 || Number(meta.pass_all3) === 1,
        'Curve ' + uid + ' is missing its pass_all3 flag.');
      requireTrue(Number(meta.pass_all3_strict) === 0 || Number(meta.pass_all3_strict) === 1,
        'Curve ' + uid + ' is missing its pass_all3_strict flag.');
    });
  }

  function validateLive(payload, review) {
    requireTrue(payload && typeof payload === 'object', 'Live BC v4.21 payload is missing.');
    requireTrue(payload.province === 'BC', 'Live payload must be BC.');
    requireTrue(payload.count === EXPECTED_CURVES,
      'Live BC v4.21 payload must contain 485 curves.');
    requireTrue(payload.curves && typeof payload.curves === 'object',
      'Live BC v4.21 curves are missing.');
    Object.keys(review.meta).forEach(function (uid) {
      var curve = payload.curves[uid];
      requireTrue(curve && typeof curve === 'object',
        'Live BC v4.21 is missing UID ' + uid + '.');
      requireTrue(Array.isArray(curve.raw) && curve.raw.length === POINTS_PER_CURVE,
        'Live BC v4.21 UID ' + uid + ' is missing its 200-point raw RSYC curve.');
      requireTrue(Array.isArray(curve.v2_potential) && curve.v2_potential.length === POINTS_PER_CURVE,
        'Live BC v4.21 UID ' + uid + ' is missing its 200-point v2 potential curve.');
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

  function filteredUids() {
    return state.uids.filter(function (uid) {
      var meta = metaFor(uid);
      if (state.match !== 'all' && meta.match_group !== state.match) return false;
      if (state.source !== 'all' && meta.source !== state.source) return false;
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
    var matchCounts = summary.match_group_counts || {};
    var sourceCounts = summary.source_counts || {};

    var matchSelect = $('review-match');
    var matchOptions = ['<option value="all">All match classes (' + EXPECTED_CURVES + ')</option>'];
    Object.keys(matchCounts).sort().forEach(function (key) {
      matchOptions.push('<option value="' + esc(key) + '">' + esc(key) + ' (' + esc(matchCounts[key]) + ')</option>');
    });
    matchSelect.innerHTML = matchOptions.join('');

    var sourceSelect = $('review-source-filter');
    var sourceOptions = ['<option value="all">All sources (' + EXPECTED_CURVES + ')</option>'];
    Object.keys(sourceCounts).sort().forEach(function (key) {
      var label = SOURCE_LABELS[key] || key;
      sourceOptions.push('<option value="' + esc(key) + '">' + esc(label) +
        ' · ' + esc(key) + ' (' + esc(sourceCounts[key]) + ')</option>');
    });
    sourceSelect.innerHTML = sourceOptions.join('');

    var speciesCounts = {};
    state.uids.forEach(function (uid) {
      var species = metaFor(uid).species;
      speciesCounts[species] = (speciesCounts[species] || 0) + 1;
    });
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
        esc(meta.bec) + ' · TSA ' + esc(meta.tsa) + ' · ' + esc(meta.source) + '</option>';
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
    var bucket = state.pspByTile.get(String(meta.tile)) || [];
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

  function liveV100(curve) {
    var raw = curve && curve.raw;
    if (!Array.isArray(raw) || raw.length < 100) return null;
    var base = finiteNumber(raw[99]);
    var ratio = finiteNumber(curve.r100_potential);
    return base === null || ratio === null ? null : base * ratio;
  }

  function fmtBool(value) {
    return Number(value) === 1 ? 'yes' : 'no';
  }

  function passText(value) {
    return Number(value) === 1 ? 'pass' : 'miss';
  }

  function card(label, value, sub, className) {
    return '<div class="yield-meta-item' + (className ? ' ' + className : '') + '">' +
      '<span>' + esc(label) + '</span>' +
      '<strong>' + esc(value) + '</strong>' +
      '<small>' + esc(sub) + '</small>' +
      '</div>';
  }

  function renderMeta(meta, liveCurve) {
    var live = liveCurve || {};
    var flags = meta.flag_list && meta.flag_list.length ? meta.flag_list.join(' · ') : 'none';
    var gap = finiteNumber(meta.cmai_error_target);
    var compositeGap = finiteNumber(meta.composite_cmai_gap_diagnostic);
    var selectedCompositeGap = finiteNumber(meta.selected_composite_cmai_gap);
    var scored = Number(meta.cmai_scored) === 1;
    var gapValue = scored ? gap : compositeGap;
    var gapClass = gapValue !== null && gapValue > 0 ? 'yield-meta-item--gap' : '';
    var liveGrade = live.evidence_grade || live.tier || live.operational_tier || 'unknown';
    var liveV100Value = liveV100(live);
    var rawV100 = live && Array.isArray(live.raw) ? finiteNumber(live.raw[99]) : null;
    var sourceLabel = SOURCE_LABELS[meta.source] || meta.source;
    var cards = [
      card('UID · species', meta.uid + ' · ' + meta.species,
        meta.species_group + ' · ' + meta.bec + ' · TSA ' + meta.tsa + ' · tile ' + meta.tile),
      card('Hybrid source', sourceLabel, 'source code ' + meta.source, 'yield-meta-item--v32'),
      card('Selection', meta.selected_candidate || '—',
        'stage ' + String(meta.selection_stage || '—').replace(/\|/g, ' · ').replace(/_/g, ' ') +
        ' · fallback ' + (meta.selection_fallback || 'none')),
      card('Match class', meta.match_group, meta.bec_zone + ' · pool ' + fmt(meta.selection_pool_size, 0) +
        ' · candidates ' + fmt(meta.candidate_count, 0)),
      card('v3.2 V100', fmtVolume(meta.v100),
        'CMAI ' + fmtCmai(meta.cmai) + ' at ' + fmtAge(meta.cmai_age), 'yield-meta-item--v32'),
      card('v3.2 peak', fmtVolume(meta.peak),
        'at ' + fmtAge(meta.peak_age) + ' · V200/V100 ' + fmtRatio(meta.v200_v100)),
      card('Mature fit', fmt(meta.mature_raw_abs_log, 3) + ' |log|',
        passText(meta.mature_pass) + ' · ≤ ' + fmt(MATURE_LOG_BAR, 2) + ' bar · ' +
        fmt(meta.mature_ok_count, 0) + ' candidates pass', 'yield-meta-item--raw'),
      card('Late fit', fmt(meta.late_shape_abs_log, 3) + ' |log|',
        passText(meta.late_pass) + ' · ≤ ' + fmt(LATE_LOG_BAR, 2) + ' bar · ' +
        fmt(meta.late_ok_count, 0) + ' candidates pass', 'yield-meta-item--raw'),
      card('Target CMAI age', fmtAge(meta.target_age),
        'basis ' + (meta.target_basis || '—') + ' · composite ' + fmtAge(meta.composite_cmai_age),
        'yield-meta-item--raw'),
      card('CMAI age / error', fmtAge(meta.cmai_age),
        'target ' + fmtAge(meta.target_age) + ' · error ' + fmtAge(meta.cmai_error_target)),
      card('CMAI gap', gapValue === null ? '—' : fmtAge(gapValue),
        scored ? 'selected-SI CMAI gap · scored'
          : 'composite diagnostic · not scored' +
            (selectedCompositeGap === null ? '' : ' · selected ' + fmtAge(selectedCompositeGap)),
        gapClass),
      card('Pass all3', fmtBool(meta.pass_all3),
        'strict ' + fmtBool(meta.pass_all3_strict) + ' · core 274 ' + fmtBool(meta.core_274),
        'yield-meta-item--v32'),
      card('Raw RSYC', 'V100 ' + fmtVolume(rawV100), 'from v2_bc.json raw curve'),
      card('Live BC v4.21', liveGrade,
        'V100 ' + fmtVolume(liveV100Value) + ' · ' + (live.verdict || 'live curve'), 'yield-meta-item--live'),
      card('Flags', flags,
        meta.binding_issue ? 'binding: ' + meta.binding_issue : 'no binding issue recorded')
    ];
    $('review-meta').innerHTML = cards.join('');
  }

  function renderText(meta, liveCurve) {
    var scored = Number(meta.cmai_scored) === 1;
    var gap = finiteNumber(meta.cmai_error_target);
    var compositeGap = finiteNumber(meta.composite_cmai_gap_diagnostic);
    var selectedCompositeGap = finiteNumber(meta.selected_composite_cmai_gap);
    var sourceLabel = SOURCE_LABELS[meta.source] || meta.source;

    $('review-source-title').textContent = meta.selected_label + ' · ' + meta.source;
    $('review-source-body').textContent =
      'Source code ' + meta.source + '. Match ' + meta.match_group + ' · ' + meta.bec_zone +
      ' · TSA ' + meta.tsa + ' · tile ' + meta.tile +
      '. Selection stage ' + String(meta.selection_stage || '—').replace(/\|/g, ' · ').replace(/_/g, ' ') +
      '; fallback ' + (meta.selection_fallback || 'none') +
      '; candidates ' + fmt(meta.candidate_count, 0) +
      '; runner-up ' + (meta.runner_up_source || 'none') +
      '. Mature ' + passText(meta.mature_pass) + ' at |log| ' + fmt(meta.mature_raw_abs_log, 3) +
      '; late ' + passText(meta.late_pass) + ' at |log| ' + fmt(meta.late_shape_abs_log, 3) +
      '; pass_all3 ' + fmtBool(meta.pass_all3) +
      '; strict ' + fmtBool(meta.pass_all3_strict) + '.';
    $('review-source-reason').textContent = meta.reason || 'No selection reason recorded.';

    var flagHtml = '';
    var flagList = meta.flag_list && meta.flag_list.length ? meta.flag_list : ['none'];
    flagList.forEach(function (flag) {
      var className = 'review-flag';
      if (flag === 'none') className += ' is-empty';
      else if (flag === 'cmai_gap' || flag === 'infeasible') className += ' is-gap';
      flagHtml += '<span class="' + className + '">' + esc(flag) + '</span>';
    });
    $('review-flags').innerHTML = flagHtml;

    var gapTitle;
    if (scored) {
      gapTitle = gap !== null && gap > 0 ? 'Fitted CMAI gap ' + fmtAge(gap) : 'No fitted CMAI gap';
    } else {
      gapTitle = compositeGap !== null
        ? 'Composite gap ' + fmtAge(compositeGap) + ' (diagnostic)'
        : 'No composite gap';
    }
    $('review-gap-title').textContent = gapTitle;
    $('review-gap-body').textContent = scored
      ? 'Selected-SI target ' + fmtAge(meta.target_age) + '; selected CMAI ' +
        fmtAge(meta.cmai_age) + '; error ' + fmtAge(meta.cmai_error_target) +
        '. This is a fitted review curve; pass_all3 ' + fmtBool(meta.pass_all3) +
        ', strict ' + fmtBool(meta.pass_all3_strict) + '.'
      : 'Composite CMAI ' + fmtAge(meta.composite_cmai_age) + ' at ' + fmtCmai(meta.cmai) +
        '; selected CMAI ' + fmtAge(meta.cmai_age) + '; diagnostic gap ' +
        fmtAge(meta.composite_cmai_gap_diagnostic) +
        (selectedCompositeGap === null ? '' : '; selected composite gap ' + fmtAge(selectedCompositeGap)) +
        '. Donor/observed curves stay raw RSYC; the composite gap is a data-specificity limit, not scored.';
    $('review-binding').textContent = meta.binding_issue
      ? 'Binding issue: ' + meta.binding_issue
      : 'Binding issue: none reported.';

    if (liveCurve) {
      var liveLabel = liveCurve.evidence_grade || liveCurve.tier || 'live BC v4.21';
      $('review-status').textContent =
        EXPECTED_CURVES + ' v3.2 hybrid curves · selected UID ' + meta.uid + ' · ' + meta.source +
        ' · ' + liveLabel + ' live comparison' +
        (state.pspByTile ? ' · PSP ' + pspPointsFor(meta).length + ' points in tile ' + meta.tile
          : (state.pspError ? ' · PSP unavailable' : ' · PSP loading'));
    }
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
    var emitted = finiteNumber(meta.cmai_age);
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
    if (emitted !== null && Math.abs(emitted - (target === null ? -1 : target)) > 0.5) {
      marks.push({
        xAxis: emitted,
        lineStyle: { color: '#a94f31', type: 'dotted', width: 1.1, opacity: 0.85 },
        label: {
          show: true,
          position: 'insideStartTop',
          formatter: 'v3.2 CMAI ' + fmt(emitted, 0) + ' y',
          color: '#7e3823',
          fontFamily: 'IBM Plex Mono, monospace',
          fontSize: 9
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

  function renderChart(meta, liveCurve) {
    var chartEl = $('review-chart');
    if (!window.echarts) {
      throw new Error('ECharts failed to load. Check vendor/echarts.min.js.');
    }
    var v32 = state.review.curves[String(meta.uid)];
    var raw = liveCurve && Array.isArray(liveCurve.raw) ? liveCurve.raw : [];
    var live = liveCurve && Array.isArray(liveCurve.v2_potential) ? liveCurve.v2_potential : [];
    var psp = state.showPsp ? pspPointsFor(meta) : [];
    var series = [];

    if (state.showV32) {
      var v32Series = chartLineSeries('BC v3.2 hybrid curve', v32, '#a94f31', 3, 'solid', 8);
      var marks = chartMarkLines(meta);
      if (marks.length) {
        v32Series.markLine = {
          silent: true,
          symbol: 'none',
          animation: false,
          data: marks
        };
      }
      series.push(v32Series);
    }
    if (state.showRaw && raw.length) {
      series.push(chartLineSeries('Raw RSYC', raw, '#7d837c', 1.7, 'dashed', 4));
    }
    if (state.showLive && live.length) {
      series.push(chartLineSeries('Live BC v4.21 (v2 potential)', live, '#2f6fb0', 2.2, 'dotted', 6));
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
    if (state.showV32) maxima = maxima.concat(v32.map(Number));
    if (state.showRaw) maxima = maxima.concat(raw.map(Number));
    if (state.showLive && state.includeLiveScale) maxima = maxima.concat(live.map(Number));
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
    var livePeak = live.length ? Math.max.apply(null, live.map(Number)) : 0;
    var warning = $('review-scale-warning');
    var liveOffScale = state.showLive && !state.includeLiveScale && livePeak > yMax;
    warning.hidden = !liveOffScale;
    if (liveOffScale) {
      warning.textContent = 'Live BC v4.21 is off-scale (peak ' + fmt(livePeak, 1) +
        ' m³/ha vs axis ' + fmt(yMax, 0) + '). Check “Include live in scale” to fit it.';
    }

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
      $('review-source-body').textContent = 'Choose another match class, source or species.';
      $('review-source-reason').textContent = '—';
      $('review-flags').innerHTML = '';
      $('review-gap-title').textContent = '—';
      $('review-gap-body').textContent = '—';
      $('review-binding').textContent = '—';
      return;
    }
    var meta = metaFor(uid);
    var liveCurve = state.live.curves[String(uid)];
    writeUidToQuery(uid);
    renderMeta(meta, liveCurve);
    renderText(meta, liveCurve);
    renderChart(meta, liveCurve);
  }

  function renderSummary() {
    var summary = state.review.summary || {};
    var sourceCounts = summary.source_counts || {};
    var groups = summary.match_group_counts || {};
    var files = summary.source_files || {};
    var counts = [
      ['v3.2 hybrid curves', EXPECTED_CURVES],
      ['UIDs', Object.keys(state.review.meta).length],
      ['200-point curves', '485 / 485'],
      ['Sources', Object.keys(sourceCounts).length],
      ['Match classes', Object.keys(groups).length],
      ['Current v3', sourceCounts.v3_current || 0],
      ['v3.1 same-stratum A', sourceCounts.v31_si || 0],
      ['v3.1 same-zone pool A', sourceCounts.v31_si_pool || 0],
      ['v3.1 raw CMAI gap', sourceCounts.v31_observed_cmai_gap || 0],
      ['v3.1 raw donor', sourceCounts.v31_observed_donor || 0],
      ['Observed raw', sourceCounts.observed_raw || 0],
      ['Pass all3 / strict', (summary.pass_all3 || 0) + ' / ' + (summary.pass_all3_strict || 0)],
      ['Live BC v4.21', state.live ? state.live.count : '—']
    ];
    $('review-counts').innerHTML = counts.map(function (pair) {
      return '<div class="review-count"><span>' + esc(pair[0]) + '</span><strong>' + esc(pair[1]) + '</strong></div>';
    }).join('');

    var fileBits = [];
    if (files.curves) fileBits.push('curves ' + shortHash(files.curves.sha256));
    if (files.metrics) fileBits.push('metrics ' + shortHash(files.metrics.sha256));
    if (files.verdict) fileBits.push('verdict ' + shortHash(files.verdict.sha256));
    $('review-source-line').textContent =
      'Source tmp/bc_all/v3/v32_hybrid · verification 485 UIDs / 485 curves / 200 points each' +
      ' · pass all3 ' + (summary.pass_all3 || 0) + ' / strict ' + (summary.pass_all3_strict || 0) +
      ' · core 274 ' + (summary.core_274 || 0) +
      ' · clean-core degraded ' + (summary.clean_core_degraded || 0) +
      ' · hysteresis kept v3 ' + (summary.hysteresis_kept_v3 || 0) +
      (fileBits.length ? ' · ' + fileBits.join(' · ') : '') + '.';
    $('review-source').textContent = EXPECTED_CURVES +
      ' curves · v3.2 hybrid build · raw/live comparison from v2_bc.json';
  }

  function bindControls() {
    $('review-match').addEventListener('change', function (event) {
      state.match = event.target.value;
      populateCurveOptions();
      render();
    });
    $('review-source-filter').addEventListener('change', function (event) {
      state.source = event.target.value;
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
    $('review-show-v32').addEventListener('change', function (event) {
      state.showV32 = event.target.checked;
      render();
    });
    $('review-show-raw').addEventListener('change', function (event) {
      state.showRaw = event.target.checked;
      render();
    });
    $('review-show-live').addEventListener('change', function (event) {
      state.showLive = event.target.checked;
      render();
    });
    $('review-show-psp').addEventListener('change', function (event) {
      state.showPsp = event.target.checked;
      if (state.showPsp && !state.pspByTile && !state.pspError && !state.pspLoading) loadPsp();
      render();
    });
    $('review-scale-live').addEventListener('change', function (event) {
      state.includeLiveScale = event.target.checked;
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
    errorEl.textContent = 'BC v3.2 hybrid review failed its data guard: ' + message;
    $('review-loading').hidden = true;
    $('review-status').textContent = 'Review data failed to load.';
    $('review-source').textContent = 'Review data failed to load.';
  }

  async function init() {
    try {
      var payloads = await Promise.all([loadJSON(REVIEW_PATH), loadJSON(LIVE_PATH)]);
      var review = payloads[0];
      var live = payloads[1];
      validateReview(review);
      validateLive(live, review);
      state.review = review;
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
