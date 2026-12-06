(function () {
  'use strict';

  var DATA_PATH = 'public/data/yield_curves/v310_delivery_bc.json';
  var EXPECTED_CURVES = 485;
  var POINTS_PER_CURVE = 200;
  var AGE_MIN = 1;
  var AGE_MAX = 200;
  var DEFAULT_UID = 772;
  var TABLE_LABELS = {
    low: 'Ratio < 0.5',
    mature: 'Mature Δ > 0.10',
    both: 'Both flags'
  };
  var TABLE_NOTES = {
    low: 'Candidate CMAI value below 0.5 × VDYP CMAI value. These are descriptive flags, not pass/fail gates.',
    mature: 'Candidate minus raw mature PSP shape error above 0.10. Descriptive only; mature Δ > 0.10 is not a rejection gate.',
    both: 'Rows carrying both the low-ratio flag and the mature-delta warning.'
  };
  var COLORS = {
    normal: '#4f7d80',
    low: '#a94f31',
    mature: '#d98a2b',
    both: '#7c5a68',
    selected: '#081712'
  };

  var state = {
    data: null,
    metaByUid: null,
    uids: [],
    filtered: [],
    uid: null,
    filter: 'all',
    table: 'low',
    curveChart: null,
    scatterChart: null
  };

  function $(id) {
    return document.getElementById(id);
  }

  function requireTrue(condition, message) {
    if (!condition) throw new Error(message);
  }

  function esc(value) {
    return String(value === null || value === undefined ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function finite(value) {
    var number = Number(value);
    return Number.isFinite(number) ? number : null;
  }

  function fmt(value, digits, fallback) {
    var number = finite(value);
    if (number === null) return fallback === undefined ? '—' : fallback;
    return number.toLocaleString('en-CA', {
      minimumFractionDigits: digits,
      maximumFractionDigits: digits
    });
  }

  function fmtInt(value) {
    var number = finite(value);
    return number === null ? '—' : Math.round(number).toLocaleString('en-CA');
  }

  function fmtVolume(value) {
    var number = finite(value);
    return number === null ? '—' : fmt(number, 1) + ' m³/ha';
  }

  function fmtAge(value) {
    var number = finite(value);
    return number === null ? '—' : fmt(number, 0) + ' yr';
  }

  function fmtRatio(value) {
    var number = finite(value);
    return number === null ? '—' : fmt(number, 3);
  }

  function fmtDelta(value) {
    var number = finite(value);
    return number === null ? '—' : (number >= 0 ? '+' : '') + fmt(number, 3);
  }

  async function loadJSON(path) {
    var response = await fetch(path, { cache: 'no-store' });
    if (!response.ok) {
      throw new Error('Could not load ' + path + ' (HTTP ' + response.status + ').');
    }
    return response.json();
  }

  function validate(payload) {
    requireTrue(payload && typeof payload === 'object', 'The new 485-curve BC layer payload is missing.');
    requireTrue(payload.curve_count === EXPECTED_CURVES,
      'The new 485-curve BC layer must contain 485 curves, found ' + payload.curve_count + '.');
    requireTrue(Array.isArray(payload.ages) && payload.ages[0] === AGE_MIN && payload.ages[1] === AGE_MAX,
      'The new 485-curve BC layer age span must be 1–200.');
    requireTrue(payload.curves && typeof payload.curves === 'object',
      'The new 485-curve BC layer curves are missing.');
    requireTrue(payload.meta && typeof payload.meta === 'object',
      'The new 485-curve BC layer metadata is missing.');
    var uids = Object.keys(payload.curves);
    requireTrue(uids.length === EXPECTED_CURVES,
      'The new 485-curve BC layer curve object must contain 485 entries.');
    requireTrue(Object.keys(payload.meta).length === EXPECTED_CURVES,
      'The new 485-curve BC layer metadata must contain 485 entries.');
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
      ['cmai_age', 'cmai_value', 'cmai_ratio', 'mature_delta', 'late_delta'].forEach(function (field) {
        requireTrue(Number.isFinite(Number(meta[field])),
          'Curve ' + uid + ' is missing ' + field + '.');
      });
    });
    requireTrue(payload.summary && payload.summary.n_low_cmai_ratio === 35,
      'The new 485-curve BC layer low-ratio count must be 35.');
    requireTrue(payload.summary.n_mature_delta_gt_0_10 === 208,
      'The new 485-curve BC layer mature-delta count must be 208.');
    requireTrue(Array.isArray(payload.summary.low_cmai_ratio_uids)
      && payload.summary.low_cmai_ratio_uids.length === 35,
      'The new 485-curve BC layer low-ratio UID list must be 35.');
    requireTrue(Array.isArray(payload.summary.mature_delta_gt_0_10_uids)
      && payload.summary.mature_delta_gt_0_10_uids.length === 208,
      'The new 485-curve BC layer mature-delta UID list must be 208.');
  }

  function flagColor(meta) {
    var low = Boolean(meta.low_cmai_ratio);
    var mature = Boolean(meta.mature_delta_gt_0_10);
    if (low && mature) return COLORS.both;
    if (low) return COLORS.low;
    if (mature) return COLORS.mature;
    return COLORS.normal;
  }

  function flagLabel(meta) {
    var flags = [];
    if (meta.low_cmai_ratio) flags.push('low ratio');
    if (meta.mature_delta_gt_0_10) flags.push('mature Δ');
    if (Number(meta.late_delta) > 0.10) flags.push('late Δ');
    return flags.length ? flags.join(' · ') : 'none';
  }

  function populateUidSelect() {
    var select = $('v310-uid');
    select.innerHTML = '';
    state.filtered.forEach(function (uid) {
      var option = document.createElement('option');
      option.value = String(uid);
      option.textContent = String(uid);
      select.appendChild(option);
    });
    select.value = String(state.uid);
  }

  function filteredUids(filter) {
    if (filter === 'all') return state.uids.slice();
    if (filter === 'low') return state.uids.filter(function (uid) {
      return Boolean(state.metaByUid[uid].low_cmai_ratio);
    });
    if (filter === 'mature') return state.uids.filter(function (uid) {
      return Boolean(state.metaByUid[uid].mature_delta_gt_0_10);
    });
    return state.uids.filter(function (uid) {
      var meta = state.metaByUid[uid];
      return Boolean(meta.low_cmai_ratio) && Boolean(meta.mature_delta_gt_0_10);
    });
  }

  function ensureUidVisible() {
    if (!state.filtered.length) return;
    if (state.filtered.indexOf(state.uid) === -1) {
      state.uid = state.filtered[0];
    }
  }

  function applyFilter(filter) {
    state.filter = filter;
    state.filtered = filteredUids(filter);
    ensureUidVisible();
    populateUidSelect();
    renderSelected();
    renderScatter();
    renderTable();
  }

  function setUid(uid) {
    state.uid = Number(uid);
    if (state.filtered.indexOf(state.uid) === -1) {
      state.filtered = state.uids.slice();
      state.filter = 'all';
      $('v310-filter').value = 'all';
      populateUidSelect();
    }
    $('v310-uid').value = String(state.uid);
    if (window.history && window.history.replaceState) {
      window.history.replaceState(null, '', '#uid=' + state.uid);
    }
    renderSelected();
    renderScatter();
    renderTable();
  }

  function renderSelected() {
    var meta = state.metaByUid[state.uid];
    if (!meta) return;
    var title = $('v310-selected-title');
    title.textContent = 'UID ' + state.uid + ' · ' + meta.species + ' · ' + meta.bec;

    var cells = [
      ['CMAI value', fmt(meta.cmai_value, 3) + ' m³/ha/yr'],
      ['CMAI age', fmtAge(meta.cmai_age)],
      ['Candidate / VDYP', fmtRatio(meta.cmai_ratio)],
      ['Mature Δ', fmtDelta(meta.mature_delta)],
      ['Late Δ', fmtDelta(meta.late_delta)],
      ['J / s', fmtInt(meta.J) + ' yr / ' + fmt(meta.s, 2)],
      ['Inflections / peaks', fmtInt(meta.total_infl) + ' / ' + fmtInt(meta.volume_peaks)],
      ['Raw backend', meta.raw_backend_exact ? 'exact for age ≥ J' : 'not exact']
    ];
    $('v310-meta-grid').innerHTML = cells.map(function (cell) {
      return '<div class="v310-meta-cell"><span>' + esc(cell[0]) + '</span><strong>' + esc(cell[1]) + '</strong></div>';
    }).join('');

    var chips = [];
    if (meta.low_cmai_ratio) chips.push(['low ratio &lt; 0.5', 'is-danger']);
    if (meta.mature_delta_gt_0_10) chips.push(['mature Δ &gt; 0.10', 'is-danger']);
    if (Number(meta.late_delta) > 0.10) chips.push(['late Δ &gt; 0.10', '']);
    if (!chips.length) chips.push(['no flags', 'is-clear']);
    $('v310-chips').innerHTML = chips.map(function (chip) {
      return '<span class="v310-chip ' + chip[1] + '">' + chip[0] + '</span>';
    }).join('');

    renderCurve();
  }

  function renderCurve() {
    var meta = state.metaByUid[state.uid];
    if (!meta || typeof echarts === 'undefined') return;
    var curve = state.data.curves[String(state.uid)];
    var ages = [];
    var volume = [];
    var mai = [];
    for (var age = AGE_MIN; age <= AGE_MAX; age += 1) {
      ages.push(age);
      var value = Number(curve[age - 1]);
      volume.push(value);
      mai.push(value / age);
    }
    if (!state.curveChart) {
      state.curveChart = echarts.init($('v310-curve-chart'));
    }
    state.curveChart.setOption({
      animationDuration: 420,
      color: [COLORS.normal, COLORS.low],
      grid: { left: 56, right: 58, top: 38, bottom: 42 },
      legend: {
        top: 2,
        left: 4,
        textStyle: { fontFamily: 'IBM Plex Mono', fontSize: 10, color: '#435347' }
      },
      tooltip: {
        trigger: 'axis',
        backgroundColor: '#081712',
        borderColor: '#2c5746',
        textStyle: { color: '#f3ead7', fontFamily: 'IBM Plex Mono', fontSize: 11 },
        formatter: function (items) {
          var lines = ['Age ' + items[0].axisValue + ' yr'];
          items.forEach(function (item) {
            var suffix = item.seriesName === 'Volume' ? ' m³/ha' : ' m³/ha/yr';
            lines.push(item.marker + item.seriesName + ': ' + fmt(item.value, 1) + suffix);
          });
          return lines.join('<br>');
        }
      },
      xAxis: {
        type: 'category',
        name: 'Age (yr)',
        nameLocation: 'middle',
        nameGap: 26,
        data: ages,
        axisLabel: { fontFamily: 'IBM Plex Mono', fontSize: 10, color: '#6c786c' },
        axisLine: { lineStyle: { color: '#b8a57e' } },
        splitLine: { show: false }
      },
      yAxis: [
        {
          type: 'value',
          name: 'Volume m³/ha',
          nameTextStyle: { fontFamily: 'IBM Plex Mono', fontSize: 10, color: '#6c786c' },
          axisLabel: { fontFamily: 'IBM Plex Mono', fontSize: 10, color: '#6c786c' },
          splitLine: { lineStyle: { color: 'rgba(184,165,126,0.28)' } }
        },
        {
          type: 'value',
          name: 'MAI m³/ha/yr',
          nameTextStyle: { fontFamily: 'IBM Plex Mono', fontSize: 10, color: '#6c786c' },
          axisLabel: { fontFamily: 'IBM Plex Mono', fontSize: 10, color: '#6c786c' },
          splitLine: { show: false }
        }
      ],
      series: [
        {
          name: 'Volume',
          type: 'line',
          yAxisIndex: 0,
          data: volume,
          symbol: 'none',
          lineStyle: { width: 2.2, color: COLORS.normal },
          areaStyle: { color: 'rgba(79,125,128,0.08)' }
        },
        {
          name: 'MAI',
          type: 'line',
          yAxisIndex: 1,
          data: mai,
          symbol: 'none',
          lineStyle: { width: 1.8, color: COLORS.low },
          markLine: {
            symbol: 'diamond',
            symbolSize: 9,
            lineStyle: { color: COLORS.low, type: 'dashed', width: 1.2 },
            label: {
              formatter: 'CMAI ' + meta.cmai_age + ' yr',
              fontFamily: 'IBM Plex Mono',
              fontSize: 10,
              color: COLORS.low,
              position: 'insideEndTop'
            },
            data: [{ xAxis: String(meta.cmai_age) }]
          }
        }
      ]
    }, true);
  }

  function renderScatter() {
    if (!state.data || typeof echarts === 'undefined') return;
    var points = state.uids.map(function (uid) {
      var meta = state.metaByUid[uid];
      var selected = uid === state.uid;
      return {
        uid: uid,
        value: [Number(meta.cmai_age), Number(meta.cmai_ratio)],
        itemStyle: {
          color: selected ? COLORS.selected : flagColor(meta),
          borderColor: selected ? '#f2b45c' : 'rgba(255,253,247,0.72)',
          borderWidth: selected ? 2 : 0.7,
          opacity: selected ? 1 : 0.72
        },
        symbolSize: selected ? 12 : 6
      };
    });
    if (!state.scatterChart) {
      state.scatterChart = echarts.init($('v310-scatter-chart'));
    }
    state.scatterChart.setOption({
      animationDuration: 420,
      grid: { left: 56, right: 22, top: 30, bottom: 46 },
      tooltip: {
        trigger: 'item',
        backgroundColor: '#081712',
        borderColor: '#2c5746',
        textStyle: { color: '#f3ead7', fontFamily: 'IBM Plex Mono', fontSize: 11 },
        formatter: function (item) {
          var uid = item.data.uid;
          var meta = state.metaByUid[uid];
          return [
            '<b>UID ' + uid + '</b>',
            esc(meta.species) + ' · ' + esc(meta.bec),
            'CMAI age: ' + fmtAge(meta.cmai_age),
            'CMAI ratio: ' + fmtRatio(meta.cmai_ratio),
            'Mature Δ: ' + fmtDelta(meta.mature_delta),
            'Flags: ' + esc(flagLabel(meta))
          ].join('<br>');
        }
      },
      xAxis: {
        type: 'value',
        name: 'CMAI age (yr)',
        nameLocation: 'middle',
        nameGap: 28,
        min: 60,
        max: 170,
        axisLabel: { fontFamily: 'IBM Plex Mono', fontSize: 10, color: '#6c786c' },
        splitLine: { lineStyle: { color: 'rgba(184,165,126,0.28)' } }
      },
      yAxis: {
        type: 'value',
        name: 'Candidate / VDYP',
        nameTextStyle: { fontFamily: 'IBM Plex Mono', fontSize: 10, color: '#6c786c' },
        axisLabel: { fontFamily: 'IBM Plex Mono', fontSize: 10, color: '#6c786c' },
        splitLine: { lineStyle: { color: 'rgba(184,165,126,0.28)' } }
      },
      series: [{
        type: 'scatter',
        data: points,
        emphasis: { scale: 1.4 },
        markLine: {
          silent: true,
          symbol: 'none',
          lineStyle: { color: '#a94f31', type: 'dashed', width: 1 },
          label: {
            formatter: 'ratio 0.5',
            fontFamily: 'IBM Plex Mono',
            fontSize: 9,
            color: '#7e3823',
            position: 'insideEndTop'
          },
          data: [{ yAxis: 0.5 }]
        }
      }]
    }, true);
    state.scatterChart.off('click');
    state.scatterChart.on('click', function (params) {
      if (params && params.data && params.data.uid) setUid(params.data.uid);
    });
  }

  function tableUids(mode) {
    var summary = state.data.summary;
    var uids;
    if (mode === 'low') uids = summary.low_cmai_ratio_uids.slice();
    else if (mode === 'mature') uids = summary.mature_delta_gt_0_10_uids.slice();
    else uids = summary.both_flags_uids.slice();

    if (mode === 'mature') {
      uids.sort(function (a, b) {
        return Number(state.metaByUid[b].mature_delta) - Number(state.metaByUid[a].mature_delta);
      });
    } else {
      uids.sort(function (a, b) {
        return Number(state.metaByUid[a].cmai_ratio) - Number(state.metaByUid[b].cmai_ratio);
      });
    }
    return uids;
  }

  function renderTable() {
    var mode = state.table;
    var uids = tableUids(mode);
    $('v310-table-title').textContent = TABLE_LABELS[mode] + ' · ' + uids.length;
    $('v310-table-note').textContent = TABLE_NOTES[mode];
    document.querySelectorAll('[data-v310-table]').forEach(function (button) {
      button.classList.toggle('is-active', button.getAttribute('data-v310-table') === mode);
    });

    if (!uids.length) {
      $('v310-table-body').innerHTML = '<tr><td colspan="8" class="v310-empty">No rows.</td></tr>';
      return;
    }
    $('v310-table-body').innerHTML = uids.map(function (uid) {
      var meta = state.metaByUid[uid];
      var selected = uid === state.uid ? ' class="is-selected"' : '';
      return '<tr data-uid="' + uid + '"' + selected + '>' +
        '<td class="num">' + uid + '</td>' +
        '<td>' + esc(meta.species) + '</td>' +
        '<td>' + esc(meta.bec) + '</td>' +
        '<td class="num">' + fmtInt(meta.cmai_age) + '</td>' +
        '<td class="num">' + fmt(meta.cmai_value, 3) + '</td>' +
        '<td class="num">' + fmtRatio(meta.cmai_ratio) + '</td>' +
        '<td class="num">' + fmtDelta(meta.mature_delta) + '</td>' +
        '<td class="flag">' + esc(flagLabel(meta)) + '</td>' +
        '</tr>';
    }).join('');

    $('v310-table-body').querySelectorAll('tr[data-uid]').forEach(function (row) {
      row.addEventListener('click', function () {
        setUid(Number(row.getAttribute('data-uid')));
      });
    });
  }

  function setCounts() {
    var summary = state.data.summary;
    $('v310-low-count').textContent = fmtInt(summary.n_low_cmai_ratio);
    $('v310-mature-count').textContent = fmtInt(summary.n_mature_delta_gt_0_10);
    $('v310-both-count').textContent = fmtInt(summary.n_both_flags);
    $('v310-tab-low').textContent = fmtInt(summary.n_low_cmai_ratio);
    $('v310-tab-mature').textContent = fmtInt(summary.n_mature_delta_gt_0_10);
    $('v310-tab-both').textContent = fmtInt(summary.n_both_flags);
    $('v310-status').innerHTML = '<strong>485 curves loaded.</strong> ' +
      fmtInt(summary.n_raw_backend_exact) + ' raw-backend exact · ' +
      fmtInt(summary.n_low_cmai_ratio) + ' low ratio · ' +
      fmtInt(summary.n_mature_delta_gt_0_10) + ' mature Δ &gt; 0.10';
  }

  function bindControls() {
    $('v310-uid').addEventListener('change', function (event) {
      setUid(Number(event.target.value));
    });
    $('v310-filter').addEventListener('change', function (event) {
      applyFilter(event.target.value);
    });
    $('v310-prev').addEventListener('click', function () {
      var index = state.filtered.indexOf(state.uid);
      if (index > 0) setUid(state.filtered[index - 1]);
    });
    $('v310-next').addEventListener('click', function () {
      var index = state.filtered.indexOf(state.uid);
      if (index >= 0 && index < state.filtered.length - 1) setUid(state.filtered[index + 1]);
    });
    document.querySelectorAll('[data-v310-table]').forEach(function (button) {
      button.addEventListener('click', function () {
        state.table = button.getAttribute('data-v310-table');
        renderTable();
      });
    });
    window.addEventListener('resize', function () {
      if (state.curveChart) state.curveChart.resize();
      if (state.scatterChart) state.scatterChart.resize();
    });
  }

  function initialUid() {
    var match = window.location.hash.match(/uid=(\d+)/);
    if (match && state.metaByUid[Number(match[1])]) return Number(match[1]);
    if (state.metaByUid[DEFAULT_UID]) return DEFAULT_UID;
    return state.uids[0];
  }

  async function init() {
    var errorBox = $('v310-error');
    try {
      var payload = await loadJSON(DATA_PATH);
      validate(payload);
      state.data = payload;
      state.metaByUid = payload.meta;
      state.uids = Object.keys(payload.curves).map(Number).sort(function (a, b) { return a - b; });
      state.uid = initialUid();
      state.filtered = state.uids.slice();
      setCounts();
      populateUidSelect();
      bindControls();
      renderSelected();
      renderScatter();
      renderTable();
    } catch (error) {
      errorBox.hidden = false;
      errorBox.textContent = 'The new 485-curve BC layer page failed to load: ' + error.message;
      $('v310-status').textContent = 'The 485-curve BC layer is unavailable.';
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
