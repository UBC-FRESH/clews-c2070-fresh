(function () {
  'use strict';

  var BUILD = 'final-20261206g';
  var DATA_PATH = 'public/data/yield_curves/final_bc_layer.json?v=final-20261206g';
  var EXPECTED_KEYS = 1647;
  var CURVE_POINTS = 200;
  var AGE_MIN = 1;
  var AGE_MAX = 200;
  var SERIES_RAW = 'Raw RSYC backend';
  var SERIES_CHOSEN = 'Chosen final';
  var SERIES_SCALED = 'Stocked (scaled)';
  var SOURCE_ORDER = [
    'tile_exact',
    'cross_tile_exact',
    'cross_tile_group',
    'no_rysc_source'
  ];
  var COLORS = {
    chosen: '#1f5f8b',
    raw: '#8b8f8a',
    scaled: '#2a7f62',
    curveFillTop: 'rgba(79, 125, 128, 0.28)',
    curveFillBottom: 'rgba(79, 125, 128, 0.015)',
    cmai: '#a94f31',
    vri: '#d98a2b',
    j: '#e0761f',
    axis: '#6c786c',
    grid: 'rgba(184, 165, 126, 0.38)'
  };
  var KEY_STEPS = {
    ArrowRight: 1,
    j: 1,
    J: 1,
    ']': 1,
    ArrowLeft: -1,
    k: -1,
    K: -1,
    '[': -1,
    Home: 'first',
    End: 'last'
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

  function maxValue(values) {
    var maximum = 0;
    values.forEach(function (value) {
      var number = finite(value);
      if (number !== null && number > maximum) maximum = number;
    });
    return maximum;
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
    var noStocked = key.stocked_status === 'no_stocked_subset';
    setText('final-meta-source', key.source_label);
    setText('final-meta-key', key.key);
    setText('final-meta-area', formatArea(key.area_ha) + ' ha');
    setText('final-meta-polygons', formatInt(key.polygons) + ' polygons');
    setText('final-meta-cmai-age', formatInt(key.cmai_age) + ' yr');
    setText('final-meta-cmai-value', format(curve && curve.cmai_value, 2) + ' m³/ha/yr');
    setText('final-meta-vri-age', format(key.vri_age_mean, 1) + ' yr');
    setText('final-meta-vri-volume', format(key.vri_volume_m3ha, 1) + ' m³/ha');
    setText('final-meta-curve-at-vri', format(key.curve_volume_at_vri_age_m3ha, 1) + ' m³/ha');
    setText('final-meta-stocking-factor', format(key.stocking_factor, 3));
    setText('final-meta-scaled-curve', format(key.scaled_curve_at_vri_age, 1) + ' m³/ha');
    setText('final-meta-scaled-merch-vri', format(key.scaled_merch_at_vri_age, 1) + ' m³/ha');
    setText('final-meta-scaled-merch-rotation', format(key.scaled_merch_at_rotation, 1) + ' m³/ha');
    setText('final-meta-rotation-age', formatInt(key.ws4_rotation_age) + ' yr');
    setText('final-meta-stocked-pct', noStocked ? 'No stocked subset' : format(key.stocked_pct, 1) + '% of area');
    setText('final-meta-stocked-age', format(key.stocked_age_median, 1) + ' yr');
    setText('final-meta-stocked-volume', format(key.stocked_volume_median, 1) + ' m³/ha');
    setText('final-meta-stocked-curve', format(key.stocked_curve_at_age, 1) + ' m³/ha');
    setText('final-meta-high-volume', key.high_volume_ratio === null || key.high_volume_ratio === undefined ? '—' : format(key.high_volume_ratio, 2));
    setText('final-meta-sparse-share', format(key.sparse_share_pct, 1) + '% of area');
    setText('final-meta-stocked-ratio', noStocked ? 'No stocked subset; stand-level scaled curve only.' : (key.stocked_ratio === null || key.stocked_ratio === undefined ? '—' : format(key.stocked_ratio, 2)));
    setText('final-meta-ratio', key.ratio === null || key.ratio === undefined ? '—' : format(key.ratio, 2));

    var fill = $('final-stocked-ratio-fill');
    var ratio = finite(key.stocked_ratio);
    if (fill) {
      fill.style.width = (ratio === null ? 0 : clamp(ratio / 2, 0, 1) * 100) + '%';
      fill.setAttribute('data-state', ratio === null ? 'missing' : (ratio < 0.75 ? 'below' : (ratio > 1.25 ? 'above' : 'near')));
    }

    var caption = $('final-chart-caption');
    if (caption) {
      caption.textContent = key.source_label + ' · ' + key.tile + ' ' + key.bec + ' ' + key.species
        + ' · curve ' + key.curve_id
        + (noStocked ? ' · no stocked subset; stand-level scaled curve only' : '');
    }

    if (panel) {
      panel.classList.remove('is-updating');
      void panel.offsetWidth;
      panel.classList.add('is-updating');
    }
  }

  function markLine(age, color, width, label, position, offset, dashType) {
    return {
      xAxis: age,
      lineStyle: { color: color, type: dashType || 'dashed', width: width },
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
    var raw = Array.isArray(curve.raw) && curve.raw.length === CURVE_POINTS ? curve.raw : null;
    var cmaiAge = clamp(finite(key.cmai_age) === null ? AGE_MIN : key.cmai_age, AGE_MIN, AGE_MAX);
    var vriAgeExact = finite(key.vri_age_mean);
    var vriAge = clamp(vriAgeExact === null ? AGE_MIN : vriAgeExact, AGE_MIN, AGE_MAX);
    var stockedAgeExact = finite(key.stocked_age_median);
    var stockedAge = clamp(
      stockedAgeExact === null ? (vriAgeExact === null ? AGE_MIN : vriAgeExact) : stockedAgeExact,
      AGE_MIN,
      AGE_MAX
    );
    var stockedCurve = finite(key.stocked_curve_at_age);
    var stockingFactor = finite(key.stocking_factor);
    var rotationAge = finite(key.ws4_rotation_age);
    var maxVolume = Math.max(
      maxValue(chosen),
      maxValue(raw || []),
      stockingFactor === null ? 0 : maxValue(chosen) * stockingFactor
    );
    var rawSeries = chosen.map(function (value, index) {
      return [index + 1, raw === null ? null : finite(raw[index])];
    });
    var chosenSeries = chosen.map(function (value, index) { return [index + 1, value]; });
    var scaledSeries = chosen.map(function (value, index) {
      return [index + 1, stockingFactor === null ? null : value * stockingFactor];
    });
    var audio = $('final-chart-caption');
    if (audio) {
      var suffix = vriAgeExact !== null && (vriAgeExact < AGE_MIN || vriAgeExact > AGE_MAX)
        ? ' · VRI mean marker held at age ' + (vriAgeExact > AGE_MAX ? AGE_MAX : AGE_MIN)
        : '';
      audio.textContent = key.source_label + ' · ' + key.tile + ' ' + key.bec + ' ' + key.species
        + ' · curve ' + key.curve_id + suffix
        + (key.stocked_status === 'no_stocked_subset' ? ' · no stocked subset; stand-level scaled curve only' : '');
    }

    var markLines = [
      markLine(cmaiAge, COLORS.cmai, 1.4, 'CMAI ' + formatInt(key.cmai_age), 'insideEndTop', [-7, 0]),
      markLine(
        stockedAge,
        COLORS.vri,
        1.6,
        'Stocked VRI ' + format(key.stocked_age_median, 0),
        'insideEndBottom',
        [7, 0]
      ),
      markLine(
        vriAge,
        '#b8a57e',
        1.1,
        'VRI mean ' + format(key.vri_age_mean, 0),
        'insideStartBottom',
        [7, 0],
        'dotted'
      )
    ];
    var jAge = finite(curve.J);
    if (jAge !== null) {
      markLines.push(markLine(
        clamp(jAge, AGE_MIN, AGE_MAX),
        COLORS.j,
        1.3,
        'J ' + formatInt(curve.J),
        'insideStartTop',
        [7, 0],
        [7, 3, 2, 3]
      ));
    }
    if (rotationAge !== null) {
      markLines.push(markLine(
        clamp(rotationAge, AGE_MIN, AGE_MAX),
        COLORS.scaled,
        1.2,
        'WS4 rotation ' + formatInt(rotationAge),
        'insideEndTop',
        [7, 0],
        [2, 3]
      ));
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
          var points = params || [];
          var first = points[0];
          if (!first || !Array.isArray(first.value)) return '';
          var age = first.value[0];
          var rawValue = null;
          var chosenValue = null;
          var scaledValue = null;
          points.forEach(function (point) {
            if (point.seriesName === SERIES_RAW) rawValue = point.value[1];
            if (point.seriesName === SERIES_CHOSEN) chosenValue = point.value[1];
            if (point.seriesName === SERIES_SCALED) scaledValue = point.value[1];
          });
          return 'Age ' + format(age, 0) + ' yr<br>'
            + 'Raw: <strong>' + format(rawValue, 1) + '</strong> m³/ha<br>'
            + 'Chosen: <strong>' + format(chosenValue, 1) + '</strong> m³/ha<br>'
            + 'Stocked (scaled): <strong>' + format(scaledValue, 1) + '</strong> m³/ha';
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
        name: SERIES_RAW,
        type: 'line',
        data: rawSeries,
        showSymbol: false,
        smooth: false,
        z: 1,
        lineStyle: { width: 1.6, color: COLORS.raw, type: 'dashed', opacity: 0.9 },
        itemStyle: { color: COLORS.raw }
      }, {
        name: SERIES_CHOSEN,
        type: 'line',
        data: chosenSeries,
        showSymbol: false,
        smooth: false,
        z: 2,
        lineStyle: { width: 2.4, color: COLORS.chosen },
        itemStyle: { color: COLORS.chosen },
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
          data: markLines
        },
        markPoint: {
          symbol: 'circle',
          symbolSize: 7,
          animation: false,
          itemStyle: { color: COLORS.vri, borderColor: '#fffdf7', borderWidth: 2 },
          label: { show: false },
          data: [{ coord: [stockedAge, stockedCurve === null ? 0 : stockedCurve] }]
        }
      }, {
        name: SERIES_SCALED,
        type: 'line',
        data: scaledSeries,
        showSymbol: false,
        smooth: false,
        z: 3,
        lineStyle: { width: 2.0, color: COLORS.scaled },
        itemStyle: { color: COLORS.scaled }
      }]
    };

    state.chart.setOption(option, true);
  }

  function resizeChart() {
    if (state.chart) state.chart.resize();
  }

  function isTextEntry(element) {
    if (!element) return false;
    var tag = element.tagName;
    return tag === 'INPUT' || tag === 'TEXTAREA' || element.isContentEditable === true;
  }

  function explorerIsVisible() {
    var explorer = $('final-layer-explorer');
    if (!explorer || !state.data) return false;
    return explorer.offsetWidth > 0 || explorer.offsetHeight > 0 || explorer.getClientRects().length > 0;
  }

  function stepSelection(step) {
    var select = $('final-key');
    if (!select || select.options.length === 0) return false;
    var index;
    if (step === 'first') index = 0;
    else if (step === 'last') index = select.options.length - 1;
    else index = clamp(select.selectedIndex + step, 0, select.options.length - 1);
    if (index === select.selectedIndex) return false;
    select.selectedIndex = index;
    updateFromSelection();
    return true;
  }

  function handleKeyboard(event) {
    if (event.defaultPrevented || event.ctrlKey || event.metaKey || event.altKey) return;
    if (isTextEntry(event.target)) return;
    if (event.target === $('final-source-filter')) return;
    if (event.target && event.target.tagName === 'SELECT' && event.target !== $('final-key')) return;
    if (!explorerIsVisible()) return;
    var step = KEY_STEPS[event.key];
    if (step === undefined) return;
    event.preventDefault();
    stepSelection(step);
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
    document.addEventListener('keydown', handleKeyboard);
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
      if (curve.raw !== null && curve.raw !== undefined) {
        if (!Array.isArray(curve.raw) || curve.raw.length !== CURVE_POINTS) {
          throw new Error('Curve ' + key.curve_id + ' raw series is incomplete.');
        }
      }
      if (finite(key.stocking_factor) === null
          || finite(key.scaled_curve_at_vri_age) === null
          || finite(key.scaled_merch_at_rotation) === null
          || finite(key.ws4_rotation_age) === null) {
        throw new Error('Key ' + key.key + ' lacks stocking metadata.');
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
