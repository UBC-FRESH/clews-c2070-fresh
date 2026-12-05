(function () {
  'use strict';

  var BUILD = 'final-20261205b';
  var DATA_PATH = 'public/data/yield_curves/final_bc_layer.json?v=rysc-20261205';
  var EXPECTED_KEYS = 1647;
  var CURVE_POINTS = 200;
  var AGE_MIN = 1;
  var AGE_MAX = 200;
  var SOURCE_ORDER = [
    'tile_exact',
    'cross_tile_exact',
    'cross_tile_group',
    'no_rysc_source'
  ];
  var COLORS = {
    curve: '#1b4033',
    curveFillTop: 'rgba(79, 125, 128, 0.28)',
    curveFillBottom: 'rgba(79, 125, 128, 0.015)',
    cmai: '#a94f31',
    vri: '#d98a2b',
    axis: '#6c786c',
    grid: 'rgba(184, 165, 126, 0.38)'
  };

  var state = {
    data: null,
    byKey: Object.create(null),
    chart: null,
    current: null
  };

  function $(id) {
    return document.getElementById(id);
  }

  function finite(value) {
    if (value === null || value === undefined || value === '') return null;
    var number = Number(value);
    return Number.isFinite(number) ? number : null;
  }

  function format(value, digits) {
    var number = finite(value);
    if (number === null) return '—';
    return number.toLocaleString('en-CA', {
      minimumFractionDigits: digits,
      maximumFractionDigits: digits
    });
  }

  function formatInt(value) {
    var number = finite(value);
    return number === null ? '—' : Math.round(number).toLocaleString('en-CA');
  }

  function formatArea(value) {
    var number = finite(value);
    if (number === null) return '—';
    var digits = number < 1000 ? 1 : 0;
    return number.toLocaleString('en-CA', {
      minimumFractionDigits: digits,
      maximumFractionDigits: digits
    });
  }

  function clamp(value, low, high) {
    return Math.min(high, Math.max(low, value));
  }

  function setText(id, text) {
    var node = $(id);
    if (node) node.textContent = text;
  }

  function optionText(key) {
    return key.source_label + ' · ' + key.tile + ' ' + key.bec + ' ' + key.species
      + ' · ' + formatArea(key.area_ha) + ' ha';
  }

  function sourceLabels() {
    var present = Object.create(null);
    state.data.keys.forEach(function (key) { present[key.source_label] = true; });
    var labels = SOURCE_ORDER.filter(function (label) { return present[label]; });
    Object.keys(present).sort().forEach(function (label) {
      if (labels.indexOf(label) === -1) labels.push(label);
    });
    return labels;
  }

  function populateSourceFilter() {
    var select = $('final-source-filter');
    if (!select) return;
    var all = document.createElement('option');
    all.value = 'all';
    all.textContent = 'All source labels';
    select.appendChild(all);
    sourceLabels().forEach(function (label) {
      var option = document.createElement('option');
      option.value = label;
      option.textContent = label;
      select.appendChild(option);
    });
    select.value = 'all';
  }

  function populateKeys(label) {
    var select = $('final-key');
    if (!select) return;
    var keys = label === 'all'
      ? state.data.keys
      : state.data.keys.filter(function (key) { return key.source_label === label; });
    var fragment = document.createDocumentFragment();
    keys.forEach(function (key) {
      var option = document.createElement('option');
      option.value = key.key;
      option.textContent = optionText(key);
      fragment.appendChild(option);
    });
    select.innerHTML = '';
    select.appendChild(fragment);
    select.selectedIndex = keys.length ? 0 : -1;
    var count = $('final-key-count');
    if (count) count.textContent = formatInt(keys.length) + (keys.length === 1 ? ' key' : ' keys');
    updateFromSelection();
  }

  function selectedKey() {
    var select = $('final-key');
    if (!select || select.selectedIndex < 0) return null;
    return state.byKey[select.value] || null;
  }

  function updateFromSelection() {
    var key = selectedKey();
    if (!key) return;
    state.current = key;
    updateMetadata(key);
    updateChart(key);
  }

  function updateMetadata(key) {
    var curve = state.data.curves[key.curve_id];
    var panel = $('final-meta');
    setText('final-meta-source', key.source_label);
    setText('final-meta-key', key.key);
    setText('final-meta-area', formatArea(key.area_ha) + ' ha');
    setText('final-meta-polygons', formatInt(key.polygons) + ' polygons');
    setText('final-meta-cmai-age', formatInt(key.cmai_age) + ' yr');
    setText('final-meta-cmai-value', format(curve && curve.cmai_value, 2) + ' m³/ha/yr');
    setText('final-meta-vri-age', format(key.vri_age_mean, 1) + ' yr');
    setText('final-meta-vri-volume', format(key.vri_volume_m3ha, 1) + ' m³/ha');
    setText('final-meta-curve-at-vri', format(key.curve_volume_at_vri_age_m3ha, 1) + ' m³/ha');
    setText('final-meta-ratio', key.ratio === null || key.ratio === undefined ? '—' : format(key.ratio, 2));

    var fill = $('final-ratio-fill');
    var ratio = finite(key.ratio);
    if (fill) {
      fill.style.width = (ratio === null ? 0 : clamp(ratio / 2, 0, 1) * 100) + '%';
      fill.setAttribute('data-state', ratio === null ? 'missing' : (ratio < 0.75 ? 'below' : (ratio > 1.25 ? 'above' : 'near')));
    }

    var caption = $('final-chart-caption');
    if (caption) {
      caption.textContent = key.source_label + ' · ' + key.tile + ' ' + key.bec + ' ' + key.species
        + ' · curve ' + key.curve_id;
    }

    if (panel) {
      panel.classList.remove('is-updating');
      void panel.offsetWidth;
      panel.classList.add('is-updating');
    }
  }

  function markLine(age, color, width, label, position, offset) {
    return {
      xAxis: age,
      lineStyle: { color: color, type: 'dashed', width: width },
      label: {
        formatter: label,
        position: position,
        offset: offset,
        color: color,
        fontFamily: 'IBM Plex Mono, monospace',
        fontSize: 10,
        backgroundColor: 'rgba(251, 246, 233, 0.92)',
        padding: [2, 4]
      }
    };
  }

  function updateChart(key) {
    var container = $('final-curve-chart');
    if (!container) return;
    if (!container.hasAttribute('data-build')) container.setAttribute('data-build', BUILD);
    if (typeof window.echarts === 'undefined') {
      container.textContent = 'Chart library did not load.';
      return;
    }
    if (!state.chart) {
      state.chart = window.echarts.init(container, null, { renderer: 'canvas' });
    }

    var curve = state.data.curves[key.curve_id];
    if (!curve || !Array.isArray(curve.chosen)) {
      if (state.chart) state.chart.clear();
      container.setAttribute('data-ready', 'true');
      container.removeAttribute('data-error');
      return;
    }
    var chosen = curve.chosen;
    var cmaiAge = clamp(finite(key.cmai_age) === null ? AGE_MIN : key.cmai_age, AGE_MIN, AGE_MAX);
    var vriAgeExact = finite(key.vri_age_mean);
    var vriAge = clamp(vriAgeExact === null ? AGE_MIN : vriAgeExact, AGE_MIN, AGE_MAX);
    var maxVolume = 0;
    chosen.forEach(function (value) {
      var number = finite(value);
      if (number !== null && number > maxVolume) maxVolume = number;
    });
    var audio = $('final-chart-caption');
    if (audio) {
      var suffix = vriAgeExact !== null && (vriAgeExact < AGE_MIN || vriAgeExact > AGE_MAX)
        ? ' · VRI marker held at age ' + (vriAgeExact > AGE_MAX ? AGE_MAX : AGE_MIN)
        : '';
      audio.textContent = key.source_label + ' · ' + key.tile + ' ' + key.bec + ' ' + key.species
        + ' · curve ' + key.curve_id + suffix;
    }

    var option = {
      animationDuration: 520,
      animationDurationUpdate: 420,
      animationEasing: 'cubicOut',
      animationEasingUpdate: 'cubicOut',
      grid: { left: 58, right: 30, top: 38, bottom: 48 },
      tooltip: {
        trigger: 'axis',
        backgroundColor: 'rgba(251, 246, 233, 0.97)',
        borderColor: '#b8a57e',
        borderWidth: 1,
        textStyle: { color: '#17251d', fontFamily: 'IBM Plex Sans, sans-serif', fontSize: 12 },
        formatter: function (params) {
          var point = params && params[0];
          if (!point || !Array.isArray(point.value)) return '';
          var age = point.value[0];
          var volume = point.value[1];
          return 'Age ' + format(age, 0) + ' yr<br>'
            + '<strong>' + format(volume, 1) + '</strong> m³/ha';
        }
      },
      xAxis: {
        type: 'value',
        min: AGE_MIN,
        max: AGE_MAX,
        name: 'Stand age (years)',
        nameLocation: 'middle',
        nameGap: 30,
        nameTextStyle: { color: COLORS.axis, fontFamily: 'IBM Plex Mono, monospace', fontSize: 10 },
        axisLine: { lineStyle: { color: '#b8a57e' } },
        axisTick: { lineStyle: { color: '#b8a57e' } },
        axisLabel: { color: COLORS.axis, fontFamily: 'IBM Plex Mono, monospace', fontSize: 10 },
        splitLine: { lineStyle: { color: COLORS.grid, type: 'dotted' } }
      },
      yAxis: {
        type: 'value',
        min: 0,
        max: Math.max(10, Math.ceil(maxVolume * 1.1 / 10) * 10),
        name: 'Volume (m³/ha)',
        nameLocation: 'middle',
        nameGap: 44,
        nameTextStyle: { color: COLORS.axis, fontFamily: 'IBM Plex Mono, monospace', fontSize: 10 },
        axisLine: { show: false },
        axisTick: { show: false },
        axisLabel: { color: COLORS.axis, fontFamily: 'IBM Plex Mono, monospace', fontSize: 10 },
        splitLine: { lineStyle: { color: COLORS.grid, type: 'dotted' } }
      },
      series: [{
        name: 'Curve',
        type: 'line',
        data: chosen.map(function (value, index) { return [index + 1, value]; }),
        showSymbol: false,
        smooth: false,
        lineStyle: { width: 2.4, color: COLORS.curve },
        itemStyle: { color: COLORS.curve },
        areaStyle: {
          color: new window.echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: COLORS.curveFillTop },
            { offset: 1, color: COLORS.curveFillBottom }
          ])
        },
        markLine: {
          silent: true,
          symbol: 'none',
          animation: false,
          data: [
            markLine(cmaiAge, COLORS.cmai, 1.4, 'CMAI ' + formatInt(key.cmai_age), 'insideEndTop', [-7, 0]),
            markLine(vriAge, COLORS.vri, 1.3, 'VRI ' + format(key.vri_age_mean, 0), 'insideEndBottom', [7, 0])
          ]
        },
        markPoint: {
          symbol: 'circle',
          symbolSize: 7,
          animation: false,
          itemStyle: { color: COLORS.vri, borderColor: '#fffdf7', borderWidth: 2 },
          label: { show: false },
          data: [{ coord: [vriAge, finite(key.curve_volume_at_vri_age_m3ha) || 0] }]
        }
      }]
    };

    state.chart.setOption(option, true);
  }

  function resizeChart() {
    if (state.chart) state.chart.resize();
  }

  function bindEvents() {
    var keySelect = $('final-key');
    if (keySelect) keySelect.addEventListener('change', updateFromSelection);
    var sourceSelect = $('final-source-filter');
    if (sourceSelect) {
      sourceSelect.addEventListener('change', function () {
        populateKeys(sourceSelect.value);
      });
    }
    var resizeTimer = null;
    window.addEventListener('resize', function () {
      window.clearTimeout(resizeTimer);
      resizeTimer = window.setTimeout(resizeChart, 120);
    });
  }

  function validate(data) {
    if (!data || typeof data !== 'object') throw new Error('Curve payload is not an object.');
    if (!Array.isArray(data.keys) || data.keys.length !== EXPECTED_KEYS) {
      throw new Error('Expected ' + EXPECTED_KEYS + ' keys.');
    }
    if (!data.curves || typeof data.curves !== 'object') throw new Error('Curve dictionary is missing.');
    data.keys.forEach(function (key) {
      if (key.source_label === 'no_rysc_source') return;
      var curve = data.curves[key.curve_id];
      if (!curve || !Array.isArray(curve.chosen) || curve.chosen.length !== CURVE_POINTS) {
        throw new Error('Curve ' + key.curve_id + ' is incomplete.');
      }
    });
  }

  async function init() {
    var container = $('final-curve-chart');
    try {
      var response = await fetch(DATA_PATH, { cache: 'no-store' });
      if (!response.ok) throw new Error('HTTP ' + response.status + ' for ' + DATA_PATH);
      var data = await response.json();
      validate(data);
      state.data = data;
      data.keys.forEach(function (key) { state.byKey[key.key] = key; });
      populateSourceFilter();
      populateKeys('all');
      bindEvents();
      if (container) container.setAttribute('data-ready', 'true');
    } catch (error) {
      if (container) {
        container.textContent = 'Final-layer curve payload could not be loaded.';
        container.setAttribute('data-error', 'true');
      }
      if (window.console && typeof window.console.warn === 'function') {
        window.console.warn('Final-layer curve explorer:', error.message);
      }
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
