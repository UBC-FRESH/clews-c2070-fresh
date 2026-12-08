/* Forest Ledger — iteration-0 static scenario explorer.
   Vanilla ES2019, no build step. All data is read from public/data/. */

(function () {
  'use strict';

  var DATA_ROOT = 'public/data/';
  var YEAR_FIRST = 2021;
  var YEAR_LAST = 2070;
  var YEARS = [];
  for (var y = YEAR_FIRST; y <= YEAR_LAST; y += 1) YEARS.push(y);

  var C2070_ZONES = ['A1', 'A2', 'B1', 'B2', 'L1', 'M1', 'N1', 'O1', 'O2', 'Q1', 'Q2', 'S1', 'T1'];
  // Zone names and province mapping mirror data/derived/national/clews/osecan/zone_crosswalk.csv.
  // Only B1/B2 have authoritative point anchors; the other 11 are explicit gaps.
  var ZONE_META = {
    A1: { name: 'Calgary–Edmonton corridor', provinces: 'Alberta (AB)' },
    A2: { name: 'North (oil sands)', provinces: 'Alberta (AB)' },
    B1: { name: 'South Coast / Lower Mainland', provinces: 'British Columbia (BC)' },
    B2: { name: 'Interior & North', provinces: 'British Columbia (BC)' },
    L1: { name: 'Newfoundland & Labrador', provinces: 'Newfoundland and Labrador (NL)' },
    M1: { name: 'Manitoba', provinces: 'Manitoba (MB)' },
    N1: { name: 'North (territories)', provinces: 'Yukon (YT); Northwest Territories (NT); Nunavut (NU)' },
    O1: { name: 'Southern Ontario', provinces: 'Ontario (ON)' },
    O2: { name: 'Northern Ontario', provinces: 'Ontario (ON)' },
    Q1: { name: 'Southern Quebec', provinces: 'Quebec (QC)' },
    Q2: { name: 'Northern Quebec (hydro)', provinces: 'Quebec (QC)' },
    S1: { name: 'Saskatchewan', provinces: 'Saskatchewan (SK)' },
    T1: { name: 'Atlantic', provinces: 'New Brunswick (NB); Nova Scotia (NS); Prince Edward Island (PE)' }
  };
  var ZONE_SOURCE = 'zone_crosswalk.csv · OSeCAN model_structure.py @ 40d5b43';
  var CANADA_BOUNDS = [[-141, 41], [-52, 84]];
  var CANADA_FIT_OPTIONS = { padding: 34 };
  var MOBILE_RAIL_QUERY = '(max-width: 720px)';
  var MORE_TAB_LABELS = {
    tradeoff: 'Trade-off',
    explore: 'Explore',
    facilities: 'Facilities',
    zones: 'Zones',
    osecan: 'OSeCAN Links',
    run: 'Run'
  };
  var SECONDARY_TABS = ['tradeoff', 'explore', 'facilities', 'zones', 'osecan', 'run'];
  var TEMPORAL_DEFAULT = 2050;
  var FACILITY_DATA_PATH = 'facilities/facilities.json';
  var FACILITY_MANIFEST_PATH = 'facilities/manifest.json';
  var YIELD_INDEX_PATH = 'yield_curves/index.json';
  var YIELD_PROVINCE_ROOT = 'yield_curves/province/';
  var YIELD_DEFAULT_PROVINCE = 'BC';
  var YIELD_V2_SCHEMA = 'yield-curves/v2/1';
  var YIELD_V2_ARTIFACT = 'ui_yield_curves_v2_bc_qc';
  var YIELD_V2_STATUS_SCHEMA = 'yield-curves/v2-status/1';
  var YIELD_V2_STATUS_ARTIFACT = 'ui_yield_curves_v2_status_bc_qc_v1';
  var YIELD_V2_STATUS_PATH = 'yield_curves/v2_status.json';
  var YIELD_SANE_SCHEMA = 'yield-curves/sane/1';
  var YIELD_SANE_ARTIFACT = 'ui_yield_curves_v_sane_bc_qc_v1';
  var SCANFI_2025_ARTIFACT = 'ui_yield_curves_scanfi_2025_bc_v1';
  var FACILITY_CLASS_ORDER = ['SAW', 'PULP', 'PANEL', 'PELLET', 'BIO', 'OTHER'];
  var FACILITY_DEFAULT_SCENARIO = '119m';
  var PROVINCE_ALIAS = { QC: 'CA-QB' };
  var EXPECTED_SCENARIO_COUNT = 53;
  var EXPECTED_FAMILY_COUNT = 18;
  var EXPECTED_ELIGIBLE_COUNT = 1;
  var FLEET_SCENARIO_ID = 'fleet_capacity__screening_119m_fleet';
  var FLEET_LADDER_FAMILY = 'fleet_screening_ladder';
  var ALLOCATION_FAMILY = 'allocation_screening';
  var FLEET_BANNER_TEXT = 'pre-fleet model — not comparable';
  var HARVEST_CAVEAT = 'Harvest is exogenous and free in this model; higher harvest lowers cost and emissions because no harvest cost/THLB/AAC constraint is modeled. This is a sensitivity ladder, not a policy frontier.';
  var FEASIBILITY_CAVEAT = '200 Mm³ is not admissible under the documented AAC/NFD screen; 150 Mm³ is conditional (national bound only; the provincial allocation LP reallocates it, but the 1.0 m³/ha/yr operable-proxy screen fails by 16.296 Mm³ and the 1.2 screen is still short by 4.492 Mm³; the national operable envelope alone clears at 1.2); harvest is exogenous. The default energy Pareto contains only the canonical 119 Mm³ fleet case. Allocation-LP variants are comparison/context only.';
  var ALLOCATION_CAVEAT = 'The operable-proxy intensity screen uses SCANFI merchantable area intersected with a share-based 2016 tenure proxy, not a THLB. It has no slope, road access, age/disturbance, growth, yield, or economic content. 150 Mm3 is conditional: the 1.0 m3/ha/yr per-province screen is infeasible by 16.296 Mm3, and the 1.2 screen is still short by 4.492 Mm3 because BC, ON, YT, and NT documented caps bind below 1.2 x operable area. The national operable envelope alone would clear 150 Mm3 at 1.2. 119 Mm3 passes both. The LP allocation is a comparison/screening result, not a legal AAC, enforced provincial constraint, or policy frontier.';
  var MAX_NORMAL_HARVEST_M3 = 150000000;
  var ROLE_LABELS = {
    public: 'public · read-only',
    analyst: 'analyst',
    model_builder: 'model builder',
    energy_modeller: 'energy modeller · read-only'
  };

  var FAMILY_SHORT = {
    fleet_capacity: 'Fleet capacity',
    fleet_screening_ladder: 'Harvest ladder',
    allocation_screening: 'Allocation LP',
    emission_factor_fix: 'Emission factor fix',
    pwrbio_cap: 'PWRBIO cap',
    pwrbio_tight: 'PWRBIO tight',
    nuclear_audit: 'Nuclear audit',
    wind_integration_audit: 'Wind audit',
    full_constraint: 'Full constraint',
    full_windcap: 'Full + wind cap',
    harvest_sensitivity_100_200: 'Harvest 100/200',
    zonal: 'BC zonal',
    reconcile: 'BC reconcile',
    reconcile_ffcm: 'FFCM reconcile',
    national_supply_curve: 'National curve',
    national_supply_curve_demand_sensitivity: 'Demand sensitivity',
    national_150m: '150 Mm³',
    national_base_119m: '119 Mm³ base'
  };

  var FAMILY_CHART_COLORS = {
    fleet_capacity: '#b23b1c',
    fleet_screening_ladder: '#d98a2b',
    allocation_screening: '#7b4b75',
    emission_factor_fix: '#b9791f',
    pwrbio_cap: '#4f7d80',
    pwrbio_tight: '#a94f31',
    nuclear_audit: '#7c5a68',
    wind_integration_audit: '#58725f',
    full_constraint: '#356c82',
    full_windcap: '#b8892f'
  };
  var FALLBACK_FAMILY_COLOR = '#9d8b6c';

  var TECH_FAMILIES = [
    { id: 'HYD', label: 'Hydro', color: '#3f7f8c' },
    { id: 'WND', label: 'Wind', color: '#78a896' },
    { id: 'SOL', label: 'Solar', color: '#e8a63c' },
    { id: 'BIO', label: 'Bioenergy', color: '#7f9a55' },
    { id: 'BCW', label: 'BCW biomass', color: '#b45a36' },
    { id: 'NGS', label: 'Natural gas', color: '#8a8f86' },
    { id: 'URN', label: 'Uranium', color: '#8b6d7e' },
    { id: 'COA', label: 'Coal', color: '#3b3f3b' },
    { id: 'other', label: 'Other', color: '#c2ab7c' }
  ];
  var TECH_FAMILY_BY_ID = {};
  TECH_FAMILIES.forEach(function (f) { TECH_FAMILY_BY_ID[f.id] = f; });

  var TIER_COLORS = { T1: '#d98a2b', T2: '#c17832', T3: '#9f5a32', T4: '#7e3823' };
  var ECONOMICS_SYSTEMS = ['ground', 'cable', 'heli'];
  var NATIONAL_SCHEMA = 'economics/national/3';
  var NATIONAL_MANIFEST_SCHEMA = 'economics/national-manifest/3';
  var NATIONAL_TIERS = [
    { id: 'reported_average', label: 'Reported average', color: '#2c5746' },
    { id: 'proxy_model', label: 'Proxy model', color: '#d98a2b' },
    { id: 'donor_proxy', label: 'Donor price', color: '#a94f31' },
    { id: 'assumption', label: 'Assumption', color: '#9d8b6c' },
    { id: 'component_stack', label: 'Component stack', color: '#2c5746' },
    { id: 'industry_aggregate_proxy', label: 'Provisional aggregate', color: '#b46f2b' },
    { id: 'donor_fallback', label: 'Donor fallback', color: '#a94f31' }
  ];
  var NATIONAL_TIER_BY_ID = {};
  NATIONAL_TIERS.forEach(function (tier) { NATIONAL_TIER_BY_ID[tier.id] = tier; });
  var NATIONAL_EVIDENCE_ORDER = ['direct_reported', 'industry_aggregate_proxy', 'component_stack', 'donor_fallback'];
  var SESSION_FAMILY = 'session_live';
  var LIVE_MODEL_COMMIT = '40d5b43';
  var FALLBACK_DEFAULTS = {
    harvest_levels_m3_per_year: { 100: 100000000, 119: 118977339, 150: 150000000, 200: 200000000 },
    harvest_path_by_level: { 100: 'low', 119: 'hold', 150: 'high', 200: 'custom' },
    default_harvest_level_m3_per_year: 118977339,
    default_harvest_path: 'hold',
    recovery_fractions: [0.35, 0.6, 0.75],
    default_recovery_fraction: 0.6,
    cost_basis: 'adopted_rest_of_canada_curve',
    supply_curve: 'tiered',
    carbon_price_usd_per_tco2e_2021: 95,
    carbon_price_usd_per_tco2e_2026: 115,
    pwr_bio_cap_fraction: 0.05,
    nuclear_cap_gw: 0,
    wind_cost_usd_per_gj: 3,
    wind_cap_fraction: 0.2,
    generic_bio_cost_usd_per_gj: 3,
    t3_cap_pj: 39.873714,
    t4_cap_pj: 64.265464
  };

  var PC_AXES = [
    { id: 'objective', label: 'Objective', unit: 'M$', get: function (sc) { return finiteOrNull((sc.metrics || {}).objective); }, format: function (v) { return fmt(v, 2) + ' M$'; }, tick: function (v) { return fmtAxis(v); } },
    { id: 'emissions_total', label: 'Emissions', unit: 'Mt CO₂ cumulative', get: function (sc) { return finiteOrNull((sc.metrics || {}).emissions_total); }, format: function (v) { return fmt(v, 3) + ' Mt CO₂'; }, tick: function (v) { return fmt(v, 2); } },
    { id: 'national_bcw_2050', label: 'National BCW', unit: 'PJ fuel · 2050', get: function (sc) { return finiteOrNull((sc.metrics || {}).national_bcw_2050); }, format: function (v) { return fmt(v, 2) + ' PJ fuel'; }, tick: function (v) { return fmt(v, 0); } },
    { id: 'pwrbcw_2050', label: 'PWRBCW', unit: 'PJ electricity · 2050', get: function (sc) { return finiteOrNull((sc.metrics || {}).pwrbcw_2050); }, format: function (v) { return fmt(v, 2) + ' PJ elec'; }, tick: function (v) { return fmt(v, 0); } },
    { id: 'bio_share_2050', label: 'Bio share', unit: '% electricity · 2050', get: function (sc) { return finiteOrNull((sc.metrics || {}).bio_share_2050); }, format: function (v) { return fmtPct(v, 2); }, tick: function (v) { return fmtPct(v, 1); } },
    { id: 'harvest', label: 'Harvest', unit: 'Mm³/yr', raw: function (sc) { var h = (sc.dimensions || {}).harvest; return h ? finiteOrNull(h.m3_per_year) : null; }, get: function (sc) { var h = (sc.dimensions || {}).harvest; return h ? finiteOrNull(h.m3_per_year) : null; }, format: function (v) { return fmt(v / 1e6, 2) + ' Mm³/yr'; }, tick: function (v) { return fmt(v / 1e6, 1); } },
    { id: 'carbon_price_usd_per_t', label: 'Carbon price', unit: '$/t CO₂', raw: function (sc) { return finiteOrNull((sc.dimensions || {}).carbon_price_usd_per_t); }, get: function (sc) { return finiteOrNull((sc.dimensions || {}).carbon_price_usd_per_t); }, format: function (v) { return '$' + fmt(v, 2) + '/t'; }, tick: function (v) { return fmt(v, 0); } },
    { id: 'recovery_fraction', label: 'Recovery', unit: 'fraction', raw: function (sc) { return finiteOrNull((sc.dimensions || {}).recovery_fraction); }, get: function (sc) { return finiteOrNull((sc.dimensions || {}).recovery_fraction); }, format: function (v) { return fmtPct(v, 1) + ' (' + fmt(v, 2) + ')'; }, tick: function (v) { return fmtPct(v, 0); } },
    { id: 'pwrbio_cap', label: 'PWRBIO cap', unit: 'PJ · 0 = none/zero', raw: function (sc) { var v = (sc.dimensions || {}).pwrbio_cap; return v === null || v === undefined ? null : finiteOrNull(v); }, get: function (sc) { return pwrbioCapValue((sc.dimensions || {}).pwrbio_cap); }, format: function (v) { return fmt(v, 2) + ' PJ'; }, tick: function (v) { return fmt(v, 0); } },
    { id: 'nuclear_cap_gw', label: 'Nuclear cap', unit: 'GW · 0 = none/zero', raw: function (sc) { return finiteOrNull((sc.dimensions || {}).nuclear_cap_gw); }, get: function (sc) { return nuclearCapValue((sc.dimensions || {}).nuclear_cap_gw); }, format: function (v) { return fmt(v, 2) + ' GW'; }, tick: function (v) { return fmt(v, 0); } },
    { id: 'wind_cap', label: 'Wind cap/int', unit: '% · max of cap or integration', raw: function (sc) { var w = (sc.dimensions || {}).wind; if (!w || (w.cap === 'none' && w.integration_limit == null)) return null; return windCapValue(w); }, get: function (sc) { return windCapValue((sc.dimensions || {}).wind); }, format: function (v) { return fmt(v, 1) + '%'; }, tick: function (v) { return fmt(v, 0) + '%'; } }
  ];
  var PC_AXIS_BY_ID = {};
  PC_AXES.forEach(function (axis) { PC_AXIS_BY_ID[axis.id] = axis; });

  var PARETO_METRICS = [
    { id: 'objective', label: 'Objective', unit: 'M$', get: PC_AXIS_BY_ID.objective.get, format: PC_AXIS_BY_ID.objective.format, higher: false },
    { id: 'emissions_total', label: 'Cumulative emissions', unit: 'Mt CO₂', get: PC_AXIS_BY_ID.emissions_total.get, format: PC_AXIS_BY_ID.emissions_total.format, higher: false },
    { id: 'national_bcw_2050', label: 'National BCW 2050', unit: 'PJ fuel', get: PC_AXIS_BY_ID.national_bcw_2050.get, format: PC_AXIS_BY_ID.national_bcw_2050.format, higher: true },
    { id: 'pwrbcw_2050', label: 'PWRBCW 2050', unit: 'PJ electricity', get: PC_AXIS_BY_ID.pwrbcw_2050.get, format: PC_AXIS_BY_ID.pwrbcw_2050.format, higher: true },
    { id: 'bio_share_2050', label: 'Bio share 2050', unit: 'share of electricity', get: PC_AXIS_BY_ID.bio_share_2050.get, format: PC_AXIS_BY_ID.bio_share_2050.format, higher: true },
    { id: 'emissions_2050', label: 'Emissions 2050', unit: 'Mt CO₂', get: function (sc) { return finiteOrNull((sc.metrics || {}).emissions_2050); }, format: function (v) { return fmt(v, 3) + ' Mt CO₂'; }, higher: false },
    { id: 'pwrbio_2050', label: 'PWRBIO 2050', unit: 'PJ electricity', get: function (sc) { return finiteOrNull((sc.metrics || {}).pwrbio_2050); }, format: function (v) { return fmt(v, 2) + ' PJ elec'; }, higher: true }
  ];
  var PARETO_BY_ID = {};
  PARETO_METRICS.forEach(function (metric) { PARETO_BY_ID[metric.id] = metric; });
  var PARETO_DEFAULTS = { x: 'objective', y: 'emissions_total', z: 'national_bcw_2050' };

  var COMPARE_METRICS = [
    { key: 'objective', label: 'Objective', unit: 'M$ (million USD)', digits: 2 },
    { key: 'emissions_total', label: 'Cumulative emissions', unit: 'Mt CO₂ · 2021—2070', digits: 3 },
    { key: 'emissions_2050', label: 'Emissions 2050', unit: 'Mt CO₂', digits: 3 },
    { key: 'national_bcw_2050', label: 'National BCW 2050', unit: 'PJ fuel', digits: 2 },
    { key: 'pwrbcw_2050', label: 'PWRBCW 2050', unit: 'PJ electricity', digits: 2 },
    { key: 'bio_share_2050', label: 'Bio share 2050', unit: 'share of electricity', digits: 3, percent: true },
    { key: 'harvest_m3_per_year', label: 'Harvest volume', unit: 'Mm³/yr', digits: 2, scale: 1e6 },
    { key: 'pwrbio_2050', label: 'PWRBIO 2050', unit: 'PJ electricity', digits: 2, optional: true }
  ];

  var state = {
    core: null,
    economics: null,
    economicsView: 'national',
    economicsChart: null,
    national: null,
    nationalManifest: null,
    outputs: new Map(),
    outputPromises: new Map(),
    warnings: [],
    selectedId: null,
    familyFilter: 'all',
    search: '',
    railExpanded: {},
    tab: 'overview',
    eligible: [],
    eligibleIds: new Set(),
    compare: [],
    compareIds: new Set(),
    dispatch: {
      energy: 'electricity',
      zone: 'ALL',
      from: YEAR_FIRST,
      to: YEAR_LAST,
      token: 0,
      chart: null,
      processed: null
    },
    zones: {
      energy: 'electricity',
      metric: 'total',
      year: null,
      token: 0,
      processed: null
    },
    tradeoffChart: null,
    paretoChart: null,
    compareChart: null,
    harvestChart: null,
    temporal: {
      year: TEMPORAL_DEFAULT,
      playing: false,
      timer: null
    },
    explore: {
      brushes: {},
      pareto: { x: PARETO_DEFAULTS.x, y: PARETO_DEFAULTS.y, z: PARETO_DEFAULTS.z },
      compare: { a: null, b: null },
      overlay: false,
      energy: 'electricity',
      overlayToken: 0,
      lastFront: null,
      formError: '',
      resizeTimer: null
    },
    mapState: {
      initialized: false,
      loading: false,
      error: false,
      map: null,
      data: null,
      markers: [],
      pendingSelection: null
    },
    facilities: {
      initialized: false,
      loading: false,
      error: false,
      data: null,
      manifest: null,
      map: null,
      provinceFeatures: null,
      provinceByIso: null,
      features: [],
      controlsBound: false,
      filters: { scenario: FACILITY_DEFAULT_SCENARIO, province: 'all', facilityClass: 'all' }
    },
    yieldCurves: {
      initialized: false,
      loading: false,
      error: false,
      index: null,
      byUid: null,
      provinceData: {},
      loadToken: 0,
      province: YIELD_DEFAULT_PROVINCE,
      species: 'all',
      curveUid: null,
      showRaw: true,
      showV2: true,
      v2Filter: 'operational',
      includeV2Scale: false,
      showSane: false,
      v2Mode: 'potential',
      showPsp: true,
      showScanfi: true,
      showNfiKnn: false,
      v2Data: {},
      v2Promises: {},
      v2Error: null,
      v2StatusData: null,
      v2StatusByUid: {},
      v2StatusPromise: null,
      v2StatusError: null,
      saneData: {},
      sanePromises: {},
      saneByUid: {},
      saneError: null,
      cloudFitData: null,
      cloudFitByUid: null,
      cloudFitProvince: null,
      cloudFitPromise: null,
      cloudFitError: null,
      pspData: null,
      pspByTile: null,
      pspPromise: null,
      pspPromiseProvince: null,
      pspProvince: null,
      pspError: null,
      scanfiData: null,
      scanfiByTile: null,
      scanfiPromise: null,
      scanfiPromiseProvince: null,
      scanfiProvince: null,
      scanfiError: null,
      nfiData: null,
      nfiByTile: null,
      nfiPromise: null,
      nfiPromiseProvince: null,
      nfiProvince: null,
      nfiError: null,
      ageMin: 1,
      ageMax: 200,
      chart: null,
      controlsBound: false,
      legacyToggleBound: false,
      keyboardBound: false
    },
    spatial: {
      selection: null,
      mappedZone: null
    },
    osecan: {
      harvest: 119,
      recovery: 0.6,
      cost: 'weighted',
      lastModel: null
    },
    live: {
      mode: 'checking',
      health: null,
      constraints: null,
      defaults: FALLBACK_DEFAULTS,
      createdScenario: null,
      lastForm: null,
      activeForm: null,
      activeRun: null,
      currentJob: null,
      eventSource: null,
      pollTimer: null,
      pollFailures: 0,
      elapsedTimer: null,
      runStartedAt: 0,
      finalizingRunId: null,
      logLines: [],
      logCount: 0,
      logRenderTimer: null,
      sessionRuns: [],
      runHistory: [],
      cancelBusy: false,
      retryBusy: false,
      busy: false
    }
  };

  function $(id) { return document.getElementById(id); }
  function qsa(selector, root) { return Array.prototype.slice.call((root || document).querySelectorAll(selector)); }
  function esc(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }
  function requireTrue(condition, message) {
    if (!condition) throw new Error(message);
  }
  function num(value) {
    var n = Number(value);
    return Number.isFinite(n) ? n : null;
  }
  function finiteOrNull(value) {
    if (value === null || value === undefined || value === '') return null;
    var n = Number(value);
    return Number.isFinite(n) ? n : null;
  }
  function pwrbioCapValue(value) {
    if (value === null || value === undefined) return 0;
    if (typeof value === 'object') return finiteOrNull(value.total_pj);
    return finiteOrNull(value);
  }
  function nuclearCapValue(value) {
    return value === null || value === undefined ? 0 : finiteOrNull(value);
  }
  function windCapValue(value) {
    if (!value || typeof value !== 'object') return 0;
    var values = [];
    [value.cap, value.integration_limit].forEach(function (raw) {
      if (!raw || raw === 'none') return;
      var match = /^([\d.]+)\s*(?:pct|%)/i.exec(String(raw));
      if (match) values.push(Number(match[1]));
    });
    return values.length ? Math.max.apply(null, values) : 0;
  }
  function fmt(value, digits) {
    if (value === null || value === undefined || !Number.isFinite(Number(value))) return '—';
    var d = digits === undefined ? 1 : digits;
    return Number(value).toLocaleString('en-CA', { minimumFractionDigits: d, maximumFractionDigits: d });
  }
  function fmtCompact(value, digits) {
    if (value === null || value === undefined || !Number.isFinite(Number(value))) return '—';
    var n = Number(value);
    var d = digits === undefined ? 1 : digits;
    if (Math.abs(n) >= 1e9) return fmt(n / 1e9, d) + 'B';
    if (Math.abs(n) >= 1e6) return fmt(n / 1e6, d) + 'M';
    if (Math.abs(n) >= 1e3) return fmt(n / 1e3, d) + 'k';
    return fmt(n, d);
  }
  function fmtAxis(value) {
    if (value === null || value === undefined || !Number.isFinite(Number(value))) return '—';
    var abs = Math.abs(Number(value));
    if (abs === 0) return '0';
    if (abs >= 1e9) return fmtCompact(value, 3);
    if (abs >= 1e6) return fmtCompact(value, 3);
    if (abs >= 1e3) return fmtCompact(value, 1);
    if (abs >= 10) return fmtCompact(value, 0);
    if (abs >= 1) return fmtCompact(value, 1);
    return fmtCompact(value, 2);
  }
  function fmtPct(value, digits) {
    if (value === null || value === undefined || !Number.isFinite(Number(value))) return '—';
    var d = digits === undefined ? 2 : digits;
    return fmt(Number(value) * 100, d) + '%';
  }
  function fmtBytes(bytes) {
    if (!Number.isFinite(Number(bytes))) return '—';
    var b = Number(bytes);
    if (b >= 1024 * 1024) return fmt(b / (1024 * 1024), 2) + ' MiB';
    if (b >= 1024) return fmt(b / 1024, 1) + ' KiB';
    return fmt(b, 0) + ' B';
  }
  function fmtDate(iso) {
    if (!iso) return '—';
    var d = new Date(iso);
    if (Number.isNaN(d.getTime())) return iso;
    return d.toISOString().replace('T', ' ').slice(0, 16) + ' UTC';
  }
  function shortFamily(family) { return FAMILY_SHORT[family] || family.replace(/_/g, ' '); }
  function familyColor(family) { return FAMILY_CHART_COLORS[family] || FALLBACK_FAMILY_COLOR; }

  async function loadJSON(relativePath) {
    var response = await fetch(DATA_ROOT + relativePath, { cache: 'no-store' });
    if (!response.ok) throw new Error('HTTP ' + response.status + ' for ' + relativePath);
    return response.json();
  }

  function showFatal(error) {
    var banner = $('fatal-banner');
    banner.hidden = false;
    banner.textContent = 'DATA CONTRACT FAILURE — ' + (error && error.message ? error.message : String(error));
    var overview = $('overview-content');
    if (overview) {
      overview.innerHTML = '<div class="error-block"><strong>Explorer halted</strong>' +
        'The committed data contract did not pass its client-side guard. Nothing was rendered from mismatched data.<br><br>' +
        '<code>' + esc(error && error.message ? error.message : String(error)) + '</code></div>';
    }
    var footer = $('footer-contract');
    if (footer) footer.textContent = 'Data contract: FAILED CLOSED';
    announce('Data contract check failed. Explorer halted.');
  }

  function announce(message) {
    var region = $('live-region');
    if (region) region.textContent = message;
  }

  function validateCore(core) {
    var m = core.manifest;
    var s = core.scenarios;
    var links = core.links;
    var supply = core.supply;

    requireTrue(m && typeof m === 'object', 'manifest.json is missing');
    requireTrue(String(m.schema_version).indexOf('iteration0/') === 0, 'unexpected manifest schema_version ' + m.schema_version);
    requireTrue(m.validation && m.validation.ok === true, 'manifest validation is not ok');
    requireTrue(s && typeof s === 'object', 'scenarios.json is missing');
    requireTrue(String(s.schema_version).indexOf('iteration0/') === 0, 'unexpected scenarios schema_version ' + s.schema_version);
    requireTrue(Array.isArray(s.scenarios), 'scenarios.json has no scenario array');
    requireTrue(s.scenarios.length === EXPECTED_SCENARIO_COUNT, 'expected ' + EXPECTED_SCENARIO_COUNT + ' scenarios, found ' + s.scenarios.length);
    requireTrue(m.scenario_count === s.scenarios.length, 'manifest scenario_count does not match scenarios.json');
    requireTrue(m.output_count === s.scenarios.length, 'manifest output_count does not match scenario count');
    requireTrue(Array.isArray(s.families) && s.families.length === EXPECTED_FAMILY_COUNT, 'expected ' + EXPECTED_FAMILY_COUNT + ' scenario families');

    var familyCounts = {};
    s.families.forEach(function (f) {
      requireTrue(f.family && f.scenario_count > 0, 'bad family record ' + JSON.stringify(f));
      familyCounts[f.family] = f.scenario_count;
    });
    var seen = new Set();
    s.scenarios.forEach(function (sc) {
      requireTrue(sc.scenario_id && !seen.has(sc.scenario_id), 'duplicate or missing scenario_id');
      seen.add(sc.scenario_id);
      requireTrue(sc.family && Object.prototype.hasOwnProperty.call(familyCounts, sc.family), 'unknown family on ' + sc.scenario_id);
      requireTrue(sc.label, 'missing label on ' + sc.scenario_id);
      requireTrue(sc.dimensions && typeof sc.dimensions === 'object', 'missing dimensions on ' + sc.scenario_id);
      requireTrue(sc.metrics && num(sc.metrics.objective) !== null, 'missing objective on ' + sc.scenario_id);
      requireTrue(sc.flags && typeof sc.flags === 'object', 'missing flags on ' + sc.scenario_id);
      requireTrue(typeof sc.flags.superseded_for_emissions === 'boolean', 'missing superseded flag on ' + sc.scenario_id);
      requireTrue(typeof sc.flags.superseded_for_fleet === 'boolean', 'missing fleet supersession flag on ' + sc.scenario_id);
      requireTrue(typeof sc.flags.fleet_corrected === 'boolean', 'missing fleet-corrected flag on ' + sc.scenario_id);
      requireTrue(typeof sc.flags.canonical === 'boolean', 'missing canonical flag on ' + sc.scenario_id);
      requireTrue(typeof sc.flags.policy_grade === 'boolean', 'missing policy-grade flag on ' + sc.scenario_id);
      requireTrue(typeof sc.flags.harvest_exogenous === 'boolean', 'missing harvest-exogenous flag on ' + sc.scenario_id);
      requireTrue(typeof sc.flags.tradeoff_eligible === 'boolean', 'missing trade-off eligibility flag on ' + sc.scenario_id);
      requireTrue(typeof sc.flags.pareto_eligible === 'boolean', 'missing Pareto eligibility flag on ' + sc.scenario_id);
      requireTrue(typeof sc.flags.allocation_screening === 'boolean', 'missing allocation-screening flag on ' + sc.scenario_id);
      requireTrue(['pass', 'conditional', 'fail'].indexOf(sc.feasibility_status) !== -1, 'missing feasibility status on ' + sc.scenario_id);
      requireTrue(Array.isArray(sc.feasibility_notes) && sc.feasibility_notes.length > 0, 'missing feasibility notes on ' + sc.scenario_id);
      requireTrue(typeof sc.pareto_eligible === 'boolean', 'missing top-level Pareto flag on ' + sc.scenario_id);
      requireTrue(sc.flags.feasibility_status === sc.feasibility_status, 'feasibility flag mismatch on ' + sc.scenario_id);
      requireTrue(sc.flags.pareto_eligible === sc.pareto_eligible, 'Pareto flag mismatch on ' + sc.scenario_id);
      requireTrue(typeof sc.flags.post_fix_emissions === 'boolean', 'missing post-fix flag on ' + sc.scenario_id);
      requireTrue(Array.isArray(sc.sources) && sc.sources.length > 0, 'missing sources on ' + sc.scenario_id);
    });
    Object.keys(familyCounts).forEach(function (family) {
      var actual = s.scenarios.filter(function (sc) { return sc.family === family; }).length;
      requireTrue(actual === familyCounts[family], 'family count mismatch for ' + family);
    });

    requireTrue(s.tradeoff && Array.isArray(s.tradeoff.scenario_ids), 'trade-off ledger is missing');
    requireTrue(s.tradeoff.scenario_ids.length === EXPECTED_ELIGIBLE_COUNT, 'expected ' + EXPECTED_ELIGIBLE_COUNT + ' Pareto-eligible scenario(s), found ' + s.tradeoff.scenario_ids.length);
    requireTrue(Array.isArray(s.tradeoff.sensitivity_scenario_ids) && s.tradeoff.sensitivity_scenario_ids.length === 3, 'harvest sensitivity ledger is missing');
    requireTrue(Array.isArray(s.tradeoff.allocation_scenario_ids) && s.tradeoff.allocation_scenario_ids.length === 2, 'allocation screening ledger is missing');
    requireTrue(s.tradeoff.allocation_caveat === ALLOCATION_CAVEAT, 'allocation/THLB caveat is missing or changed');
    requireTrue(s.allocation_screening && Array.isArray(s.allocation_screening.pairs) && s.allocation_screening.pairs.length === 2, 'allocation comparison block is missing');
    s.allocation_screening.pairs.forEach(function (pair) {
      requireTrue(pair.harvest_m3 > 0, 'allocation comparison pair has no harvest volume');
      requireTrue(seen.has(pair.observed_scenario_id), 'allocation comparison references missing observed scenario ' + pair.observed_scenario_id);
      requireTrue(seen.has(pair.reallocated_scenario_id), 'allocation comparison references missing reallocated scenario ' + pair.reallocated_scenario_id);
      requireTrue(pair.intensity && pair.intensity['1.0'] && pair.intensity['1.2'], 'allocation comparison intensity screen is incomplete');
      requireTrue(Array.isArray(pair.province_rows) && pair.province_rows.length === 12, 'allocation comparison province rows are incomplete');
    });
    requireTrue(s.tradeoff.canonical_scenario_id === FLEET_SCENARIO_ID, 'canonical scenario is not the fleet-corrected run');
    requireTrue(s.tradeoff.harvest_exogenous_caveat === HARVEST_CAVEAT, 'harvest-exogenous caveat is missing or changed');
    requireTrue(s.tradeoff.feasibility_caveat && s.tradeoff.feasibility_caveat.indexOf('200 Mm3') !== -1, 'feasibility caveat is missing');
    var canonicalCount = s.scenarios.filter(function (sc) { return sc.flags.canonical === true; }).length;
    requireTrue(canonicalCount === 1, 'expected exactly one canonical scenario, found ' + canonicalCount);
    s.tradeoff.scenario_ids.forEach(function (id) {
      requireTrue(seen.has(id), 'trade-off ledger references missing scenario ' + id);
    });

    requireTrue(links && Array.isArray(links.families), 'osecan_links.json families are missing');
    requireTrue(links.families.length === EXPECTED_FAMILY_COUNT, 'expected ' + EXPECTED_FAMILY_COUNT + ' linked source families');
    links.families.forEach(function (f) {
      requireTrue(Array.isArray(f.files) && f.files.length >= 3 && f.files.length % 3 === 0, 'linked family ' + f.family + ' does not have 3 files per scenario');
      f.files.forEach(function (file) {
        requireTrue(file.path && file.sha256 && file.sha256.length === 64, 'bad file record in ' + f.family);
      });
    });
    requireTrue(Array.isArray(links.input_files) && links.input_files.length >= 10, 'input file ledger is incomplete');
    requireTrue(links.validation && links.validation.national_cap_reconciliation, 'national cap validation missing');
    requireTrue(links.validation.national_cap_reconciliation.all_tier_sum_equals_rest === true, 'tier-sum validation failed in source');

    requireTrue(core.harvest && core.harvest.template && core.harvest.reference_paths, 'harvest_basis.json is incomplete');
    requireTrue(core.harvest.template.provinces.length === 13, 'harvest template province count is not 13');
    requireTrue(core.harvest.reference_paths.years.length === 50, 'harvest reference paths are not 50 years');

    requireTrue(supply && Array.isArray(supply.tiers) && supply.tiers.length === 4, 'supply curve must have four tiers');
    var tierSum = supply.tiers.reduce(function (sum, tier) { return sum + Number(tier.incremental_cap_pj); }, 0);
    requireTrue(Math.abs(tierSum - Number(supply.tier_sum_pj)) <= 1e-6, 'supply tier sum does not reconcile');
    requireTrue(supply.reconciliation && supply.reconciliation.all_tier_sum_equals_rest === true, 'supply reconciliation flag is not true');
    requireTrue(supply.reconciliation.years.length === 50, 'supply reconciliation is not 50 years');

    requireTrue(core.landbase && Array.isArray(core.landbase.by_province), 'managed landbase summary is missing');
    requireTrue(core.landbase.caveats && core.landbase.caveats.length >= 2, 'managed landbase caveats are missing');
    requireTrue(core.operable && Array.isArray(core.operable.by_province), 'operable proxy summary is missing');
    requireTrue(core.operable.national && Number.isFinite(Number(core.operable.national.operable_proxy_ha)), 'operable proxy national area is missing');
    requireTrue(core.operable.missing_provinces.length === 2 && core.operable.missing_provinces.indexOf('PE') >= 0 && core.operable.missing_provinces.indexOf('NU') >= 0, 'operable proxy missing provinces must be PE and NU');
    requireTrue(core.operable.by_province.length === 13, 'operable proxy province table is incomplete');
  }

  function validateOutput(output, id) {
    requireTrue(output && output.scenario_id === id, 'output scenario_id mismatch for ' + id);
    var n = output.row_count;
    requireTrue(Number.isInteger(n) && n > 0, 'output row_count is invalid for ' + id);
    ['technology', 'category', 'zone', 'year', 'value_pj'].forEach(function (key) {
      requireTrue(Array.isArray(output[key]) && output[key].length === n, 'output column ' + key + ' has wrong length for ' + id);
    });
    requireTrue(output.units_by_category && typeof output.units_by_category === 'object', 'output units are missing for ' + id);
    var years = new Set();
    var finite = true;
    for (var i = 0; i < n; i += 1) {
      years.add(Number(output.year[i]));
      if (!Number.isFinite(Number(output.value_pj[i]))) finite = false;
      var category = output.category[i];
      requireTrue(typeof output.units_by_category[category] === 'string', 'missing unit for category ' + category + ' in ' + id);
    }
    requireTrue(finite, 'output contains non-finite values for ' + id);
    requireTrue(years.size === 50 && years.has(YEAR_FIRST) && years.has(YEAR_LAST), 'output does not cover the 50-year horizon for ' + id);
    return output;
  }

  async function getOutput(id) {
    if (state.outputs.has(id)) return state.outputs.get(id);
    if (state.outputPromises.has(id)) return state.outputPromises.get(id);
    var promise = loadJSON('outputs/' + id + '.json').then(function (output) {
      var checked = validateOutput(output, id);
      state.outputs.set(id, checked);
      state.outputPromises.delete(id);
      return checked;
    }).catch(function (error) {
      state.outputPromises.delete(id);
      throw error;
    });
    state.outputPromises.set(id, promise);
    return promise;
  }

  function buildCoreState(core) {
    validateCore(core);
    requireTrue(core.zoneNodes && core.zoneNodes.zone_count === 13 && core.zoneNodes.anchor_count === 2 && core.zoneNodes.gap_count === 11, 'zone-node contract mismatch');
    requireTrue(Array.isArray(core.zoneNodes.zones) && core.zoneNodes.zones.length === 13, 'zone-node rows are incomplete');
    validateEconomics(core.economics);
    validateNational(core.national, core.nationalManifest);
    state.economics = core.economics;
    state.national = core.national;
    state.nationalManifest = core.nationalManifest;
    state.core = core;
    core.scenarioById = new Map();
    core.scenarios.scenarios.forEach(function (sc) { core.scenarioById.set(sc.scenario_id, sc); });

    var eligible = [];
    var eligibleIds = new Set();
    core.scenarios.tradeoff.metrics.forEach(function (metric) {
      var sc = core.scenarioById.get(metric.scenario_id);
      if (!sc) return;
      if (sc.flags.publishable && sc.flags.post_fix_emissions && sc.flags.fleet_corrected &&
          sc.flags.tradeoff_eligible &&
          !sc.flags.superseded_for_emissions && !sc.flags.superseded_for_fleet) {
        eligible.push(sc);
        eligibleIds.add(sc.scenario_id);
      }
    });
    state.eligible = eligible;
    state.eligibleIds = eligibleIds;

    var compare = [];
    var compareIds = new Set();
    (core.scenarios.tradeoff.scenario_ids || []).concat(core.scenarios.tradeoff.sensitivity_scenario_ids || []).concat(core.scenarios.tradeoff.allocation_scenario_ids || []).forEach(function (id) {
      var sc = core.scenarioById.get(id);
      if (!sc) {
        state.warnings.push('Explore ledger references missing scenario ' + id + '.');
        return;
      }
      if (!compareIds.has(id)) {
        compare.push(sc);
        compareIds.add(id);
      }
    });
    state.compare = compare;
    state.compareIds = compareIds;

    if (eligible.length !== EXPECTED_ELIGIBLE_COUNT) {
      state.warnings.push('Pareto guard: flag-derived eligible set is ' + eligible.length + ', expected ' + EXPECTED_ELIGIBLE_COUNT + '.');
    }
    core.scenarios.tradeoff.scenario_ids.forEach(function (id) {
      var sc = core.scenarioById.get(id);
      if (!sc || !eligibleIds.has(id)) {
        state.warnings.push('Pareto guard excluded ' + id + ' because its flags are not canonical and Pareto eligible.');
      }
    });

    var defaultId = FLEET_SCENARIO_ID;
    var hash = parseHash();
    applyExploreHash(hash.params);
    var initialYear = parseHashYear(hash.params);
    if (initialYear !== null) state.temporal.year = initialYear;
    if (hash.params.sel) state.mapState.pendingSelection = parseSelectionKey(hash.params.sel);
    var initialTab = hash.tab || 'overview';
    var initialId = hash.id && core.scenarioById.has(hash.id) ? hash.id : defaultId;
    if (!core.scenarioById.has(initialId)) initialId = core.scenarios.scenarios[0].scenario_id;

    renderHeader(core);
    renderFamilies();
    renderZoneGapChips();
    selectScenario(initialId, { silent: true });
    bindRailToggle();
    bindTabs();
    bindMoreMenu();
    bindEconomicsSubtabs();
    activateEconomicsView('national', { silent: true });
    bindDispatchControls();
    bindZonesControls();
    bindTemporalControls();
    bindHashRouting();
    bindExploreControls();
    bindOsecanControls();
    bindRunControls();
    bindAllocationControls();
    renderOsecanStatic();
    renderInputsStatic();
    renderEconomics();
    renderNational();
    activateTab(validTab(initialTab), { silent: true });
    updateHash();
  }

  function renderHeader(core) {
    updateHeaderCounts();
    $('header-eligible-count').textContent = String(state.eligible.length);
    $('header-generated').textContent = 'Contract generated ' + fmtDate(core.scenarios.generated_utc) +
      ' · ' + core.manifest.output_count + ' outputs · ' + fmtBytes(core.manifest.total_bytes) +
      (state.live.sessionRuns.length ? ' · ' + state.live.sessionRuns.length + ' live session run(s)' : '');
    $('footer-contract').textContent = 'Data contract ' + core.scenarios.schema_version + ' · ' +
      core.scenarios.scenarios.length + ' scenarios · ' + state.eligible.length + ' Pareto eligible (canonical 119 Mm³ only) · ' +
      (core.scenarios.tradeoff.sensitivity_scenario_ids || []).length + ' harvest sensitivity/compare excluded (150 conditional, 200 fail) · ' +
      (core.scenarios.tradeoff.allocation_scenario_ids || []).length + ' allocation-LP comparison rows (not Pareto) · canonical ' +
      FLEET_SCENARIO_ID + ' · 2026-11-20 fleet+allocation runs';
  }

  function updateHeaderCounts() {
    if (!state.core) return;
    $('header-scenario-count').textContent = String(state.core.scenarios.scenarios.length + state.live.sessionRuns.length);
  }

  function renderFamilies() {
    var core = state.core;
    var container = $('family-filter');
    var families = core.scenarios.families;
    var html = '<button type="button" class="family-chip is-active" data-family="all">All <sup>' +
      core.scenarios.scenarios.length + '</sup></button>';
    families.forEach(function (f) {
      html += '<button type="button" class="family-chip" data-family="' + esc(f.family) + '" title="' + esc(f.label) + '">' +
        esc(shortFamily(f.family)) + ' <sup>' + f.scenario_count + '</sup></button>';
    });
    container.innerHTML = html;
    updateFamilyChipState();
    container.addEventListener('click', function (event) {
      var button = event.target.closest('button[data-family]');
      if (!button) return;
      state.familyFilter = button.getAttribute('data-family');
      updateFamilyChipState();
      renderScenarioList();
    });
  }

  function updateFamilyChipState() {
    qsa('#family-filter .family-chip').forEach(function (chip) {
      var active = chip.getAttribute('data-family') === state.familyFilter;
      chip.classList.toggle('is-active', active);
      chip.setAttribute('aria-pressed', active ? 'true' : 'false');
    });
  }

  function scenarioMatches(sc) {
    if (state.familyFilter !== 'all' && sc.family !== state.familyFilter) return false;
    var query = state.search.trim().toLowerCase();
    if (!query) return true;
    var haystack = [sc.scenario_id, sc.label, sc.family, shortFamily(sc.family), sc.description, sc.source_run].join(' ').toLowerCase();
    return haystack.indexOf(query) !== -1;
  }

  function setRailCount(text) {
    $('rail-count').textContent = text;
    $('rail-toggle-count').textContent = text;
  }

  function feasibilityClass(status) {
    return status === 'pass' ? 'badge--feas-pass' : (status === 'conditional' ? 'badge--feas-conditional' : 'badge--feas-fail');
  }

  function feasibilityLabel(status) {
    return status === 'pass' ? 'AAC/NFD pass' : (status === 'conditional' ? 'AAC conditional' : 'AAC/NFD fail');
  }

  function feasibilityBadge(sc) {
    if (!sc || !sc.feasibility_status) return '';
    return '<span class="badge ' + feasibilityClass(sc.feasibility_status) + '">' + esc(feasibilityLabel(sc.feasibility_status)) + '</span>';
  }

  function scenarioOrderRank(sc) {
    if (sc.flags && sc.flags.canonical) return 0;
    var match = /(100|119|150|200)/.exec(sc.label + ' ' + sc.scenario_id);
    var order = { 100: 1, 119: 2, 150: 3, 200: 4 };
    return match ? order[match[1]] : 9;
  }

  function scenarioCompare(a, b) {
    var rankDelta = scenarioOrderRank(a) - scenarioOrderRank(b);
    if (rankDelta !== 0) return rankDelta;
    return a.label.localeCompare(b.label, undefined, { numeric: true, sensitivity: 'base' });
  }

  function familyRoleSummary(family) {
    if (!family) return 'session';
    if (family.canonical) return 'canonical';
    if (family.allocation_screening) return 'allocation';
    if (family.family === FLEET_LADDER_FAMILY) return 'sensitivity';
    if (family.superseded_for_emissions) return 'superseded';
    if (family.superseded_for_fleet) return 'pre-fleet';
    if (family.screening_only) return 'screening';
    return 'audit';
  }

  function railGroupExpanded(key, defaultOpen) {
    if (state.search.trim() || state.familyFilter !== 'all') return true;
    if (state.railExpanded[key] !== undefined) return state.railExpanded[key];
    return defaultOpen;
  }

  function railGroupBodyId(key) {
    return 'scenario-group-items-' + String(key).replace(/[^a-z0-9_-]/gi, '-');
  }

  function scenarioBadges(sc) {
    var primary = '';
    if (sc.flags.canonical) primary += '<span class="badge badge--fleet">canonical/base</span>';
    else if (sc.family === FLEET_LADDER_FAMILY) primary += '<span class="badge badge--diag">sensitivity</span>';
    else if (sc.family === ALLOCATION_FAMILY) primary += '<span class="badge badge--allocation">allocation LP</span>';
    primary += feasibilityBadge(sc);

    var audit = '';
    if (!sc.flags.fleet_corrected) audit += '<span class="badge badge--prefleet">pre-fleet</span>';
    if (sc.flags.superseded_for_emissions) audit += '<span class="badge badge--superseded">superseded</span>';
    else if (!sc.flags.post_fix_emissions) audit += '<span class="badge badge--ink">pre-fix</span>';
    if (sc.flags.diagnostic) audit += '<span class="badge badge--diag">diagnostic</span>';
    if (sc.flags.solver && sc.flags.solver !== 'optimal') {
      audit += '<span class="badge badge--solve">' + esc(sc.flags.solver) + '</span>';
    }
    return primary + (audit ? '<span class="s-audit">' + audit + '</span>' : '');
  }

  function railGroupHtml(key, label, count, role, defaultOpen, itemsHtml, hasSelected) {
    var expanded = railGroupExpanded(key, defaultOpen);
    var bodyId = railGroupBodyId(key);
    return '<li class="scenario-group' + (expanded ? ' is-open' : '') +
      (hasSelected ? ' has-selected' : '') + '" data-family="' + esc(key) + '">' +
      '<button type="button" class="scenario-group-toggle" data-rail-group="' + esc(key) + '"' +
        ' aria-expanded="' + (expanded ? 'true' : 'false') + '" aria-controls="' + bodyId + '">' +
        '<span class="scenario-group-title"><span class="scenario-group-name">' + esc(label) +
          '</span><span class="scenario-group-count">' + fmt(count, 0) + '</span></span>' +
        '<span class="scenario-group-role">' + esc(role) + '</span>' +
        '<span class="scenario-group-marker" aria-hidden="true">' + (expanded ? '−' : '+') + '</span>' +
      '</button>' +
      '<ul class="scenario-group-items" id="' + bodyId + '"' + (expanded ? '' : ' hidden') + '>' +
        itemsHtml + '</ul></li>';
  }

  function renderScenarioList() {
    var core = state.core;
    if (!core) return;
    var list = $('scenario-list');
    var scrollTop = list.scrollTop;
    var selectedScenario = core.scenarioById.get(state.selectedId);
    var selectedFamily = selectedScenario ? selectedScenario.family : null;
    var familyByKey = new Map();
    core.scenarios.families.forEach(function (family) { familyByKey.set(family.family, family); });

    var rows = core.scenarios.scenarios.filter(scenarioMatches).sort(scenarioCompare);
    var sessionRows = state.live.sessionRuns.filter(scenarioMatches);

    if (!rows.length && !sessionRows.length) {
      list.innerHTML = '<li class="rail-foot">No scenario matches this filter.</li>';
      setRailCount('0 shown');
      return;
    }

    var grouped = new Map();
    rows.forEach(function (sc) {
      if (!grouped.has(sc.family)) grouped.set(sc.family, []);
      grouped.get(sc.family).push(sc);
    });

    var html = '';
    if (sessionRows.length) {
      var sessionItems = sessionRows.map(function (sc) {
        var selected = sc.scenario_id === state.selectedId;
        var setLabel = sc.constraint_set_id === 'policy_test_v1' ? 'policy draft' : 'screening only';
        return '<li><button type="button" class="scenario-item scenario-item--live' + (selected ? ' is-selected' : '') +
          '" data-scenario-id="' + esc(sc.scenario_id) + '" aria-pressed="' + (selected ? 'true' : 'false') + '">' +
          '<span class="s-label">' + esc(sc.label) + '</span>' +
          '<span class="s-id">' + esc(sc.runId) + '</span>' +
          '<span class="s-badges"><span class="badge badge--family">Session live</span>' +
          '<span class="badge badge--diag">' + esc(setLabel) + '</span>' + feasibilityBadge(sc) +
          '<span class="badge badge--solve">' + esc(sc.flags.solver || 'completed') + '</span></span></button></li>';
      }).join('');
      html += railGroupHtml('session', 'Session runs', sessionRows.length, 'live · session only',
        sessionRows.some(function (sc) { return sc.scenario_id === state.selectedId; }), sessionItems,
        sessionRows.some(function (sc) { return sc.scenario_id === state.selectedId; }));
    }

    core.scenarios.families.forEach(function (family) {
      var groupRows = grouped.get(family.family);
      if (!groupRows || !groupRows.length) return;
      var items = groupRows.map(function (sc) {
        var selected = sc.scenario_id === state.selectedId;
        return '<li><button type="button" class="scenario-item' + (selected ? ' is-selected' : '') +
          '" data-scenario-id="' + esc(sc.scenario_id) + '" aria-pressed="' + (selected ? 'true' : 'false') + '">' +
          '<span class="s-label">' + esc(sc.label) + '</span>' +
          '<span class="s-id">' + esc(sc.scenario_id) + '</span>' +
          '<span class="s-badges">' + scenarioBadges(sc) + '</span></button></li>';
      }).join('');
      html += railGroupHtml(
        family.family,
        shortFamily(family.family),
        groupRows.length,
        familyRoleSummary(family),
        !!(family.canonical || family.family === selectedFamily),
        items,
        family.family === selectedFamily
      );
    });

    list.innerHTML = html;
    list.scrollTop = scrollTop;
    setRailCount((rows.length + sessionRows.length) + ' of ' + (core.scenarios.scenarios.length + state.live.sessionRuns.length) + ' shown');
  }

  function selectScenario(id, options) {
    var core = state.core;
    if (!core) return;
    var sc = core.scenarioById.get(id);
    if (!sc) return;
    var opts = options || {};
    state.selectedId = id;
    state.railExpanded[sc.family] = true;
    renderScenarioList();
    renderOverview();
    updateTabMeta();
    if (!opts.silent) announce('Selected scenario ' + sc.label + ', ' + shortFamily(sc.family));
    if (state.dispatch.chart) state.dispatch.chart.clear();
    if (state.tab === 'dispatch') renderDispatch();
    if (state.tab === 'tradeoff') renderTradeoff();
    if (state.tab === 'explore') renderExplore({ refreshOverlay: false });
    if (state.tab === 'zones') renderZones();
    updateHash();
  }

  function updateTabMeta() {
    var sc = state.core && state.core.scenarioById.get(state.selectedId);
    if (!sc) {
      $('tab-scenario-meta').innerHTML = '';
      return;
    }
    if (sc.liveRun) {
      $('tab-scenario-meta').innerHTML = '<strong>' + esc(sc.label) + '</strong> · live session run · ' +
        esc(sc.constraint_set_id === 'policy_test_v1' ? 'policy draft · policy_grade=false' : 'screening only') +
        ' · ' + esc(feasibilityLabel(sc.feasibility_status));
      return;
    }
    $('tab-scenario-meta').innerHTML = '<strong>' + esc(sc.label) + '</strong> · ' + esc(shortFamily(sc.family)) +
      (sc.flags.fleet_corrected
        ? ' · fleet-corrected · screening only · ' + esc(feasibilityLabel(sc.feasibility_status))
        : (sc.flags.superseded_for_emissions ? ' · superseded · pre-fleet' : ' · pre-fleet model — not comparable'));
  }

  function linkedContextHtml() {
    var sel = state.spatial.selection;
    if (!sel) return '';
    var zoneText = sel.zoneId
      ? 'mapped to C2070 zone ' + sel.zoneId + ' (authoritative anchor; dispatch filter)'
      : 'no documented C2070 zone mapping — dispatch and overview stay national';
    return '<div class="linked-context" role="status">' +
      '<span class="kicker">Spatial selection</span>' +
      '<strong>' + esc(sel.title) + '</strong>' +
      '<span class="linked-zone' + (sel.zoneId ? ' is-mapped' : '') + '">' + esc(zoneText) + '</span>' +
      '<button class="button button--quiet" type="button" data-linked-tab="map">Map</button>' +
      (sel.zoneId ? '<button class="button button--quiet" type="button" data-linked-tab="dispatch">Dispatch · ' + esc(sel.zoneId) + '</button>' : '') +
      '</div>';
  }

  function renderOverview() {
    var core = state.core;
    var sc = core.scenarioById.get(state.selectedId);
    if (!sc) return;
    if (sc.liveRun) {
      renderLiveOverview(sc);
      return;
    }
    var m = sc.metrics;
    var dims = sc.dimensions;
    var eligible = state.eligibleIds.has(sc.scenario_id);
    var superseded = sc.flags.superseded_for_emissions;
    var preFleet = sc.flags.superseded_for_fleet;
    var isLadderSensitivity = sc.family === FLEET_LADDER_FAMILY;
    var isAllocationScreening = sc.family === ALLOCATION_FAMILY;
    var feasibilityCaveat = isAllocationScreening
      ? (sc.feasibility_status === 'conditional'
        ? 'Conditional — LP reallocation is feasible under documented caps, but the 1.0 m³/ha/yr operable-proxy screen fails by 16.296 Mm³ and the 1.2 screen is still 4.492 Mm³ short; the national operable envelope alone clears at 1.2. The proxy is not a THLB.'
        : 'Pass — LP reallocation is feasible under documented caps and both 1.0 and 1.2 m³/ha/yr operable-proxy screens. The proxy is not a THLB.')
      : (sc.feasibility_status === 'fail'
        ? 'AAC/NFD fail — historical/diagnostic only; not admissible and not Pareto eligible.'
        : (sc.feasibility_status === 'conditional'
          ? 'Conditional — national 150 Mm³ bound only; the status-quo provincial mix fails NB/BC and the LP reallocation is conditional on the operable-proxy screen.'
          : 'AAC/NFD pass — national screens only; NB/NS Crown-only tenure caveats apply.'));
    var statusTitle = sc.flags.canonical
      ? 'Fleet-corrected canonical/base · Pareto eligible'
      : (isLadderSensitivity
        ? (sc.feasibility_status === 'fail' ? 'Harvest diagnostic — AAC/NFD fail' : 'Harvest sensitivity — ' + feasibilityLabel(sc.feasibility_status))
        : (isAllocationScreening
          ? 'Allocation screening — ' + feasibilityLabel(sc.feasibility_status) + ' · not Pareto'
          : (preFleet ? FLEET_BANNER_TEXT : 'Historical record')));
    var statusCopy = sc.flags.canonical
      ? 'Canonical 119 Mm³ screening base under the CER 2021 capacity fleet. screening_only=true and policy_grade=false; the only default energy-Pareto case, but not a policy or forecast.'
      : (isLadderSensitivity
        ? 'Sensitivity case on the fleet-corrected harvest ladder. Harvest is exogenous and free; no harvest cost, THLB, or AAC constraint is modeled. ' + feasibilityCaveat + ' Compare only — excluded from the default Pareto.'
        : (isAllocationScreening
          ? 'LP reallocation of the same national harvest total across provinces under documented caps, with the 2024-share L1 objective. Observed rows keep the 2024 mix; this row is the reallocated allocation. Harvest is exogenous and free in the energy objective. ' + feasibilityCaveat + ' Comparison/context only — never Pareto eligible.'
          : 'This run predates the CER 2021 capacity-fleet correction. It remains visible for audit but is excluded from the default trade-off/Pareto ledger and is not comparable with fleet-corrected results.' +
            (superseded ? ' Its emissions factors are also superseded by the emission-factor fix.' : '')));

    var fleetBanner = sc.flags.canonical
      ? '<div class="overview-callout fleet-banner fleet-banner--corrected" role="status"><strong>Fleet-corrected · canonical/base · AAC/NFD pass</strong><br>' +
        'CER 2021 capacity fleet applied. This is the 119 Mm³ canonical screening base: objective ' + fmt(m.objective, 2) +
        ' M$, cumulative emissions ' + fmt(m.emissions_total, 3) + ' Mt CO₂, 2050 emissions ' + fmt(m.emissions_2050, 3) +
        ' Mt CO₂. Screening only — not policy-grade.</div>'
      : (isLadderSensitivity
        ? '<div class="overview-callout fleet-banner fleet-banner--pre" role="status"><strong>' +
          (sc.feasibility_status === 'fail' ? 'Diagnostic only · 200 Mm³ not admissible' : 'Sensitivity · ' + esc(feasibilityLabel(sc.feasibility_status))) +
          '</strong><br>' + esc(feasibilityCaveat) + '<br>' + esc(HARVEST_CAVEAT) + ' Objective ' + fmt(m.objective, 2) +
          ' M$, cumulative emissions ' + fmt(m.emissions_total, 3) + ' Mt CO₂. Not Pareto eligible.</div>'
        : (isAllocationScreening
          ? '<div class="overview-callout fleet-banner fleet-banner--allocation" role="status"><strong>Allocation screening · observed → reallocated · ' + esc(feasibilityLabel(sc.feasibility_status)) + '</strong><br>' +
            'Same national harvest total as the observed case, reallocated across provinces under documented caps. ' + esc(ALLOCATION_CAVEAT) +
            ' Objective ' + fmt(m.objective, 2) + ' M$, cumulative emissions ' + fmt(m.emissions_total, 3) +
            ' Mt CO₂. Comparison/context only; not Pareto eligible.</div>'
          : '<div class="overview-callout fleet-banner fleet-banner--pre" role="status"><strong>' + esc(FLEET_BANNER_TEXT) + '</strong><br>' +
            'This scenario predates the CER 2021 capacity-fleet correction. It is historical audit evidence only: ' +
            'excluded from the canonical trade-off/Pareto ledger and not comparable with fleet-corrected results.</div>'));

    var feasibilityCallout = '<div class="harvest-caveat harvest-caveat--feasibility" role="note"><strong>' +
      esc('Feasibility · ' + feasibilityLabel(sc.feasibility_status)) + '</strong><p>' + esc(feasibilityCaveat) +
      ' 200 Mm³ not admissible under documented AAC/NFD; 150 Mm³ conditional; harvest exogenous; allocation-LP variants are comparison only.</p></div>';

    var html = linkedContextHtml() + fleetBanner + feasibilityCallout + '<div class="scenario-masthead">' +
      '<div>' +
        '<p class="kicker masthead-family">' + esc(sc.family_label) + '</p>' +
        '<h2>' + esc(sc.label) + '</h2>' +
        '<p class="scenario-desc">' + esc(sc.description || 'No scenario description in the committed contract.') + '</p>' +
        '<span class="masthead-id">' + esc(sc.scenario_id) + '</span>' +
        '<div class="masthead-flags">' +
          (sc.flags.fleet_corrected
            ? '<span class="badge badge--fleet">fleet-corrected</span>'
            : '<span class="badge badge--prefleet">' + esc(FLEET_BANNER_TEXT) + '</span>') +
          '<span class="badge ' + (superseded ? 'badge--superseded' : (sc.flags.post_fix_emissions ? 'badge--postfix' : 'badge--ink')) + '">' +
            (superseded ? 'superseded for emissions' : (sc.flags.post_fix_emissions ? 'post-fix emissions' : 'pre-fix emissions')) + '</span>' +
          (sc.flags.publishable ? '<span class="badge badge--postfix">publishable</span>' : '<span class="badge badge--superseded">not publishable</span>') +
          (sc.flags.canonical ? '<span class="badge badge--fleet">canonical/base</span>' : '') +
          (isLadderSensitivity ? '<span class="badge badge--diag">sensitivity</span><span class="badge badge--ink">exogenous harvest</span>' : '') +
          (isAllocationScreening ? '<span class="badge badge--allocation">allocation LP</span><span class="badge badge--ink">observed → reallocated</span>' : '') +
          feasibilityBadge(sc) +
          (sc.feasibility_status === 'fail' ? '<span class="badge badge--diag">diagnostic only</span>' : '') +
          (eligible ? '<span class="badge badge--family">Pareto eligible</span>' : '') +
        '</div>' +
      '</div>' +
      '<div class="masthead-side">' +
        '<div><p class="kicker">Status</p><p class="status-large' + ((superseded || preFleet || isLadderSensitivity || isAllocationScreening) ? ' is-warn' : '') + '">' + statusTitle + '</p></div>' +
        '<p>' + statusCopy + '</p>' +
        '<p class="mono">solver: ' + esc(sc.flags.solver || '—') + '</p>' +
      '</div>' +
    '</div>';

    if (superseded) {
      html += '<div class="overview-callout"><strong>Superseded record</strong><br>' +
        'Shown because flags are part of the ledger. It is excluded from trade-off comparisons; emissions and objective are not current C2070 results.</div>';
    }

    html += '<div class="metric-grid">' +
      metricCard('Objective', fmt(m.objective, 2), 'M$ (million USD)', 'solver objective · lower is cheaper', true) +
      metricCard('Cumulative emissions', fmt(m.emissions_total, 3), 'Mt CO₂', 'sum over 2021—2070', false) +
      metricCard('National BCW 2050', fmt(m.national_bcw_2050, 2), 'PJ fuel', 'national bio supply in 2050', false) +
      metricCard('PWRBCW 2050', fmt(m.pwrbcw_2050, 2), 'PJ electricity', 'BCW power generation in 2050', false) +
      metricCard('Bio share 2050', fmtPct(m.bio_share_2050, 3), 'share of electricity', m.bio_share_basis === 'derived_from_dispatch_2050' ? 'derived from dispatch' : esc(m.bio_share_basis || '—'), false) +
    '</div>';

    var dimRows = Object.keys(dims).map(function (key) {
      return '<div><dt>' + esc(dimensionLabel(key)) + '</dt><dd>' + dimensionValue(key, dims[key]) + '</dd></div>';
    }).join('');

    var flagRows = Object.keys(sc.flags).map(function (key) {
      var value = sc.flags[key];
      var cls = typeof value === 'boolean' ? (value ? ' is-true' : ' is-false') : '';
      return '<span class="flag-pill' + cls + '">' + esc(key) + ': ' + esc(value) + '</span>';
    }).join('');

    html += '<div class="overview-columns">' +
      '<div class="ledger-card"><h3>Dimensions</h3><dl class="dim-list">' + dimRows + '</dl></div>' +
      '<div class="ledger-card"><h3>Flags</h3><div class="flags-list">' + flagRows + '</div>' +
        '<h3 style="margin-top:20px">Source paths</h3><ul class="source-list">' +
          sc.sources.map(function (source) { return '<li>' + esc(source) + '</li>'; }).join('') +
        '</ul></div>' +
    '</div>';
    $('overview-content').innerHTML = html;
  }

  function renderLiveOverview(sc) {
    var m = sc.metrics;
    var dims = sc.dimensions || {};
    var dimRows = Object.keys(dims).map(function (key) {
      return '<div><dt>' + esc(dimensionLabel(key)) + '</dt><dd>' + dimensionValue(key, dims[key]) + '</dd></div>';
    }).join('');
    var flagRows = Object.keys(sc.flags).map(function (key) {
      var value = sc.flags[key];
      var cls = typeof value === 'boolean' ? (value ? ' is-true' : ' is-false') : '';
      return '<span class="flag-pill' + cls + '">' + esc(key) + ': ' + esc(value) + '</span>';
    }).join('');
    var html = linkedContextHtml() + '<div class="scenario-masthead">' +
      '<div>' +
        '<p class="kicker masthead-family">Session run · live screening runner</p>' +
        '<h2>' + esc(sc.label) + '</h2>' +
        '<p class="scenario-desc">' + esc(sc.description) + '</p>' +
        '<span class="masthead-id">' + esc(sc.contract_scenario_id) + ' · run ' + esc(sc.runId) + '</span>' +
        '<div class="masthead-flags">' +
          '<span class="badge badge--diag">' + esc(sc.constraint_set_id === 'policy_test_v1' ? 'policy_test_v1 · draft' : 'screening_only') + '</span>' +
          '<span class="badge badge--superseded">policy_grade=false</span>' +
          feasibilityBadge(sc) +
          '<span class="badge badge--ink">not publishable</span>' +
          '<span class="badge badge--family">live session</span>' +
        '</div>' +
      '</div>' +
      '<div class="masthead-side">' +
        '<div><p class="kicker">Status</p><p class="status-large">' +
          esc(sc.constraint_set_id === 'policy_test_v1' ? 'Draft policy-test run' : 'Screening-only run') + '</p></div>' +
        '<p>' + esc(sc.constraint_set_id === 'policy_test_v1'
          ? 'Generated by the FastAPI runner in this session using the Stage-1 draft policy set. Reserve margin and build caps apply; no transmission, timeslices, curtailment, or unit commitment. Not policy-grade.'
          : 'Generated by the FastAPI runner in this session. No reserve margin, transmission, curtailment, or build-rate constraints; never policy or forecast.') + '</p>' +
        '<p class="mono">solver: ' + esc(m.solver_status || '—') + '</p>' +
      '</div>' +
    '</div>' +
    '<div class="overview-callout"><strong>' +
      esc(sc.constraint_set_id === 'policy_test_v1' ? 'Draft policy test — not policy grade' : 'Screening only — not policy grade') +
      '</strong><br>This run uses constraint set <span class="mono">' + esc(sc.constraint_set_id || 'screening_v0') +
      '</span>. It is visible in the session rail, overview, dispatch, and comparison, but it is not Pareto eligible and is excluded from the canonical ledger.</div>' +
    '<div class="metric-grid">' +
      metricCard('Objective', fmt(m.objective, 2), 'M$ (million USD)', 'solver objective · live run', true) +
      metricCard('Cumulative emissions', fmt(m.emissions_total, 3), 'Mt CO₂', 'sum over 2021—2070', false) +
      metricCard('National BCW 2050', fmt(m.national_bcw_2050, 2), 'PJ fuel', 'national bio supply in 2050', false) +
      metricCard('PWRBCW 2050', fmt(m.pwrbcw_2050, 2), 'PJ electricity', 'BCW power generation in 2050', false) +
      metricCard('Bio share 2050', fmtPct(m.bio_share_2050, 3), 'share of electricity', esc(m.bio_share_basis || 'derived from dispatch'), false) +
    '</div>' +
    '<div class="overview-columns">' +
      '<div class="ledger-card"><h3>Dimensions</h3><dl class="dim-list">' + dimRows + '</dl></div>' +
      '<div class="ledger-card"><h3>Flags</h3><div class="flags-list">' + flagRows + '</div>' +
        '<h3 style="margin-top:20px">Source paths</h3><ul class="source-list">' +
          sc.sources.map(function (source) { return '<li>' + esc(source) + '</li>'; }).join('') +
        '</ul></div>' +
    '</div>';
    $('overview-content').innerHTML = html;
  }

  function metricCard(label, value, unit, context, hero) {
    return '<div class="metric-card' + (hero ? ' metric-card--hero' : '') + '">' +
      '<span class="metric-label">' + esc(label) + '</span>' +
      '<span class="metric-value">' + esc(value) + '</span>' +
      '<span class="metric-unit">' + esc(unit) + '</span>' +
      '<span class="metric-context">' + esc(context) + '</span></div>';
  }

  function dimensionLabel(key) {
    var labels = {
      harvest: 'Harvest basis',
      harvest_m3_per_year: 'Harvest volume',
      carbon_price_usd_per_t: 'Carbon price',
      bio_cost_usd_per_gj: 'Bio cost',
      recovery_fraction: 'Recovery',
      supply_curve: 'Supply curve',
      hydro_mode: 'Hydro mode',
      pwrbio_cap: 'PWRBIO cap',
      nuclear_cap_gw: 'Nuclear cap',
      wind: 'Wind',
      zero_tiers: 'Zero tiers'
    };
    return labels[key] || key.replace(/_/g, ' ');
  }

  function dimensionValue(key, value) {
    if (value === null || value === undefined) return 'not set';
    if (key === 'harvest' && value && typeof value === 'object') {
      return esc(value.level) + ' <span class="mono">· ' + fmt(value.m3_per_year, 0) + ' m³/yr · ' + esc(value.basis) + '</span>';
    }
    if (key === 'harvest_m3_per_year') return '<span class="mono">' + fmt(value / 1e6, 2) + ' Mm³/yr (' + fmt(value, 0) + ' m³/yr)</span>';
    if (key === 'carbon_price_usd_per_t') return '<span class="mono">$' + fmt(value, 2) + ' / t CO₂</span>';
    if (key === 'bio_cost_usd_per_gj') return '<span class="mono">$' + fmt(value, 2) + ' / GJ</span>';
    if (key === 'recovery_fraction') return '<span class="mono">' + fmtPct(value, 0) + ' (' + fmt(value, 2) + ')</span>';
    if (key === 'nuclear_cap_gw') return '<span class="mono">' + fmt(value, 2) + ' GW</span>';
    if (key === 'wind' && typeof value === 'object') {
      return esc('cap ' + (value.cap || 'none') + ' · integration ' + (value.integration_limit == null ? '—' : value.integration_limit) +
        ' · $' + fmt(value.cost_usd_per_gj, 2) + '/GJ');
    }
    if (key === 'pwrbio_cap' && typeof value === 'object') {
      return esc(Object.keys(value).map(function (k) { return k + ': ' + value[k]; }).join(' · '));
    }
    if (Array.isArray(value)) return value.length ? esc(value.join(', ')) : 'none';
    if (typeof value === 'object') {
      return esc(Object.keys(value).map(function (k) { return k + ': ' + value[k]; }).join(' · '));
    }
    return esc(String(value));
  }

  function validTab(tab) {
    return ['overview', 'dispatch', 'tradeoff', 'explore', 'map', 'facilities', 'yield-curves', 'zones', 'economics', 'osecan', 'run', 'inputs'].indexOf(tab) !== -1 ? tab : 'overview';
  }

  function validEconomicsView(view) {
    return view === 'bc' ? 'bc' : 'national';
  }

  function activateEconomicsView(view, options) {
    var opts = options || {};
    state.economicsView = validEconomicsView(view);
    qsa('.economics-subtab').forEach(function (button) {
      var active = button.getAttribute('data-economics-view') === state.economicsView;
      button.classList.toggle('is-active', active);
      button.setAttribute('aria-selected', active ? 'true' : 'false');
      button.tabIndex = active ? 0 : -1;
      if (active && opts.focus) button.focus();
    });
    qsa('.economics-view').forEach(function (section) {
      section.hidden = section.id !== 'economics-view-' + state.economicsView;
    });
    if (state.tab === 'economics' && state.economicsView === 'bc') {
      renderEconomics();
      window.requestAnimationFrame(function () {
        if (state.economicsChart) state.economicsChart.resize();
      });
    }
    if (!opts.silent) announce('Opened ' + state.economicsView + ' economics view.');
  }

  function activateTab(tab, options) {
    var opts = options || {};
    state.tab = validTab(tab);
    var appShell = document.querySelector('.app-shell');
    if (appShell) appShell.classList.toggle('is-yield-focus', state.tab === 'yield-curves');
    closeMoreMenu();
    var moreActive = SECONDARY_TABS.indexOf(state.tab) !== -1;
    qsa('.tab[data-tab]').forEach(function (button) {
      var active = button.getAttribute('data-tab') === state.tab;
      button.classList.toggle('is-active', active);
      button.setAttribute('aria-selected', active ? 'true' : 'false');
      button.tabIndex = active ? 0 : -1;
      if (active && opts.focus) button.focus();
    });
    var moreTab = $('tab-more');
    if (moreTab) {
      moreTab.classList.toggle('is-active', moreActive);
      moreTab.tabIndex = 0;
      moreTab.textContent = moreActive ? 'More · ' + MORE_TAB_LABELS[state.tab] : 'More';
      moreTab.setAttribute(
        'aria-label',
        moreActive ? 'More views, current: ' + MORE_TAB_LABELS[state.tab] : 'More views'
      );
      if (moreActive) moreTab.setAttribute('aria-current', 'page');
      else moreTab.removeAttribute('aria-current');
      if (moreActive && opts.focus) moreTab.focus();
    }
    qsa('.tab-more-item').forEach(function (item) {
      var active = item.getAttribute('data-tab') === state.tab;
      item.classList.toggle('is-active', active);
      if (active) item.setAttribute('aria-current', 'page');
      else item.removeAttribute('aria-current');
    });
    qsa('.panel').forEach(function (panel) {
      var active = panel.id === 'panel-' + state.tab;
      panel.hidden = !active;
      panel.classList.toggle('is-active', active);
    });
    if (state.tab === 'dispatch') renderDispatch();
    if (state.tab === 'tradeoff') renderTradeoff();
    if (state.tab === 'explore') renderExplore();
    if (state.tab === 'map') { initMap(); renderBreadcrumb(); renderSelectionPanel(); }
    if (state.tab === 'facilities') initFacilities();
    if (state.tab === 'yield-curves') initYieldCurves();
    if (state.tab === 'zones') renderZones();
    if (state.tab === 'economics') {
      renderEconomics();
      renderNational();
    }
    if (state.tab === 'overview' && state.core) renderOverview();
    if (state.tab === 'osecan') renderOsecan();
    if (state.tab === 'run') renderRunMode();
    if (state.tab === 'inputs') renderInputsCharts();
    window.requestAnimationFrame(function () {
      if (state.tab === 'dispatch' && state.dispatch.chart) state.dispatch.chart.resize();
      if (state.tab === 'tradeoff' && state.tradeoffChart) state.tradeoffChart.resize();
      if (state.tab === 'explore') {
        if (state.paretoChart) state.paretoChart.resize();
        if (state.compareChart) state.compareChart.resize();
      }
      if (state.tab === 'inputs' && state.harvestChart) state.harvestChart.resize();
      if (state.tab === 'economics' && state.economicsView === 'bc' && state.economicsChart) {
        state.economicsChart.resize();
      }
      if (state.tab === 'map' && state.mapState.map) state.mapState.map.resize();
      if (state.tab === 'facilities' && state.facilities.map) state.facilities.map.resize();
      if (state.tab === 'yield-curves' && state.yieldCurves.chart) state.yieldCurves.chart.resize();
    });
    if (!opts.silent) {
      updateHash();
      announce('Opened ' + state.tab + ' view.');
    }
  }

  function bindRailToggle() {
    var rail = $('scenario-navigator');
    var toggle = $('rail-toggle');
    if (!rail || !toggle) return;
    toggle.addEventListener('click', function () {
      var open = rail.classList.toggle('is-open');
      toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
    });
    var media = window.matchMedia(MOBILE_RAIL_QUERY);
    var collapseOnDesktop = function () {
      if (media.matches) return;
      rail.classList.remove('is-open');
      toggle.setAttribute('aria-expanded', 'false');
    };
    if (media.addEventListener) media.addEventListener('change', collapseOnDesktop);
    else media.addListener(collapseOnDesktop);
  }

  function toggleRailGroup(toggle) {
    var key = toggle.getAttribute('data-rail-group');
    var expanded = toggle.getAttribute('aria-expanded') !== 'true';
    state.railExpanded[key] = expanded;
    toggle.setAttribute('aria-expanded', expanded ? 'true' : 'false');
    var marker = toggle.querySelector('.scenario-group-marker');
    if (marker) marker.textContent = expanded ? '−' : '+';
    var group = toggle.closest('.scenario-group');
    if (group) group.classList.toggle('is-open', expanded);
    var body = document.getElementById(toggle.getAttribute('aria-controls'));
    if (body) body.hidden = !expanded;
  }

  function bindEconomicsSubtabs() {
    qsa('.economics-subtab').forEach(function (button) {
      button.addEventListener('click', function () {
        activateEconomicsView(button.getAttribute('data-economics-view'));
      });
      button.addEventListener('keydown', function (event) {
        if (event.key !== 'ArrowRight' && event.key !== 'ArrowLeft' && event.key !== 'Home' && event.key !== 'End') return;
        event.preventDefault();
        var tabs = qsa('.economics-subtab');
        var index = tabs.indexOf(button);
        if (event.key === 'ArrowRight') index = (index + 1) % tabs.length;
        if (event.key === 'ArrowLeft') index = (index - 1 + tabs.length) % tabs.length;
        if (event.key === 'Home') index = 0;
        if (event.key === 'End') index = tabs.length - 1;
        activateEconomicsView(tabs[index].getAttribute('data-economics-view'), { focus: true });
      });
    });
    var drilldown = $('national-drilldown');
    if (!drilldown || drilldown.dataset.exclusive === 'true') return;
    drilldown.dataset.exclusive = 'true';
    drilldown.addEventListener('toggle', function (event) {
      var opened = event.target;
      if (!opened.open || !opened.matches('details.national-province-card')) return;
      qsa('details.national-province-card', drilldown).forEach(function (card) {
        if (card !== opened) card.open = false;
      });
    }, true);
  }

  function bindTabs() {
    qsa('.tab[data-tab]').forEach(function (button) {
      button.addEventListener('click', function () {
        activateTab(button.getAttribute('data-tab'));
      });
    });
    qsa('.tab').forEach(function (button) {
      button.addEventListener('keydown', function (event) {
        if (event.key !== 'ArrowRight' && event.key !== 'ArrowLeft' && event.key !== 'Home' && event.key !== 'End') return;
        event.preventDefault();
        var tabs = qsa('.tab').filter(function (item) { return item.offsetParent !== null; });
        var index = tabs.indexOf(button);
        if (event.key === 'ArrowRight') index = (index + 1) % tabs.length;
        if (event.key === 'ArrowLeft') index = (index - 1 + tabs.length) % tabs.length;
        if (event.key === 'Home') index = 0;
        if (event.key === 'End') index = tabs.length - 1;
        var target = tabs[index];
        if (!target) return;
        activateTab(target.getAttribute('data-tab'), { focus: true });
      });
    });
    var search = $('scenario-search');
    search.addEventListener('input', function () {
      state.search = search.value;
      renderScenarioList();
      updateFamilyChipState();
    });
    $('scenario-list').addEventListener('click', function (event) {
      var groupToggle = event.target.closest('button.scenario-group-toggle');
      if (groupToggle) {
        toggleRailGroup(groupToggle);
        return;
      }
      var button = event.target.closest('button[data-scenario-id]');
      if (!button) return;
      selectScenario(button.getAttribute('data-scenario-id'));
    });
    document.addEventListener('click', function (event) {
      var link = event.target.closest('[data-linked-tab]');
      if (!link) return;
      var tab = link.getAttribute('data-linked-tab');
      if (tab !== 'map' && tab !== 'dispatch') return;
      activateTab(tab);
    });
  }

  function moreMenuItems() {
    return qsa('.tab-more-item');
  }

  function moreMenuIsOpen() {
    var menu = $('tab-more-menu');
    return !!(menu && !menu.hidden);
  }

  function openMoreMenu(focusIndex) {
    var menu = $('tab-more-menu');
    var button = $('tab-more');
    if (!menu || !button) return;
    menu.hidden = false;
    button.setAttribute('aria-expanded', 'true');
    button.classList.add('is-open');
    var items = moreMenuItems();
    var index = typeof focusIndex === 'number' ? focusIndex : -1;
    if (index < 0) {
      index = items.findIndex(function (item) {
        return item.getAttribute('data-tab') === state.tab;
      });
    }
    if (index < 0) index = 0;
    if (items[index]) items[index].focus();
  }

  function closeMoreMenu(options) {
    var opts = options || {};
    var menu = $('tab-more-menu');
    var button = $('tab-more');
    if (menu) menu.hidden = true;
    if (button) {
      button.setAttribute('aria-expanded', 'false');
      button.classList.remove('is-open');
    }
    if (opts.returnFocus && button) button.focus();
  }

  function toggleMoreMenu() {
    if (moreMenuIsOpen()) closeMoreMenu();
    else openMoreMenu();
  }

  function bindMoreMenu() {
    var button = $('tab-more');
    var menu = $('tab-more-menu');
    if (!button || !menu) return;

    button.addEventListener('click', function (event) {
      event.preventDefault();
      toggleMoreMenu();
    });

    button.addEventListener('keydown', function (event) {
      if (event.key === 'ArrowDown') {
        event.preventDefault();
        openMoreMenu(0);
        return;
      }
      if (event.key === 'ArrowUp') {
        event.preventDefault();
        openMoreMenu(moreMenuItems().length - 1);
        return;
      }
      if (event.key === 'Escape') {
        event.preventDefault();
        closeMoreMenu({ returnFocus: true });
      }
    });

    menu.addEventListener('keydown', function (event) {
      var items = moreMenuItems();
      var index = items.indexOf(document.activeElement);
      if (event.key === 'Escape') {
        event.preventDefault();
        closeMoreMenu({ returnFocus: true });
        return;
      }
      if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
        event.preventDefault();
        var next = event.key === 'ArrowDown' ? index + 1 : index - 1;
        if (next < 0) next = items.length - 1;
        if (next >= items.length) next = 0;
        if (items[next]) items[next].focus();
        return;
      }
      if (event.key === 'Home' || event.key === 'End') {
        event.preventDefault();
        var edge = event.key === 'Home' ? 0 : items.length - 1;
        if (items[edge]) items[edge].focus();
      }
    });

    moreMenuItems().forEach(function (item) {
      item.addEventListener('click', function () {
        activateTab(item.getAttribute('data-tab'));
        closeMoreMenu({ returnFocus: true });
      });
    });

    document.addEventListener('click', function (event) {
      if (!moreMenuIsOpen()) return;
      if (event.target.closest && event.target.closest('#tab-more, #tab-more-menu')) return;
      closeMoreMenu();
    });

    document.addEventListener('focusin', function (event) {
      if (!moreMenuIsOpen()) return;
      if (event.target.closest && event.target.closest('#tab-more, #tab-more-menu')) return;
      closeMoreMenu();
    });
  }

  function bindHashRouting() {
    window.addEventListener('hashchange', function () {
      if (!state.core) return;
      var hash = parseHash();
      var tab = validTab(hash.tab);
      if (hash.id && state.core.scenarioById.has(hash.id) && hash.id !== state.selectedId) {
        selectScenario(hash.id, { silent: true });
      }
      if (tab !== state.tab) activateTab(tab, { silent: true });
      var year = parseHashYear(hash.params);
      if (year !== null && year !== state.temporal.year) {
        setTemporalYear(year, { skipHash: true });
      }
      if (tab === 'map') {
        if (hash.params.sel) applySpatialHash(hash.params, { duration: 0 });
        else if (state.spatial.selection) clearSpatialSelection({ skipHash: true, fit: false, silent: true });
      }
    });
  }

  function parseHashQuery(query) {
    var out = {};
    query.split('&').forEach(function (pair) {
      if (!pair) return;
      var split = pair.indexOf('=');
      var key = split === -1 ? pair : pair.slice(0, split);
      var value = split === -1 ? '' : pair.slice(split + 1);
      try { out[decodeURIComponent(key)] = decodeURIComponent(value); } catch (error) { /* ignore malformed pair */ }
    });
    return out;
  }

  function parseHash() {
    var raw = window.location.hash.replace(/^#/, '');
    if (!raw) return { tab: null, id: null, params: {} };
    var query = '';
    var split = raw.indexOf('?');
    if (split !== -1) {
      query = raw.slice(split + 1);
      raw = raw.slice(0, split);
    }
    var parts = raw.split('/');
    var id = null;
    if (parts[1]) {
      try { id = decodeURIComponent(parts[1]); } catch (error) { id = parts[1]; }
    }
    return { tab: parts[0] || null, id: id, params: parseHashQuery(query) };
  }

  function applyExploreHash(params) {
    if (!params || !state.core) return;
    if (params.brush) {
      params.brush.split(';').forEach(function (chunk) {
        var pieces = chunk.split(':');
        if (pieces.length !== 3) return;
        var axis = PC_AXIS_BY_ID[pieces[0]];
        if (!axis) return;
        var min = finiteOrNull(pieces[1]);
        var max = finiteOrNull(pieces[2]);
        if (min === null || max === null || min > max) return;
        state.explore.brushes[axis.id] = { min: min, max: max };
      });
    }
    var selected = [params.px, params.py, params.pz];
    if (selected.every(function (id) { return id && PARETO_BY_ID[id]; }) && new Set(selected).size === 3) {
      state.explore.pareto = { x: selected[0], y: selected[1], z: selected[2] };
    }
    if (params.a && state.core.scenarioById.has(params.a)) state.explore.compare.a = params.a;
    if (params.b && state.core.scenarioById.has(params.b)) state.explore.compare.b = params.b;
    if (params.ov === '1') state.explore.overlay = true;
    if (params.en === 'fuel' || params.en === 'electricity') state.explore.energy = params.en;
  }

  function parseHashYear(params) {
    if (!params || !params.y) return null;
    var year = Number(params.y);
    if (!Number.isInteger(year) || year < YEAR_FIRST || year > YEAR_LAST) return null;
    return year;
  }

  function selectionHashKey() {
    var sel = state.spatial.selection;
    if (!sel) return null;
    return sel.kind + ':' + sel.id;
  }

  function parseSelectionKey(value) {
    if (!value) return null;
    var split = value.indexOf(':');
    if (split <= 0 || split === value.length - 1) return null;
    return { kind: value.slice(0, split), id: value.slice(split + 1) };
  }

  function applySpatialHash(params, options) {
    if (!params || !state.core) return;
    if (!params.sel) {
      if (state.spatial.selection) clearSpatialSelection({ skipHash: true, fit: false });
      return;
    }
    var parsed = parseSelectionKey(params.sel);
    if (!parsed) return;
    var data = state.mapState.data;
    if (!data) {
      state.mapState.pendingSelection = parsed;
      return;
    }
    restoreSelection(parsed, options || {});
  }

  function exploreHashQuery() {
    var parts = [];
    var brushed = PC_AXES.filter(function (axis) { return state.explore.brushes[axis.id]; });
    if (brushed.length) {
      parts.push('brush=' + encodeURIComponent(brushed.map(function (axis) {
        var brush = state.explore.brushes[axis.id];
        return axis.id + ':' + brush.min + ':' + brush.max;
      }).join(';')));
    }
    parts.push('px=' + encodeURIComponent(state.explore.pareto.x));
    parts.push('py=' + encodeURIComponent(state.explore.pareto.y));
    parts.push('pz=' + encodeURIComponent(state.explore.pareto.z));
    if (state.explore.compare.a) parts.push('a=' + encodeURIComponent(state.explore.compare.a));
    if (state.explore.compare.b) parts.push('b=' + encodeURIComponent(state.explore.compare.b));
    if (state.explore.overlay) parts.push('ov=1');
    if (state.explore.energy !== 'electricity') parts.push('en=' + encodeURIComponent(state.explore.energy));
    return parts.join('&');
  }

  function updateHash() {
    if (!state.core) return;
    var next = '#' + state.tab + '/' + encodeURIComponent(state.selectedId || '');
    var params = [];
    if (state.tab === 'explore') {
      var explore = exploreHashQuery();
      if (explore) params.push(explore);
    }
    if (state.tab === 'map') {
      var key = selectionHashKey();
      if (!key && state.mapState.pendingSelection) key = state.mapState.pendingSelection.kind + ':' + state.mapState.pendingSelection.id;
      if (key) params.push('sel=' + encodeURIComponent(key));
      params.push('y=' + state.temporal.year);
    } else if (state.tab === 'dispatch') {
      params.push('y=' + state.temporal.year);
    } else if (state.temporal.year !== TEMPORAL_DEFAULT) {
      params.push('y=' + state.temporal.year);
    }
    if (params.length) next += '?' + params.join('&');
    if (window.location.hash !== next) {
      try { window.history.replaceState(null, '', next); } catch (error) { /* file:// may refuse */ }
    }
  }

  /* ---------------- Shared temporal control ---------------- */

  function temporalSlider() { return $('year-global'); }

  function bindTemporalControls() {
    var slider = temporalSlider();
    if (!slider) return;
    slider.value = String(state.temporal.year);
    slider.addEventListener('input', function () {
      setTemporalYear(Number(slider.value), { source: 'slider' });
    });
    var play = $('year-play');
    if (play) play.addEventListener('click', toggleTemporalPlay);
    var reset = $('year-reset');
    if (reset) reset.addEventListener('click', function () {
      stopTemporalPlay();
      setTemporalYear(TEMPORAL_DEFAULT, { source: 'reset' });
    });
    updateTemporalUI();
    updateMapYearGauge();
  }

  function stopTemporalPlay() {
    if (state.temporal.timer) window.clearInterval(state.temporal.timer);
    state.temporal.timer = null;
    state.temporal.playing = false;
    updateTemporalUI();
  }

  function toggleTemporalPlay() {
    if (state.temporal.playing) {
      stopTemporalPlay();
      announce('Year playback paused at ' + state.temporal.year + '.');
      return;
    }
    if (state.temporal.year >= YEAR_LAST) setTemporalYear(YEAR_FIRST, { source: 'play' });
    state.temporal.playing = true;
    updateTemporalUI();
    announce('Playing years from ' + state.temporal.year + '.');
    state.temporal.timer = window.setInterval(function () {
      var next = state.temporal.year + 1;
      if (next > YEAR_LAST) {
        stopTemporalPlay();
        return;
      }
      setTemporalYear(next, { source: 'play' });
      if (next === YEAR_LAST) stopTemporalPlay();
    }, 620);
  }

  function ensureDispatchWindowIncludes(year) {
    var min = $('year-min');
    var max = $('year-max');
    if (!min || !max) return;
    var changed = false;
    if (year < state.dispatch.from) {
      state.dispatch.from = year;
      min.value = String(year);
      changed = true;
    }
    if (year > state.dispatch.to) {
      state.dispatch.to = year;
      max.value = String(year);
      changed = true;
    }
    if (!changed) return;
    $('year-min-out').textContent = String(state.dispatch.from);
    $('year-max-out').textContent = String(state.dispatch.to);
    $('year-range-label').textContent = state.dispatch.from + '—' + state.dispatch.to;
    if (state.dispatch.processed) renderDispatchChart();
  }

  function setTemporalYear(year, options) {
    var opts = options || {};
    var next = Math.max(YEAR_FIRST, Math.min(YEAR_LAST, Math.round(Number(year))));
    if (!Number.isFinite(next)) return;
    state.temporal.year = next;
    var slider = temporalSlider();
    if (slider && Number(slider.value) !== next) slider.value = String(next);
    if (opts.expandWindow !== false) ensureDispatchWindowIncludes(next);
    updateTemporalUI();
    updateMapYearGauge();
    updateDispatchYearGuide();
    renderDispatchSnapshot();
    if (!opts.skipHash) updateHash();
  }

  function updateTemporalUI() {
    var readout = $('year-global-out');
    if (readout) readout.textContent = String(state.temporal.year);
    var play = $('year-play');
    if (play) {
      play.classList.toggle('is-playing', state.temporal.playing);
      play.setAttribute('aria-pressed', state.temporal.playing ? 'true' : 'false');
      play.setAttribute('aria-label', state.temporal.playing ? 'Pause year playback' : 'Play years');
      play.textContent = state.temporal.playing ? '❚❚' : '▶';
    }
    var note = $('year-window-note');
    if (note) {
      var inside = state.temporal.year >= state.dispatch.from && state.temporal.year <= state.dispatch.to;
      note.textContent = 'window ' + state.dispatch.from + '—' + state.dispatch.to;
      note.classList.toggle('is-outside', !inside);
      if (!inside) note.textContent += ' · year outside window';
    }
  }

  function updateMapYearGauge() {
    var dot = $('map-year-gauge-dot');
    var label = $('map-year-gauge-label');
    if (!dot || !label) return;
    var fraction = (state.temporal.year - YEAR_FIRST) / (YEAR_LAST - YEAR_FIRST);
    dot.style.bottom = (fraction * 100).toFixed(2) + '%';
    label.textContent = String(state.temporal.year);
    var gauge = $('map-year-gauge');
    if (gauge) gauge.setAttribute('aria-label', 'Shared year ' + state.temporal.year);
  }

  function technologyFamily(technology) {
    if (/^PWRHYD/.test(technology)) return 'HYD';
    if (/^PWRWND/.test(technology)) return 'WND';
    if (/^PWRSOL/.test(technology)) return 'SOL';
    if (/^PWRBIO/.test(technology)) return 'BIO';
    if (/^PWRBCW/.test(technology)) return 'BCW';
    if (/^PWRNGS/.test(technology)) return 'NGS';
    if (/^PWRURN/.test(technology)) return 'URN';
    if (/^PWRCOA|^COA/.test(technology)) return 'COA';
    if (/^SUPBCW/.test(technology)) return 'BCW';
    if (/^RNWBIO/.test(technology)) return 'BIO';
    return 'other';
  }

  function categorySelection(output, energy) {
    var categories = Array.from(new Set(output.category));
    if (energy === 'electricity') {
      var hasDispatch = categories.indexOf('dispatch') !== -1;
      var powerCategories = categories.filter(function (category) { return category.indexOf('power_') === 0; });
      if (hasDispatch) {
        return {
          categories: ['dispatch'],
          unit: output.units_by_category.dispatch,
          label: 'dispatch',
          note: powerCategories.length ? 'dispatch aggregate used; power_* detail not added (double-count guard).' : 'aggregate dispatch table.'
        };
      }
      if (powerCategories.length) {
        var units = Array.from(new Set(powerCategories.map(function (category) { return output.units_by_category[category]; })));
        requireTrue(units.length === 1, 'power_* categories mix units in ' + output.scenario_id);
        return {
          categories: powerCategories,
          unit: units[0],
          label: powerCategories.join(' + '),
          note: 'detail power_* categories (no aggregate dispatch table).'
        };
      }
      return null;
    }

    var hasSupply = categories.indexOf('supply') !== -1;
    var supplyCategories = categories.filter(function (category) {
      return category === 'bio_supply' || category.indexOf('supply_') === 0;
    });
    if (hasSupply) {
      return {
        categories: ['supply'],
        unit: output.units_by_category.supply,
        label: 'supply',
        note: supplyCategories.length ? 'aggregate supply used; supply_* detail not added (double-count guard).' : 'aggregate fuel supply table.'
      };
    }
    if (supplyCategories.length) {
      var fuelUnits = Array.from(new Set(supplyCategories.map(function (category) { return output.units_by_category[category]; })));
      requireTrue(fuelUnits.length === 1, 'fuel categories mix units in ' + output.scenario_id);
      return {
        categories: supplyCategories,
        unit: fuelUnits[0],
        label: supplyCategories.join(' + '),
        note: 'detail fuel categories (no aggregate supply table).'
      };
    }
    return null;
  }

  function processDispatch(output, energy) {
    var selection = categorySelection(output, energy);
    if (!selection) return null;
    var categorySet = new Set(selection.categories);
    var rows = [];
    var zones = new Set();
    for (var i = 0; i < output.row_count; i += 1) {
      if (!categorySet.has(output.category[i])) continue;
      var zone = output.zone[i];
      zones.add(zone);
      rows.push({
        year: Number(output.year[i]),
        zone: zone,
        family: technologyFamily(output.technology[i]),
        value: Number(output.value_pj[i])
      });
    }
    if (!rows.length) return null;
    var zoneList = Array.from(zones);
    var canonical = C2070_ZONES.filter(function (zone) { return zoneList.indexOf(zone) !== -1; });
    var extras = zoneList.filter(function (zone) { return zone !== 'CAN' && canonical.indexOf(zone) === -1; }).sort();
    var hasCan = zoneList.indexOf('CAN') !== -1;
    var allLabel = hasCan
      ? 'National (CAN aggregate)'
      : (canonical.length === 13 ? 'All 13 C2070 zones' : 'All ' + zoneList.filter(function (z) { return z !== 'CAN'; }).length + ' reporting zones');
    return {
      rows: rows,
      selection: selection,
      zones: canonical.concat(extras),
      hasCan: hasCan,
      allLabel: allLabel,
      unit: selection.unit
    };
  }

  function filterDispatchRows(processed, zone) {
    if (!processed) return [];
    if (zone === 'ALL') {
      if (processed.hasCan) return processed.rows.filter(function (row) { return row.zone === 'CAN'; });
      return processed.rows;
    }
    return processed.rows.filter(function (row) { return row.zone === zone; });
  }

  function renderZoneOptions(processed) {
    var select = $('dispatch-zone');
    if (!processed) {
      select.innerHTML = '<option value="ALL">No reporting zones</option>';
      if (!state.dispatch.zone) state.dispatch.zone = 'ALL';
      return;
    }
    var options = ['<option value="ALL">' + esc(processed.allLabel) + '</option>'];
    processed.zones.forEach(function (zone) {
      options.push('<option value="' + esc(zone) + '">Zone ' + esc(zone) + '</option>');
    });
    select.innerHTML = options.join('');
    var valid = state.dispatch.zone === 'ALL' || processed.zones.indexOf(state.dispatch.zone) !== -1;
    if (!valid) state.dispatch.zone = 'ALL';
    select.value = state.dispatch.zone;
  }

  function bindDispatchControls() {
    qsa('input[name="energy-ledger"]').forEach(function (radio) {
      radio.addEventListener('change', function () {
        if (!radio.checked) return;
        state.dispatch.energy = radio.value;
        state.dispatch.zone = 'ALL';
        renderDispatch();
      });
    });
    $('dispatch-zone').addEventListener('change', function (event) {
      state.dispatch.zone = event.target.value;
      renderDispatchChart();
    });
    var min = $('year-min');
    var max = $('year-max');
    function onRange() {
      var a = Number(min.value);
      var b = Number(max.value);
      if (a > b) {
        if (document.activeElement === min) { b = a; max.value = String(b); }
        else { a = b; min.value = String(a); }
      }
      state.dispatch.from = a;
      state.dispatch.to = b;
      $('year-min-out').textContent = String(a);
      $('year-max-out').textContent = String(b);
      $('year-range-label').textContent = a + '—' + b;
      updateTemporalUI();
      renderDispatchChart();
    }
    min.addEventListener('input', onRange);
    max.addEventListener('input', onRange);
  }

  async function renderDispatch() {
    if (!state.core || !state.selectedId) return;
    var token = ++state.dispatch.token;
    var loading = $('dispatch-loading');
    var empty = $('dispatch-empty');
    loading.hidden = false;
    empty.hidden = true;
    var output;
    try {
      output = await getOutput(state.selectedId);
    } catch (error) {
      if (token !== state.dispatch.token) return;
      loading.hidden = true;
      empty.hidden = false;
      if (state.dispatch.chart) state.dispatch.chart.clear();
      empty.innerHTML = '<div><strong>Output unavailable for this scenario.</strong><br>' + esc(error.message) + '</div>';
      $('dispatch-source-note').textContent = 'No dispatch rendered — output contract check failed.';
      return;
    }
    if (token !== state.dispatch.token) return;
    var processed;
    try {
      processed = processDispatch(output, state.dispatch.energy);
    } catch (error) {
      if (token !== state.dispatch.token) return;
      loading.hidden = true;
      empty.hidden = false;
      if (state.dispatch.chart) state.dispatch.chart.clear();
      empty.innerHTML = '<div><strong>Category guard tripped.</strong><br>' + esc(error.message) + '</div>';
      return;
    }
    loading.hidden = true;
    state.dispatch.processed = processed;
    renderZoneOptions(processed);
    if (state.spatial.mappedZone) {
      if (processed.zones.indexOf(state.spatial.mappedZone) === -1) state.dispatch.zone = 'ALL';
      else state.dispatch.zone = state.spatial.mappedZone;
      renderZoneOptions(processed);
    }
    if (state.tab === 'map') renderSelectionPanel();
    if (!processed) {
      empty.hidden = false;
      empty.innerHTML = '<div><strong>No ' + state.dispatch.energy + ' ledger in this scenario.</strong><br>' +
        'This output contains only the other energy category. Switch ledger or select another scenario; categories are never summed across units.</div>';
      if (state.dispatch.chart) { state.dispatch.chart.clear(); }
      $('dispatch-source-note').textContent = 'No rows in the selected energy ledger.';
      $('dispatch-legend').innerHTML = '';
      return;
    }
    empty.hidden = true;
    renderDispatchChart();
  }

  function renderDispatchChart() {
    var processed = state.dispatch.processed;
    if (!processed) return;
    var container = $('dispatch-chart');
    if (!window.echarts) {
      $('dispatch-empty').hidden = false;
      $('dispatch-empty').innerHTML = '<div><strong>ECharts failed to load.</strong><br>Check vendor/echarts.min.js.</div>';
      return;
    }
    var rows = filterDispatchRows(processed, state.dispatch.zone);
    var from = state.dispatch.from;
    var to = state.dispatch.to;
    rows = rows.filter(function (row) { return row.year >= from && row.year <= to; });
    if (!rows.length) {
      if (state.dispatch.chart) state.dispatch.chart.clear();
      $('dispatch-empty').hidden = false;
      $('dispatch-empty').innerHTML = '<div><strong>No rows in this window.</strong><br>Widen the year range or choose another zone.</div>';
      return;
    }
    $('dispatch-empty').hidden = true;
    if (!state.dispatch.chart) state.dispatch.chart = window.echarts.init(container, null, { renderer: 'canvas' });

    var years = [];
    for (var year = from; year <= to; year += 1) years.push(year);
    var familyTotals = {};
    TECH_FAMILIES.forEach(function (family) { familyTotals[family.id] = years.map(function () { return 0; }); });
    var yearIndex = new Map();
    years.forEach(function (year, index) { yearIndex.set(year, index); });
    rows.forEach(function (row) {
      var index = yearIndex.get(row.year);
      if (index === undefined) return;
      if (!familyTotals[row.family]) familyTotals[row.family] = years.map(function () { return 0; });
      familyTotals[row.family][index] += row.value;
    });
    var totals = years.map(function (_, index) {
      return TECH_FAMILIES.reduce(function (sum, family) { return sum + (familyTotals[family.id] ? familyTotals[family.id][index] : 0); }, 0);
    });

    var activeFamilies = TECH_FAMILIES.filter(function (family) {
      return familyTotals[family.id] && familyTotals[family.id].some(function (value) { return Math.abs(value) > 1e-9; });
    });

    var series = activeFamilies.map(function (family) {
      return {
        name: family.label,
        type: 'line',
        stack: 'dispatch-total',
        symbol: 'none',
        smooth: false,
        lineStyle: { width: 0.8, color: family.color },
        itemStyle: { color: family.color },
        areaStyle: { color: family.color, opacity: 0.86 },
        emphasis: { focus: 'series', areaStyle: { opacity: 1 } },
        data: familyTotals[family.id]
      };
    });
    series.push({
      name: 'Total',
      id: 'dispatch-total',
      type: 'line',
      symbol: 'none',
      z: 20,
      lineStyle: { width: 1.6, color: '#17251d', type: 'dashed' },
      itemStyle: { color: '#17251d' },
      emphasis: { focus: 'series' },
      tooltip: { show: false },
      markLine: {
        silent: true,
        symbol: 'none',
        animation: false,
        lineStyle: { color: '#a94f31', width: 1.5, type: 'solid' },
        label: {
          show: true,
          position: 'insideEndTop',
          rotate: 0,
          formatter: String(state.temporal.year),
          color: '#7e3823',
          fontFamily: 'IBM Plex Mono, monospace',
          fontSize: 10,
          backgroundColor: 'rgba(246, 223, 180, 0.92)',
          padding: [2, 4]
        },
        data: (state.temporal.year >= from && state.temporal.year <= to) ? [{ xAxis: state.temporal.year - from }] : []
      },
      data: totals
    });

    var unit = processed.unit;
    var sourceNote = 'Category set: ' + processed.selection.label + ' · units: ' + unit + ' · ' + processed.selection.note + ' ' +
      (state.dispatch.zone === 'ALL'
        ? (processed.hasCan ? 'National CAN aggregate rows; zone detail is not added (double-count guard).' : 'Sum of ' + processed.zones.length + ' reporting zones with no CAN aggregate present.')
        : 'Zone ' + state.dispatch.zone + ' only.') +
      ' Source: ' + outputSourcePath(state.selectedId) + '. Never summed with the other energy ledger.';
    $('dispatch-source-note').textContent = sourceNote;

    $('dispatch-legend').innerHTML = activeFamilies.map(function (family) {
      return '<span class="swatch"><i style="background:' + family.color + '"></i>' + esc(family.label) + '</span>';
    }).join('') + '<span class="swatch"><i style="background:#17251d"></i>Total</span>';

    state.dispatch.chart.setOption({
      animationDuration: 420,
      animationEasing: 'cubicOut',
      textStyle: { fontFamily: 'IBM Plex Sans, Segoe UI, sans-serif', color: '#435347' },
      color: activeFamilies.map(function (family) { return family.color; }),
      grid: { left: 62, right: 24, top: 58, bottom: 46, containLabel: true },
      legend: {
        type: 'scroll',
        top: 4,
        left: 2,
        right: 2,
        textStyle: { fontFamily: 'IBM Plex Mono, monospace', fontSize: 10, color: '#435347' },
        itemWidth: 12,
        itemHeight: 8,
        pageIconColor: '#a94f31',
        pageTextStyle: { fontFamily: 'IBM Plex Mono, monospace', fontSize: 10 }
      },
      tooltip: {
        trigger: 'axis',
        confine: true,
        backgroundColor: '#0c1f19',
        borderColor: '#d98a2b',
        borderWidth: 1,
        padding: 0,
        textStyle: { color: '#f3ead7', fontFamily: 'IBM Plex Sans, sans-serif', fontSize: 12 },
        axisPointer: { type: 'line', lineStyle: { color: '#a94f31', type: 'dashed', width: 1 } },
        formatter: function (params) {
          if (!params || !params.length) return '';
          var currentYear = params[0].axisValue;
          var total = totals[yearIndex.get(Number(currentYear))] || 0;
          var lines = params.filter(function (item) { return item.seriesName !== 'Total' && Math.abs(item.value) > 1e-9; })
            .sort(function (a, b) { return b.value - a.value; })
            .map(function (item) {
              var share = total > 0 ? (item.value / total) * 100 : 0;
              return '<div class="chart-tip-row"><i style="background:' + item.color + '"></i><span>' + esc(item.seriesName) +
                '</span><b>' + fmt(item.value, 2) + ' PJ</b><em>' + fmt(share, 1) + '%</em></div>';
            }).join('');
          return '<div class="chart-tip"><div class="chart-tip-head"><span>' + esc(currentYear) + '</span><b>' + fmt(total, 2) + ' PJ</b></div>' +
            '<div class="chart-tip-sub">' + esc(unit) + '</div>' + lines + '</div>';
        }
      },
      xAxis: {
        type: 'category',
        boundaryGap: false,
        data: years,
        axisLine: { lineStyle: { color: '#b8a57e' } },
        axisTick: { show: false },
        axisLabel: { fontFamily: 'IBM Plex Mono, monospace', fontSize: 10, color: '#6c786c', interval: years.length > 24 ? 9 : 4 }
      },
      yAxis: {
        type: 'value',
        name: unit,
        nameTextStyle: { fontFamily: 'IBM Plex Mono, monospace', fontSize: 10, color: '#6c786c', padding: [0, 0, 4, 0] },
        axisLabel: { fontFamily: 'IBM Plex Mono, monospace', fontSize: 10, color: '#6c786c', formatter: fmtAxis },
        splitLine: { lineStyle: { color: 'rgba(184,165,126,0.35)', type: 'dashed' } },
        axisLine: { show: false }
      },
      series: series
    }, true);
    updateTemporalUI();
    renderDispatchSnapshot();
  }

  function updateDispatchYearGuide() {
    var chart = state.dispatch.chart;
    if (!chart || !state.dispatch.processed) return;
    var year = state.temporal.year;
    var inside = year >= state.dispatch.from && year <= state.dispatch.to;
    chart.setOption({
      series: [{
        id: 'dispatch-total',
        markLine: {
          silent: true,
          symbol: 'none',
          animation: false,
          lineStyle: { color: '#a94f31', width: 1.5, type: 'solid' },
          label: {
            show: true,
            position: 'insideEndTop',
            rotate: 0,
            formatter: String(year),
            color: '#7e3823',
            fontFamily: 'IBM Plex Mono, monospace',
            fontSize: 10,
            backgroundColor: 'rgba(246, 223, 180, 0.92)',
            padding: [2, 4]
          },
          data: inside ? [{ xAxis: year - state.dispatch.from }] : []
        }
      }]
    });
  }

  function renderDispatchSnapshot() {
    var table = $('dispatch-snapshot');
    if (!table) return;
    var processed = state.dispatch.processed;
    var caption = $('dispatch-snapshot-caption');
    if (!processed) {
      table.innerHTML = '<caption>Waiting for the selected scenario output.</caption><tbody><tr><td>No dispatch rows loaded.</td></tr></tbody>';
      if (caption) caption.textContent = 'The shared year control selects the snapshot year. The year-window sliders above still control the chart extent.';
      return;
    }
    var year = state.temporal.year;
    var rows = filterDispatchRows(processed, state.dispatch.zone).filter(function (row) { return row.year === year; });
    var zoneLabel = state.dispatch.zone === 'ALL' ? processed.allLabel : 'Zone ' + state.dispatch.zone;
    var totals = {};
    TECH_FAMILIES.forEach(function (family) { totals[family.id] = 0; });
    rows.forEach(function (row) {
      if (!Object.prototype.hasOwnProperty.call(totals, row.family)) totals[row.family] = 0;
      totals[row.family] += row.value;
    });
    var grand = Object.keys(totals).reduce(function (sum, key) { return sum + totals[key]; }, 0);
    if (caption) {
      caption.textContent = zoneLabel + ' · ' + year + ' · ' + processed.selection.label + ' · ' +
        (processed.unit || '') + (state.dispatch.zone === 'ALL' && processed.hasCan
          ? ' · CAN aggregate rows only (no zone double-count).'
          : '');
    }
    if (!rows.length) {
      table.innerHTML = '<caption>' + esc(zoneLabel) + ' · ' + year + '</caption><tbody><tr><td>No ' +
        esc(processed.selection.label) + ' rows for this year in the selected window/zone.</td></tr></tbody>';
      return;
    }
    var body = TECH_FAMILIES.filter(function (family) { return Math.abs(totals[family.id] || 0) > 1e-9; }).map(function (family) {
      var value = totals[family.id] || 0;
      var share = grand > 0 ? (value / grand) * 100 : 0;
      return '<tr><td><i class="snapshot-swatch" style="background:' + family.color + '"></i> ' + esc(family.label) +
        '</td><td class="num">' + fmt(value, 2) + '</td><td class="num">' + fmt(share, 1) + '%</td></tr>';
    }).join('');
    var extras = Object.keys(totals).filter(function (key) { return !TECH_FAMILY_BY_ID[key] && Math.abs(totals[key]) > 1e-9; });
    extras.forEach(function (key) {
      var value = totals[key] || 0;
      body += '<tr><td>' + esc(key) + '</td><td class="num">' + fmt(value, 2) + '</td><td class="num">' +
        fmt(grand > 0 ? (value / grand) * 100 : 0, 1) + '%</td></tr>';
    });
    table.innerHTML = '<caption>' + esc(zoneLabel) + ' · ' + year + ' · ' + esc(processed.selection.label) +
      ' (' + esc(processed.unit || 'units') + ')</caption>' +
      '<thead><tr><th scope="col">Technology family</th><th scope="col" class="num">PJ</th><th scope="col" class="num">Share</th></tr></thead>' +
      '<tbody>' + body + '<tr class="snapshot-total"><th scope="row">Total</th><td class="num">' + fmt(grand, 2) +
      '</td><td class="num">100.0%</td></tr></tbody>';
  }

  function outputSourcePath(id) {
    var output = state.outputs.get(id);
    return output && output.source ? output.source : 'outputs/' + id + '.json';
  }

  /* ---------------- Zones: 13-zone table and year x zone heatmap ---------------- */

  function zoneNode(zoneId) {
    var nodes = state.core && state.core.zoneNodes;
    if (!nodes || !Array.isArray(nodes.zones)) return null;
    for (var i = 0; i < nodes.zones.length; i += 1) {
      if (nodes.zones[i].zone_id === zoneId) return nodes.zones[i];
    }
    return null;
  }

  function renderZoneGapChips() {
    var container = $('zone-gap-chips');
    if (!container || !state.core || !state.core.zoneNodes) return;
    container.innerHTML = state.core.zoneNodes.zones.filter(function (zone) { return zone.gap; }).map(function (zone) {
      return '<span class="zone-chip" title="' + esc(zone.gap_reason || 'Explicit gap') + '">' + esc(zone.zone_id) + '</span>';
    }).join('');
  }

  function zoneMetricOptions(energy) {
    return energy === 'fuel'
      ? [
        { id: 'total', label: 'Total fuel supply' },
        { id: 'bcw', label: 'BCW fuel supply' }
      ]
      : [
        { id: 'total', label: 'Total electricity dispatch' },
        { id: 'pwrbcw', label: 'PWRBCW biomass electricity' }
      ];
  }

  function zoneMetricLabel(energy, metric) {
    var options = zoneMetricOptions(energy);
    for (var i = 0; i < options.length; i += 1) {
      if (options[i].id === metric) return options[i].label;
    }
    return options[0].label;
  }

  function processZones(output, energy, metric) {
    var selection = categorySelection(output, energy);
    if (!selection) selection = categorySelection(output, energy === 'electricity' ? 'fuel' : 'electricity');
    if (!selection) return null;
    var electricity = categorySelection(output, 'electricity');
    var fuel = categorySelection(output, 'fuel');
    var electricityCategories = new Set(electricity ? electricity.categories : []);
    var fuelCategories = new Set(fuel ? fuel.categories : []);
    if (!electricityCategories.size && !fuelCategories.size) return null;
    var yearsSet = new Set();
    var byZone = new Map();
    for (var i = 0; i < output.row_count; i += 1) {
      var category = output.category[i];
      var isElectricity = electricityCategories.has(category);
      var isFuel = fuelCategories.has(category);
      if (!isElectricity && !isFuel) continue;
      var zone = output.zone[i];
      if (!zone) continue;
      var year = Number(output.year[i]);
      if (!Number.isFinite(year)) continue;
      var value = Number(output.value_pj[i]);
      if (!Number.isFinite(value)) continue;
      yearsSet.add(year);
      if (!byZone.has(zone)) byZone.set(zone, new Map());
      var years = byZone.get(zone);
      if (!years.has(year)) {
        years.set(year, { dispatch: null, supply: null, bcw: null, pwrbcw: null, rows: 0 });
      }
      var cell = years.get(year);
      cell.rows += 1;
      var technology = String(output.technology[i] || '');
      if (isElectricity) {
        cell.dispatch = (cell.dispatch === null ? 0 : cell.dispatch) + value;
        if (/^PWRBCW/.test(technology)) cell.pwrbcw = (cell.pwrbcw === null ? 0 : cell.pwrbcw) + value;
      }
      if (isFuel) {
        cell.supply = (cell.supply === null ? 0 : cell.supply) + value;
        if (/^SUPBCW/.test(technology)) cell.bcw = (cell.bcw === null ? 0 : cell.bcw) + value;
      }
    }
    if (!yearsSet.size) return null;
    var years = Array.from(yearsSet).sort(function (a, b) { return a - b; });
    return {
      byZone: byZone,
      years: years,
      latest: years[years.length - 1],
      selection: selection,
      energy: energy,
      metric: metric,
      unit: selection.unit
    };
  }

  function zoneCellValue(processed, zone, year) {
    var years = processed.byZone.get(zone);
    if (!years || !years.has(year)) return { present: false, value: null };
    var cell = years.get(year);
    var value = processed.metric === 'bcw' ? cell.bcw : (processed.metric === 'pwrbcw' ? cell.pwrbcw : (processed.energy === 'fuel' ? cell.supply : cell.dispatch));
    if (value === null || value === undefined || !Number.isFinite(Number(value))) {
      return { present: false, value: null };
    }
    return { present: true, value: Number(value) };
  }

  function zoneTableValue(processed, zone, year, field) {
    var years = processed.byZone.get(zone);
    if (!years || !years.has(year)) return null;
    var cell = years.get(year);
    var value = cell[field];
    return value === null || value === undefined || !Number.isFinite(Number(value)) ? null : Number(value);
  }

  function zoneStatus(zone) {
    if (zone === 'CAN') {
      return '<span class="badge badge--family">national aggregate · never summed</span>';
    }
    var node = zoneNode(zone);
    if (node && node.anchor) {
      return '<span class="badge badge--fleet" title="Authoritative point anchor only; no polygon">anchor · ' + esc(zone) + '</span>';
    }
    var reason = node && node.gap_reason ? node.gap_reason : 'No authoritative zone anchor; do not invent geometry.';
    return '<span class="badge badge--superseded" title="' + esc(reason) + '">gap · no geometry</span>';
  }

  function zoneNumber(value) {
    return value === null || value === undefined ? '<span class="zone-missing" title="No row for this zone/year; not zero">n/r</span>' : fmt(value, 2);
  }

  function populateZoneControls(processed) {
    var energy = state.zones.energy;
    var metricSelect = $('zones-metric');
    var yearSelect = $('zones-year');
    if (!metricSelect || !yearSelect) return;
    if (processed) {
      var options = zoneMetricOptions(energy);
      var validMetric = options.some(function (option) { return option.id === state.zones.metric; });
      if (!validMetric) state.zones.metric = 'total';
      metricSelect.innerHTML = options.map(function (option) {
        return '<option value="' + esc(option.id) + '">' + esc(option.label) + '</option>';
      }).join('');
      metricSelect.value = state.zones.metric;

      if (state.zones.year === null || processed.years.indexOf(Number(state.zones.year)) === -1) {
        state.zones.year = processed.latest;
      }
      yearSelect.innerHTML = processed.years.slice().reverse().map(function (year) {
        return '<option value="' + year + '">' + year + (year === processed.latest ? ' · latest' : '') + '</option>';
      }).join('');
      yearSelect.value = String(state.zones.year);
      yearSelect.disabled = false;
    } else {
      metricSelect.innerHTML = zoneMetricOptions(energy).map(function (option) {
        return '<option value="' + esc(option.id) + '">' + esc(option.label) + '</option>';
      }).join('');
      yearSelect.innerHTML = '<option>—</option>';
      yearSelect.disabled = true;
    }
  }

  function renderZonesTable(processed) {
    var table = $('zones-table');
    if (!table) return;
    var year = Number(state.zones.year);
    var metric = processed.metric;
    var sc = state.core.scenarioById.get(state.selectedId);
    var rows = C2070_ZONES.map(function (zone) {
      var meta = ZONE_META[zone];
      var dispatch = zoneTableValue(processed, zone, year, 'dispatch');
      var supply = zoneTableValue(processed, zone, year, 'supply');
      var bcw = zoneTableValue(processed, zone, year, 'bcw');
      var pwrbcw = zoneTableValue(processed, zone, year, 'pwrbcw');
      var dispatchCell = zoneNumber(dispatch);
      var supplyCell = zoneNumber(supply);
      return '<tr data-zone-row="' + esc(zone) + '">' +
        '<td><button class="zone-link" type="button" data-zone-dispatch="' + esc(zone) + '" title="Filter Dispatch to zone ' + esc(zone) + '">' + esc(zone) + '</button></td>' +
        '<td>' + esc(meta.name) + '</td>' +
        '<td class="zone-provinces">' + esc(meta.provinces) + '</td>' +
        '<td class="num">' + dispatchCell + '</td>' +
        '<td class="num">' + supplyCell + '</td>' +
        '<td class="num">' + zoneNumber(bcw) + '</td>' +
        '<td class="num">' + zoneNumber(pwrbcw) + '</td>' +
        '<td>' + zoneStatus(zone) + '</td></tr>';
    }).join('');

    var hasCan = processed.byZone.has('CAN');
    var canDispatch = zoneTableValue(processed, 'CAN', year, 'dispatch');
    var canSupply = zoneTableValue(processed, 'CAN', year, 'supply');
    var canBcw = zoneTableValue(processed, 'CAN', year, 'bcw');
    var canPwrbcw = zoneTableValue(processed, 'CAN', year, 'pwrbcw');
    var canRow = '<tr class="zone-row--national" data-zone-row="CAN">' +
      '<td><button class="zone-link" type="button" data-zone-dispatch="CAN" title="Show the national CAN aggregate in Dispatch">CAN</button></td>' +
      '<td>Canada national aggregate</td>' +
      '<td class="zone-provinces">Canada</td>' +
      '<td class="num">' + (hasCan ? zoneNumber(canDispatch) : '<span class="zone-missing" title="CAN dispatch rows are not present in this output; not zero">not reported</span>') + '</td>' +
      '<td class="num">' + (hasCan ? zoneNumber(canSupply) : '<span class="zone-missing" title="CAN fuel rows are not present; not zero">not reported</span>') + '</td>' +
      '<td class="num">' + (hasCan ? zoneNumber(canBcw) : 'n/r') + '</td>' +
      '<td class="num">' + (hasCan ? zoneNumber(canPwrbcw) : 'n/r') + '</td>' +
      '<td>' + zoneStatus('CAN') + '</td></tr>';

    table.innerHTML = '<caption>' + esc(sc ? sc.label : state.selectedId) + ' · ' + (sc && sc.liveRun ? 'live session run' : 'static/committed output') +
      ' · ' + year + ' · ' + esc(processed.selection.label) + ' · ' + esc(processed.unit) +
      '. The CAN row is separate and never added to zone rows.</caption>' +
      '<thead><tr><th scope="col">Zone</th><th scope="col">Name</th><th scope="col">Provinces / regions</th>' +
      '<th scope="col" class="num">Electricity dispatch<br><span class="zone-unit">PJ elec</span></th>' +
      '<th scope="col" class="num">Fuel supply<br><span class="zone-unit">PJ fuel</span></th>' +
      '<th scope="col" class="num">BCW supply<br><span class="zone-unit">PJ fuel</span></th>' +
      '<th scope="col" class="num">PWRBCW<br><span class="zone-unit">PJ elec</span></th>' +
      '<th scope="col">Geometry status</th></tr></thead>' +
      '<tbody class="zone-tbody">' + rows + '</tbody>' +
      '<tbody class="zone-tbody zone-tbody--national">' + canRow + '</tbody>';

    var missing = C2070_ZONES.filter(function (zone) {
      return !processed.byZone.has(zone) || !processed.byZone.get(zone).has(year);
    }).length;
    var summary = $('zones-summary');
    if (summary) {
      summary.innerHTML = '<div><span class="zone-summary-kicker">Zone rows</span><strong>13 + CAN</strong></div>' +
        '<div><span class="zone-summary-kicker">Anchors</span><strong>B1 · B2</strong></div>' +
        '<div><span class="zone-summary-kicker">Explicit gaps</span><strong>11</strong></div>' +
        '<div><span class="zone-summary-kicker">Missing this year</span><strong>' + missing + ' zone' + (missing === 1 ? '' : 's') + '</strong></div>';
    }
    var note = $('zones-source-note');
    if (note) {
      note.textContent = 'Year ' + year + ' · metric column ' + zoneMetricLabel(processed.energy, metric) +
        ' · source ' + outputSourcePath(state.selectedId) + ' · units ' + processed.unit +
        '. Electricity and fuel are never summed. n/r means no row for that zone/year, not zero. Zone names/provinces: ' + ZONE_SOURCE +
        '. Only B1/B2 have point anchors; 11 zones are explicit gaps with no polygon. ' +
        'Click a zone ID to filter Dispatch; Overview remains national because no zone-level overview ledger exists.';
    }
  }

  function zoneHeatColor(t) {
    var stops = [[247, 239, 221], [242, 180, 92], [169, 79, 49]];
    var clamped = Math.max(0, Math.min(1, t));
    var scaled = clamped * (stops.length - 1);
    var index = Math.min(stops.length - 2, Math.floor(scaled));
    var fraction = scaled - index;
    var a = stops[index];
    var b = stops[index + 1];
    return 'rgb(' + Math.round(a[0] + (b[0] - a[0]) * fraction) + ',' +
      Math.round(a[1] + (b[1] - a[1]) * fraction) + ',' +
      Math.round(a[2] + (b[2] - a[2]) * fraction) + ')';
  }

  function renderZonesHeatmap(processed) {
    var table = $('zones-heatmap');
    if (!table) return;
    var metric = processed.metric;
    var values = [];
    processed.byZone.forEach(function (years) {
      years.forEach(function (cell) {
        var value = metric === 'bcw' ? cell.bcw : (metric === 'pwrbcw' ? cell.pwrbcw : (processed.energy === 'fuel' ? cell.supply : cell.dispatch));
        if (value !== null && value !== undefined && Number.isFinite(Number(value))) values.push(Number(value));
      });
    });
    var min = values.length ? Math.min.apply(null, values) : 0;
    var max = values.length ? Math.max.apply(null, values) : 0;
    var span = max - min;
    var metricLabel = zoneMetricLabel(processed.energy, metric);
    var unit = processed.unit;
    var zoneRows = C2070_ZONES.concat(['CAN']);
    var header = processed.years.map(function (year) {
      return '<th scope="col" class="zone-heat-year">' + year + '</th>';
    }).join('');
    var body = zoneRows.map(function (zone) {
      var meta = zone === 'CAN' ? { name: 'National aggregate (separate)', provinces: 'Canada' } : ZONE_META[zone];
      var cells = processed.years.map(function (year) {
        var result = zoneCellValue(processed, zone, year);
        if (!result.present) {
          return '<td class="zone-heat-cell is-missing" title="' + esc(zoneHeatLabel(zone, year, metricLabel, null, unit)) +
            '" aria-label="' + esc(zoneHeatLabel(zone, year, metricLabel, null, unit)) + '">·</td>';
        }
        var t = span > 0 ? (result.value - min) / span : 0.55;
        var color = zoneHeatColor(0.12 + t * 0.88);
        var textColor = t > 0.62 ? '#fffdf7' : '#17251d';
        return '<td class="zone-heat-cell" style="background:' + color + ';color:' + textColor + '" title="' +
          esc(zoneHeatLabel(zone, year, metricLabel, result.value, unit)) + '" aria-label="' +
          esc(zoneHeatLabel(zone, year, metricLabel, result.value, unit)) + '">' + esc(fmt(result.value, result.value < 10 ? 1 : 0)) + '</td>';
      }).join('');
      return '<tr class="' + (zone === 'CAN' ? 'zone-row--national' : '') + '">' +
        '<th scope="row" class="zone-heat-zone">' + esc(zone) + '</th>' +
        '<td class="zone-heat-name">' + esc(meta.name) + '</td>' + cells + '</tr>';
    }).join('');
    table.innerHTML = '<caption>' + esc(metricLabel) + ' · ' + esc(unit) + ' · 2021—2070. CAN is a separate national row; it is never summed with zones. Empty cells (·) mean no row, not zero.</caption>' +
      '<thead><tr><th scope="col" class="zone-heat-zone">Zone</th><th scope="col" class="zone-heat-name">Name</th>' + header + '</tr></thead>' +
      '<tbody>' + body + '</tbody>';
    var legend = $('zones-heatmap-legend');
    if (legend) {
      if (!values.length) {
        legend.innerHTML = '<span class="zone-missing">No ' + esc(metricLabel) + ' rows in this output.</span>';
      } else {
        var stepCount = 5;
        var swatches = [];
        for (var i = 0; i < stepCount; i += 1) {
          var t = i / (stepCount - 1);
          swatches.push('<i style="background:' + zoneHeatColor(0.12 + t * 0.88) + '"></i>');
        }
        legend.innerHTML = '<span class="mono">' + fmt(min, 2) + '</span><span class="zone-heat-scale" aria-hidden="true">' +
          swatches.join('') + '</span><span class="mono">' + fmt(max, 2) + ' ' + esc(unit) + '</span>' +
          '<span class="zone-missing-key"><i></i>no row · not zero</span>';
      }
    }
  }

  function zoneHeatLabel(zone, year, metricLabel, value, unit) {
    var zoneName = zone === 'CAN' ? 'Canada national aggregate' : ZONE_META[zone].name;
    return zone + ' ' + zoneName + ' · ' + year + ' · ' + metricLabel + ' · ' +
      (value === null ? 'no row; not zero' : fmt(value, 2) + ' ' + unit);
  }

  async function renderZones() {
    if (!state.core || !state.selectedId) return;
    var token = Math.max(state.zones.token, 0) + 1;
    state.zones.token = token;
    var loading = $('zones-loading');
    var empty = $('zones-empty');
    var content = $('zones-content');
    if (loading) loading.hidden = false;
    if (empty) empty.hidden = true;
    if (content) content.hidden = true;
    var output;
    try {
      output = await getOutput(state.selectedId);
    } catch (error) {
      if (token !== state.zones.token) return;
      if (loading) loading.hidden = true;
      if (empty) {
        empty.hidden = false;
        empty.innerHTML = '<div><strong>Zone ledger unavailable for this scenario.</strong><br>' + esc(error.message) + '</div>';
      }
      return;
    }
    if (token !== state.zones.token) return;
    var processed;
    try {
      processed = processZones(output, state.zones.energy, state.zones.metric);
    } catch (error) {
      processed = null;
      if (empty) {
        empty.hidden = false;
        empty.innerHTML = '<div><strong>Zone guard tripped.</strong><br>' + esc(error.message) + '</div>';
      }
    }
    if (loading) loading.hidden = true;
    if (!processed) {
      if (empty) {
        empty.hidden = false;
        if (!empty.innerHTML) {
          empty.innerHTML = '<div><strong>No ' + esc(state.zones.energy) + ' ledger in this scenario.</strong><br>' +
            'Switch ledger or select another scenario. Electricity and fuel are never summed.</div>';
        }
      }
      populateZoneControls(null);
      return;
    }
    state.zones.processed = processed;
    if (content) content.hidden = false;
    populateZoneControls(processed);
    renderZonesTable(processed);
    renderZonesHeatmap(processed);
  }

  function filterDispatchFromZone(zone) {
    state.dispatch.energy = state.zones.energy;
    qsa('input[name="energy-ledger"]').forEach(function (radio) {
      radio.checked = radio.value === state.zones.energy;
    });
    if (zone === 'CAN') {
      state.dispatch.zone = 'ALL';
      state.spatial.mappedZone = null;
    } else {
      state.dispatch.zone = zone;
      state.spatial.mappedZone = zone;
    }
    announce('Dispatch filtered to ' + (zone === 'CAN' ? 'the national CAN aggregate' : 'zone ' + zone) + '.');
    activateTab('dispatch');
    renderDispatch();
  }

  function bindZonesControls() {
    qsa('input[name="zone-energy"]').forEach(function (radio) {
      radio.addEventListener('change', function () {
        if (!radio.checked) return;
        state.zones.energy = radio.value;
        state.zones.metric = 'total';
        state.zones.year = null;
        renderZones();
      });
    });
    var metric = $('zones-metric');
    if (metric) {
      metric.addEventListener('change', function () {
        state.zones.metric = metric.value;
        if (state.zones.processed) {
          renderZonesTable(state.zones.processed);
          renderZonesHeatmap(state.zones.processed);
        }
      });
    }
    var year = $('zones-year');
    if (year) {
      year.addEventListener('change', function () {
        state.zones.year = Number(year.value);
        if (state.zones.processed) renderZonesTable(state.zones.processed);
      });
    }
    var table = $('zones-table');
    if (table) {
      table.addEventListener('click', function (event) {
        var button = event.target.closest('[data-zone-dispatch]');
        if (!button) return;
        filterDispatchFromZone(button.getAttribute('data-zone-dispatch'));
      });
    }
  }

  /* ---------------- Trade-off ---------------- */

  function allocationScreenBadge(screen) {
    if (!screen) return '<span class="badge badge--ink">not screened</span>';
    if (screen.status === 'pass') {
      return '<span class="badge badge--feas-pass">feasible · 0 deficit</span>';
    }
    var envelope = screen.national_envelope_status === 'pass'
      ? ' · national envelope pass'
      : ' · national envelope short ' + fmt(-screen.national_envelope_deficit_m3 / 1e6, 3) + ' Mm³';
    return '<span class="badge badge--feas-fail" title="Per-province min(documented, I × operable)' + esc(envelope) + '">deficit ' + fmt(screen.deficit_m3 / 1e6, 3) + ' Mm³</span>';
  }

  function allocationRoleBadge(role) {
    return role === 'reallocated'
      ? '<span class="badge badge--allocation">reallocated</span>'
      : '<span class="badge badge--ink">observed 2024</span>';
  }

  function allocationRow(pair, scenario, role) {
    var isObserved = role === 'observed';
    var screen10 = isObserved ? null : pair.intensity['1.0'];
    var screen12 = isObserved ? null : pair.intensity['1.2'];
    return '<tr' + (scenario && scenario.scenario_id === state.selectedId ? ' class="is-selected"' : '') + '>' +
      '<td><button class="link-button" type="button" data-allocation-scenario="' + esc(scenario.scenario_id) + '">' +
        esc(scenario.label) + '</button><span class="unit mono">' + esc(scenario.scenario_id) + '</span></td>' +
      '<td>' + allocationRoleBadge(role) + '</td>' +
      '<td>' + fmt(pair.harvest_m3 / 1e6, 0) + ' Mm³</td>' +
      '<td>' + feasibilityBadge(scenario) + '</td>' +
      '<td>' + fmt(scenario.metrics.objective, 2) + '</td>' +
      '<td>' + fmt(scenario.metrics.emissions_total, 3) + '</td>' +
      '<td>' + allocationScreenBadge(screen10) + '</td>' +
      '<td>' + allocationScreenBadge(screen12) + '</td></tr>';
  }

  function allocationProvinceTable(pair) {
    var operableByProvince = {};
    if (state.core.operable) {
      state.core.operable.by_province.forEach(function (row) {
        operableByProvince[row.province] = row;
      });
    }
    var rows = pair.province_rows.map(function (row) {
      var cls = row.delta_m3 > 1.0 ? 'is-pos' : (row.delta_m3 < -1.0 ? 'is-neg' : '');
      var op = operableByProvince[row.province];
      var opText = !op ? '—' : (op.operable_proxy_ha == null ? 'missing' : fmt(op.operable_proxy_ha / 1e6, 2));
      return '<tr><th scope="row">' + esc(row.province) + '</th>' +
        '<td>' + fmt(row.observed_2024_m3 / 1e6, 3) + '</td>' +
        '<td>' + fmt(row.harvest_m3 / 1e6, 3) + '</td>' +
        '<td class="' + cls + '">' + (row.delta_m3 >= 0 ? '+' : '') + fmt(row.delta_m3 / 1e6, 3) + '</td>' +
        '<td>' + fmt(row.upper_bound_m3 / 1e6, 3) + '</td>' +
        '<td>' + opText + '</td>' +
        '<td>' + (row.binding ? '<span class="badge badge--diag">binding</span>' : '') + '</td></tr>';
    }).join('');
    return '<table class="data-table data-table--compact"><caption>Mm³/yr and Mha. Delta is LP reallocated − observed 2024 share. Operable is the base-case screening proxy; PE/NU are missing, not zero.</caption>' +
      '<thead><tr><th scope="col">Province</th><th scope="col">Observed</th><th scope="col">LP</th>' +
      '<th scope="col">Δ</th><th scope="col">Cap</th><th scope="col">Operable (Mha)</th><th scope="col">Status</th></tr></thead><tbody>' + rows + '</tbody></table>';
  }

  function allocationOperableContext(comparison) {
    var op = comparison.operable_proxy;
    if (!op) return '';
    var pair150 = comparison.pairs.filter(function (pair) { return pair.harvest_m3 === 150000000; })[0];
    if (!pair150) return '';
    var env = comparison.national_envelope || {};
    var env10 = env['1.0'] || {};
    var env12 = env['1.2'] || {};
    return '<div class="operable-context" role="note">' +
      '<div class="operable-context__head"><span class="kicker">Screening landbase</span>' +
      '<strong>Operable proxy · ' + fmt(op.national_operable_proxy_ha / 1e6, 2) + ' Mha</strong></div>' +
      '<p>' + fmt(op.operable_share_of_managed_proxy * 100, 1) + '% of the 166.28 Mha managed proxy. ' +
      'Missing: ' + esc((op.missing_provinces || []).join(', ')) + ' — documented caps retained, not zero.</p>' +
      '<dl class="operable-stats">' +
      '<div><dt>1.0 m³/ha/yr</dt><dd class="is-neg">provincial LP −' + fmt(pair150.intensity['1.0'].deficit_m3 / 1e6, 3) + ' Mm³</dd><dd class="mono small">national envelope −' + fmt(env10.deficits_m3 ? env10.deficits_m3['150m'] / 1e6 : 0, 3) + ' Mm³</dd></div>' +
      '<div><dt>1.2 m³/ha/yr</dt><dd class="is-neg">provincial LP −' + fmt(pair150.intensity['1.2'].deficit_m3 / 1e6, 3) + ' Mm³</dd><dd class="mono small">national envelope ' + (env12.deficits_m3 && env12.deficits_m3['150m'] > 0 ? '−' + fmt(env12.deficits_m3['150m'] / 1e6, 3) + ' Mm³' : 'pass') + '</dd></div>' +
      '</dl>' +
      '<p class="mono small">Screening proxy, not a legal THLB. 150 Mm³ stays conditional.</p>' +
      '</div>';
  }

  function renderAllocationComparison() {
    var block = $('allocation-block');
    var table = $('allocation-table');
    var detail = $('allocation-province');
    var operable = $('allocation-operable');
    var caveat = $('allocation-caveat');
    if (!block || !table || !detail || !caveat || !state.core) return;
    var comparison = state.core.scenarios.allocation_screening;
    if (!comparison) { block.hidden = true; return; }
    block.hidden = false;
    caveat.textContent = comparison.thlb_caveat;
    if (operable) operable.innerHTML = allocationOperableContext(comparison);
    var body = '';
    comparison.pairs.forEach(function (pair) {
      var observed = state.core.scenarioById.get(pair.observed_scenario_id);
      var reallocated = state.core.scenarioById.get(pair.reallocated_scenario_id);
      if (!observed || !reallocated) return;
      body += allocationRow(pair, observed, 'observed');
      body += allocationRow(pair, reallocated, 'reallocated');
    });
    table.innerHTML = '<thead><tr><th scope="col">Case</th><th scope="col">Allocation</th>' +
      '<th scope="col">Harvest</th><th scope="col">Feasibility</th><th scope="col">Objective (M$)</th>' +
      '<th scope="col">Cumulative emissions (Mt CO₂)</th><th scope="col">1.0 m³/ha/yr screen</th>' +
      '<th scope="col">1.2 m³/ha/yr screen</th></tr></thead><tbody>' + body + '</tbody>';
    detail.innerHTML = comparison.pairs.map(function (pair) {
      return '<details class="fold-block"><summary>' + fmt(pair.harvest_m3 / 1e6, 0) +
        ' Mm³ provincial reallocation detail</summary>' + allocationProvinceTable(pair) + '</details>';
    }).join('');
  }

  function bindAllocationControls() {
    var table = $('allocation-table');
    if (!table || table.getAttribute('data-bound') === 'true') return;
    table.setAttribute('data-bound', 'true');
    table.addEventListener('click', function (event) {
      var button = event.target.closest('button[data-allocation-scenario]');
      if (!button) return;
      selectScenario(button.getAttribute('data-allocation-scenario'));
    });
  }

  function renderTradeoff() {
    if (!state.core) return;
    var chartEl = $('tradeoff-chart');
    if (!window.echarts) {
      chartEl.innerHTML = '<div class="empty-state" style="display:grid">ECharts failed to load. Check vendor/echarts.min.js.</div>';
      return;
    }
    var eligible = state.eligible.slice();
    var expected = state.core.scenarios.tradeoff.scenario_ids;
    var eligibleIds = new Set(eligible.map(function (sc) { return sc.scenario_id; }));
    var missing = expected.filter(function (id) { return !eligibleIds.has(id); });
    var guard = $('tradeoff-guard');
    if (missing.length || eligible.length !== expected.length) {
      guard.hidden = false;
      guard.textContent = 'Guard: the ' + expected.length + '-ID Pareto ledger and the flag-derived eligible set disagree. ' +
        'Excluded by flags: ' + (missing.length ? missing.join(', ') : 'none') + '. Flag-derived count: ' + eligible.length + '.';
    } else {
      guard.hidden = true;
    }

    var families = [];
    eligible.forEach(function (sc) {
      if (families.indexOf(sc.family) === -1) families.push(sc.family);
    });
    families.sort(function (a, b) {
      var order = state.core.scenarios.families.map(function (f) { return f.family; });
      return order.indexOf(a) - order.indexOf(b);
    });

    var series = families.map(function (family) {
      return {
        name: shortFamily(family),
        type: 'scatter',
        symbolSize: 13,
        itemStyle: { color: familyColor(family), borderColor: '#fbf6e9', borderWidth: 1 },
        emphasis: { scale: 1.6, itemStyle: { borderColor: '#17251d', borderWidth: 2 } },
        data: eligible.filter(function (sc) { return sc.family === family; }).map(function (sc) {
          var selected = sc.scenario_id === state.selectedId;
          return {
            value: [Number(sc.metrics.objective), Number(sc.metrics.emissions_total)],
            name: sc.label,
            symbol: sc.flags.canonical ? 'circle' : 'diamond',
            symbolSize: selected ? 19 : 13,
            itemStyle: selected
              ? { color: familyColor(family), borderColor: '#d98a2b', borderWidth: 3, shadowBlur: 14, shadowColor: 'rgba(217,138,43,0.55)' }
              : { color: familyColor(family), borderColor: '#fbf6e9', borderWidth: 1 },
            meta: {
              id: sc.scenario_id,
              family: sc.family_label,
              label: sc.label,
              role: sc.flags.canonical ? 'canonical/base' : 'sensitivity · exogenous harvest',
              objective: sc.metrics.objective,
              emissions: sc.metrics.emissions_total,
              national: sc.metrics.national_bcw_2050,
              share: sc.metrics.bio_share_2050
            }
          };
        })
      };
    });

    if (!state.tradeoffChart) {
      state.tradeoffChart = window.echarts.init(chartEl, null, { renderer: 'canvas' });
      state.tradeoffChart.on('click', function (params) {
        var meta = params && params.data && params.data.meta;
        if (!meta || !meta.id) return;
        selectScenario(meta.id);
      });
    }
    state.tradeoffChart.setOption({
      animationDuration: 500,
      textStyle: { fontFamily: 'IBM Plex Sans, Segoe UI, sans-serif', color: '#435347' },
      grid: { left: 72, right: 28, top: 46, bottom: 68, containLabel: true },
      legend: {
        type: 'scroll',
        bottom: 4,
        left: 'center',
        textStyle: { fontFamily: 'IBM Plex Mono, monospace', fontSize: 10, color: '#435347' },
        itemWidth: 11,
        itemHeight: 8,
        pageIconColor: '#a94f31'
      },
      tooltip: {
        trigger: 'item',
        confine: true,
        backgroundColor: '#0c1f19',
        borderColor: '#d98a2b',
        borderWidth: 1,
        padding: 0,
        textStyle: { color: '#f3ead7', fontFamily: 'IBM Plex Sans, sans-serif', fontSize: 12 },
        formatter: function (params) {
          var meta = params.data.meta;
          return '<div class="chart-tip"><div class="chart-tip-head"><span>' + esc(meta.id) + '</span></div>' +
            '<div class="chart-tip-title">' + esc(meta.label) + '</div>' +
            '<div class="chart-tip-sub">' + esc(meta.family) + ' · ' + esc(meta.role || '') + '</div>' +
            '<div class="chart-tip-kv"><span>Objective</span><b>' + fmt(meta.objective, 2) + ' M$</b></div>' +
            '<div class="chart-tip-kv"><span>Cumulative emissions</span><b>' + fmt(meta.emissions, 3) + ' Mt CO₂</b></div>' +
            '<div class="chart-tip-kv"><span>National BCW 2050</span><b>' + fmt(meta.national, 2) + ' PJ</b></div>' +
            '<div class="chart-tip-kv"><span>Bio share 2050</span><b>' + fmtPct(meta.share, 3) + '</b></div>' +
            (meta.live ? '<div class="chart-tip-kv"><span>Grade</span><b>screening_only · not policy</b></div>' : '') + '</div>';
        }
      },
      xAxis: {
        type: 'value',
        name: 'Objective (M$)',
        nameLocation: 'middle',
        nameGap: 34,
        scale: true,
        nameTextStyle: { fontFamily: 'IBM Plex Mono, monospace', fontSize: 11, color: '#435347' },
        axisLabel: { fontFamily: 'IBM Plex Mono, monospace', fontSize: 10, color: '#6c786c', formatter: fmtAxis },
        splitLine: { lineStyle: { color: 'rgba(184,165,126,0.35)', type: 'dashed' } },
        axisLine: { lineStyle: { color: '#b8a57e' } }
      },
      yAxis: {
        type: 'value',
        name: 'Cumulative emissions (Mt CO₂)',
        nameLocation: 'middle',
        nameGap: 52,
        scale: true,
        nameTextStyle: { fontFamily: 'IBM Plex Mono, monospace', fontSize: 11, color: '#435347' },
        axisLabel: { fontFamily: 'IBM Plex Mono, monospace', fontSize: 10, color: '#6c786c', formatter: fmtAxis },
        splitLine: { lineStyle: { color: 'rgba(184,165,126,0.35)', type: 'dashed' } },
        axisLine: { show: false }
      },
      series: series
    }, true);

    var superseded = state.core.scenarios.scenarios.filter(function (sc) { return sc.flags.superseded_for_emissions; }).length;
    var preFleet = state.core.scenarios.scenarios.filter(function (sc) { return sc.flags.superseded_for_fleet; }).length;
    var diagnostic = state.core.scenarios.scenarios.filter(function (sc) { return sc.flags.diagnostic; }).length;
    var sensitivityIds = state.core.scenarios.tradeoff.sensitivity_scenario_ids || [];
    $('tradeoff-count').textContent = eligible.length + ' Pareto eligible · canonical 119 Mm³ only · ' +
      sensitivityIds.length + ' harvest sensitivity/compare excluded (100 pass, 150 conditional, 200 fail; harvest exogenous) · ' +
      (state.core.scenarios.tradeoff.allocation_scenario_ids || []).length + ' allocation-LP comparison rows (not Pareto) · ' +
      (state.core.scenarios.scenarios.length - eligible.length) + ' historical/excluded (' + preFleet +
      ' pre-fleet, ' + superseded + ' emissions-superseded, ' + diagnostic + ' diagnostic) · expected ledger ' + expected.length;
    renderAllocationComparison();
  }

  /* ---------------- Explore: parallel coordinates, Pareto, compare ---------------- */

  function exploreRows() {
    return state.compare.concat(state.live.sessionRuns);
  }

  function exploreIsLive(sc) {
    return !!(sc && sc.liveRun);
  }

  function exploreGrade(sc) {
    if (exploreIsLive(sc)) return 'live · screening_only';
    var feasibility = sc.feasibility_status ? ' · ' + feasibilityLabel(sc.feasibility_status) : '';
    if (sc.flags.canonical) return 'fleet-corrected · canonical/base · Pareto eligible';
    if (sc.family === FLEET_LADDER_FAMILY) return 'fleet-corrected · harvest sensitivity' + feasibility;
    if (sc.family === ALLOCATION_FAMILY) return 'fleet-corrected · allocation screening · reallocated' + feasibility + ' · not Pareto';
    return 'historical · not comparable' + feasibility;
  }

  function explorePassesBrushes(sc) {
    var ids = Object.keys(state.explore.brushes);
    for (var i = 0; i < ids.length; i += 1) {
      var axis = PC_AXIS_BY_ID[ids[i]];
      if (!axis) continue;
      var value = axis.get(sc);
      if (value === null || value === undefined) return false;
      var brush = state.explore.brushes[ids[i]];
      if (value < brush.min || value > brush.max) return false;
    }
    return true;
  }

  function pcDomain(axis, rows) {
    var values = [];
    rows.forEach(function (sc) {
      var value = axis.get(sc);
      if (value !== null && value !== undefined && Number.isFinite(value)) values.push(value);
    });
    if (!values.length) return { min: 0, max: 1 };
    var min = Math.min.apply(null, values);
    var max = Math.max.apply(null, values);
    if (max - min < 1e-12) {
      var pad = Math.abs(max) * 0.02 || 1;
      min -= pad;
      max += pad;
    }
    return { min: min, max: max };
  }

  function pcAxisShortUnit(axis) {
    var units = {
      objective: 'M$',
      emissions_total: 'Mt CO₂',
      national_bcw_2050: 'PJ fuel',
      pwrbcw_2050: 'PJ elec',
      bio_share_2050: '% elec',
      harvest: 'Mm³/yr',
      carbon_price_usd_per_t: '$/t',
      recovery_fraction: 'fraction',
      pwrbio_cap: 'PJ',
      nuclear_cap_gw: 'GW',
      wind_cap: '%'
    };
    return units[axis.id] || axis.unit;
  }

  function pcLineTitle(sc) {
    var bits = [sc.label, sc.scenario_id, exploreGrade(sc), sc.pareto_eligible ? 'Pareto eligible' : 'not Pareto eligible'];
    ['objective', 'emissions_total', 'national_bcw_2050', 'bio_share_2050'].forEach(function (id) {
      var axis = PC_AXIS_BY_ID[id];
      var value = axis.get(sc);
      bits.push(axis.label + ': ' + (value === null ? 'not set' : axis.format(value)));
    });
    return bits.join('\n');
  }

  function renderParallelCoordinates() {
    var chart = $('pc-chart');
    if (!chart || !state.core) return;
    var rows = exploreRows();
    var width = Math.max(960, chart.clientWidth || 0);
    var height = 518;
    var margin = { top: 106, right: 44, bottom: 34, left: 42 };
    var plotWidth = width - margin.left - margin.right;
    var plotHeight = height - margin.top - margin.bottom;
    var stepX = PC_AXES.length > 1 ? plotWidth / (PC_AXES.length - 1) : 0;
    var positions = PC_AXES.map(function (axis, index) { return margin.left + index * stepX; });
    var domains = PC_AXES.map(function (axis) { return pcDomain(axis, rows); });
    var brushIds = Object.keys(state.explore.brushes);
    var visibleCount = 0;

    function yFor(value, domain) {
      var ratio = (value - domain.min) / (domain.max - domain.min);
      return margin.top + plotHeight - Math.max(0, Math.min(1, ratio)) * plotHeight;
    }

    function valueForY(y, domain) {
      var ratio = (margin.top + plotHeight - y) / plotHeight;
      return domain.min + Math.max(0, Math.min(1, ratio)) * (domain.max - domain.min);
    }

    var svg = ['<svg viewBox="0 0 ' + width + ' ' + height + '" width="' + width + '" height="' + height + '" aria-hidden="true" focusable="false">'];

    PC_AXES.forEach(function (axis, index) {
      var x = positions[index];
      var domain = domains[index];
      var brushed = !!state.explore.brushes[axis.id];
      svg.push('<line class="pc-axis-line' + (brushed ? ' is-brushed' : '') + '" x1="' + x + '" y1="' + margin.top + '" x2="' + x + '" y2="' + (margin.top + plotHeight) + '"/>');
      for (var t = 0; t <= 2; t += 1) {
        var tickValue = domain.min + (domain.max - domain.min) * (t / 2);
        var tickY = yFor(tickValue, domain);
        var anchor = index === PC_AXES.length - 1 ? 'end' : 'start';
        var tickX = index === PC_AXES.length - 1 ? x - 7 : x + 7;
        svg.push('<line class="pc-tick-line" x1="' + (x - 5) + '" y1="' + tickY.toFixed(1) + '" x2="' + (x + 5) + '" y2="' + tickY.toFixed(1) + '"/>');
        svg.push('<text class="pc-tick" x="' + tickX + '" y="' + (tickY + 3).toFixed(1) + '" text-anchor="' + anchor + '">' + esc(axis.tick(tickValue)) + '</text>');
      }
      var labelAnchor = index === PC_AXES.length - 1 ? 'end' : 'start';
      var labelX = index === PC_AXES.length - 1 ? x + 8 : x - 8;
      svg.push('<text class="pc-axis-name" x="' + labelX + '" y="' + (margin.top - 26) + '" text-anchor="' + labelAnchor + '" transform="rotate(-38 ' + labelX + ' ' + (margin.top - 26) + ')">' + esc(axis.label + ' · ' + pcAxisShortUnit(axis)) + '</text>');
    });

    var ordered = rows.slice().sort(function (a, b) {
      var pa = explorePassesBrushes(a) ? 1 : 0;
      var pb = explorePassesBrushes(b) ? 1 : 0;
      return pa - pb;
    });

    ordered.forEach(function (sc) {
      var passes = explorePassesBrushes(sc);
      if (passes) visibleCount += 1;
      var path = '';
      var penDown = false;
      PC_AXES.forEach(function (axis, index) {
        var value = axis.get(sc);
        if (value === null || value === undefined || !Number.isFinite(value)) {
          penDown = false;
          return;
        }
        var x = positions[index];
        var y = yFor(value, domains[index]);
        path += (penDown ? 'L' : 'M') + x.toFixed(1) + ' ' + y.toFixed(1) + ' ';
        penDown = true;
      });
      if (!path) return;
      var classes = ['pc-line'];
      if (!passes) classes.push('pc-line--filtered');
      if (exploreIsLive(sc)) classes.push('pc-line--live');
      if (!sc.pareto_eligible) classes.push('pc-line--context');
      if (sc.feasibility_status === 'fail') classes.push('pc-line--infeasible');
      if (sc.scenario_id === state.selectedId) classes.push('pc-line--selected');
      var color = exploreIsLive(sc) ? '#e8a63c' : familyColor(sc.family);
      svg.push('<path class="' + classes.join(' ') + '" d="' + path.trim() + '" stroke="' + color + '" data-scenario-id="' + esc(sc.scenario_id) + '"><title>' + esc(pcLineTitle(sc)) + '</title></path>');
    });

    brushIds.forEach(function (id) {
      var index = PC_AXES.findIndex(function (axis) { return axis.id === id; });
      if (index === -1) return;
      var domain = domains[index];
      var brush = state.explore.brushes[id];
      var top = Math.min(yFor(brush.min, domain), yFor(brush.max, domain));
      var bottom = Math.max(yFor(brush.min, domain), yFor(brush.max, domain));
      var x = positions[index];
      svg.push('<line class="pc-brush-guide" x1="' + margin.left + '" y1="' + top.toFixed(1) + '" x2="' + (width - margin.right) + '" y2="' + top.toFixed(1) + '"/>');
      svg.push('<line class="pc-brush-guide" x1="' + margin.left + '" y1="' + bottom.toFixed(1) + '" x2="' + (width - margin.right) + '" y2="' + bottom.toFixed(1) + '"/>');
      svg.push('<rect class="pc-brush" x="' + (x - 9) + '" y="' + top.toFixed(1) + '" width="18" height="' + Math.max(1, bottom - top).toFixed(1) + '"/>');
    });

    PC_AXES.forEach(function (axis, index) {
      svg.push('<rect class="pc-axis-hit" data-axis="' + esc(axis.id) + '" x="' + (positions[index] - 12) + '" y="' + margin.top + '" width="24" height="' + plotHeight + '"/>');
    });
    svg.push('</svg>');
    chart.innerHTML = svg.join('');

    var svgEl = chart.querySelector('svg');
    if (!svgEl) return;

    svgEl.addEventListener('click', function (event) {
      var target = event.target;
      while (target && target !== svgEl && !target.getAttribute('data-scenario-id')) target = target.parentNode;
      if (target && target !== svgEl) selectScenario(target.getAttribute('data-scenario-id'));
    });

    var drag = null;
    var tempRect = null;
    function pointerY(event) {
      var point = svgEl.createSVGPoint();
      point.x = event.clientX;
      point.y = event.clientY;
      var matrix = svgEl.getScreenCTM();
      if (!matrix) return null;
      return point.matrixTransform(matrix.inverse()).y;
    }
    svgEl.addEventListener('pointerdown', function (event) {
      var target = event.target;
      while (target && target !== svgEl && !target.getAttribute('data-axis')) target = target.parentNode;
      if (!target || target === svgEl) return;
      var axisId = target.getAttribute('data-axis');
      var index = PC_AXES.findIndex(function (axis) { return axis.id === axisId; });
      if (index === -1) return;
      var y = pointerY(event);
      if (y === null) return;
      event.preventDefault();
      drag = { axisId: axisId, index: index, startY: Math.max(margin.top, Math.min(margin.top + plotHeight, y)) };
      tempRect = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
      tempRect.setAttribute('class', 'pc-brush-temp');
      tempRect.setAttribute('x', String(positions[index] - 10));
      tempRect.setAttribute('width', '20');
      tempRect.setAttribute('y', String(drag.startY));
      tempRect.setAttribute('height', '1');
      svgEl.appendChild(tempRect);
      try { svgEl.setPointerCapture(event.pointerId); } catch (error) { /* older pointer implementations */ }
    });
    svgEl.addEventListener('pointermove', function (event) {
      if (!drag) return;
      var y = pointerY(event);
      if (y === null) return;
      var current = Math.max(margin.top, Math.min(margin.top + plotHeight, y));
      tempRect.setAttribute('y', String(Math.min(drag.startY, current)));
      tempRect.setAttribute('height', String(Math.max(1, Math.abs(current - drag.startY))));
    });
    function finishBrush(event) {
      if (!drag) return;
      var y = pointerY(event);
      var current = y === null ? drag.startY : Math.max(margin.top, Math.min(margin.top + plotHeight, y));
      var domain = domains[drag.index];
      var axis = PC_AXES[drag.index];
      var start = drag.startY;
      if (tempRect && tempRect.parentNode) tempRect.parentNode.removeChild(tempRect);
      tempRect = null;
      var moved = Math.abs(current - start);
      drag = null;
      if (moved < 5) {
        delete state.explore.brushes[axis.id];
        announce('Cleared the ' + axis.label + ' filter.');
      } else {
        var first = valueForY(start, domain);
        var second = valueForY(current, domain);
        state.explore.brushes[axis.id] = { min: Math.min(first, second), max: Math.max(first, second) };
        announce('Filtered ' + axis.label + ' to ' + axis.format(Math.min(first, second)) + ' – ' + axis.format(Math.max(first, second)) + '.');
      }
      state.explore.formError = '';
      renderParallelCoordinates();
      updatePcFilterHint();
      updateHash();
    }
    svgEl.addEventListener('pointerup', finishBrush);
    svgEl.addEventListener('pointercancel', function () {
      if (!drag) return;
      if (tempRect && tempRect.parentNode) tempRect.parentNode.removeChild(tempRect);
      tempRect = null;
      drag = null;
    });

    renderPcAux(rows, visibleCount);
  }

  function renderPcAux(rows, visibleCount) {
    var legend = $('pc-legend');
    if (legend) {
      var families = [];
      rows.forEach(function (sc) {
        if (!exploreIsLive(sc) && families.indexOf(sc.family) === -1) families.push(sc.family);
      });
      var order = state.core.scenarios.families.map(function (f) { return f.family; });
      families.sort(function (a, b) { return order.indexOf(a) - order.indexOf(b); });
      var html = families.map(function (family) {
        return '<span class="pc-legend-item"><span class="pc-legend-swatch" style="color:' + familyColor(family) + '"></span>' + esc(shortFamily(family)) + '</span>';
      }).join('');
      if (rows.some(exploreIsLive)) {
        html += '<span class="pc-legend-item"><span class="pc-legend-swatch is-live" style="color:#e8a63c"></span>Live session · screening_only</span>';
      }
      html += '<span class="pc-legend-item"><span class="pc-legend-swatch" style="color:var(--paper);opacity:.5"></span>canonical 119 · Pareto eligible</span>';
      html += '<span class="pc-legend-item"><span class="pc-legend-swatch" style="color:#a94f31"></span>ladder · compare only (150 conditional / 200 fail)</span>';
      legend.innerHTML = html;
    }

    var formError = state.explore.formError;
    var brushIds = Object.keys(state.explore.brushes);
    var missingOnBrush = 0;
    if (brushIds.length) {
      rows.forEach(function (sc) {
        if (!explorePassesBrushes(sc)) {
          var hasMissing = brushIds.some(function (id) { return PC_AXIS_BY_ID[id] && PC_AXIS_BY_ID[id].get(sc) === null; });
          if (hasMissing) missingOnBrush += 1;
        }
      });
    }

    var chips = $('pc-chips');
    if (chips) {
      if (!brushIds.length) {
        chips.innerHTML = '<span class="filter-empty">No filters — all scenarios visible. Drag an axis or use the range form.</span>';
      } else {
        chips.innerHTML = PC_AXES.filter(function (axis) { return state.explore.brushes[axis.id]; }).map(function (axis) {
          var brush = state.explore.brushes[axis.id];
          return '<span class="filter-chip"><span><b>' + esc(axis.label) + '</b> ' + esc(axis.format(brush.min)) + ' – ' + esc(axis.format(brush.max)) + '</span>' +
            '<button type="button" data-axis="' + esc(axis.id) + '" aria-label="Remove ' + esc(axis.label) + ' filter">×</button></span>';
        }).join('');
      }
    }

    var status = $('pc-status');
    if (status) {
      var text = visibleCount + ' of ' + rows.length + ' visible · ' + state.eligible.length + ' Pareto eligible + ' +
        (state.compare.length - state.eligible.length) + ' context (ladder/allocation) + ' + state.live.sessionRuns.length + ' live';
      if (brushIds.length) text += ' · ' + brushIds.length + ' axis filter' + (brushIds.length === 1 ? '' : 's');
      if (missingOnBrush) text += ' · ' + missingOnBrush + ' hidden with missing filtered metrics';
      if (formError) text = 'Filter not applied: ' + formError + ' · ' + text;
      status.textContent = text;
    }
  }

  function ensureParetoAxes() {
    var pareto = state.explore.pareto;
    var ids = [pareto.x, pareto.y, pareto.z];
    var valid = ids.every(function (id) { return PARETO_BY_ID[id]; }) && new Set(ids).size === 3;
    if (!valid) state.explore.pareto = { x: PARETO_DEFAULTS.x, y: PARETO_DEFAULTS.y, z: PARETO_DEFAULTS.z };
  }

  function paretoSelectOptions(selected, used) {
    return PARETO_METRICS.map(function (metric) {
      var usedElsewhere = used.indexOf(metric.id) !== -1 && metric.id !== selected;
      return '<option value="' + esc(metric.id) + '"' + (metric.id === selected ? ' selected' : '') + '>' +
        esc(metric.label + ' · ' + metric.unit + ' · ' + (metric.higher ? 'maximize' : 'minimize') + (usedElsewhere ? ' · swaps' : '')) + '</option>';
    }).join('');
  }

  function syncParetoSelects() {
    var pareto = state.explore.pareto;
    var x = $('pareto-x');
    var y = $('pareto-y');
    var z = $('pareto-z');
    if (!x || !y || !z) return;
    x.innerHTML = paretoSelectOptions(pareto.x, [pareto.y, pareto.z]);
    y.innerHTML = paretoSelectOptions(pareto.y, [pareto.x, pareto.z]);
    z.innerHTML = paretoSelectOptions(pareto.z, [pareto.x, pareto.y]);
    x.value = pareto.x;
    y.value = pareto.y;
    z.value = pareto.z;
  }

  function renderPareto() {
    if (!state.core) return;
    ensureParetoAxes();
    syncParetoSelects();
    var chartEl = $('pareto-chart');
    var guard = $('pareto-guard');
    var countEl = $('pareto-count');
    var selectedEl = $('pareto-selected');
    if (!chartEl || !countEl || !selectedEl) return;
    var pareto = state.explore.pareto;
    var metrics = [PARETO_BY_ID[pareto.x], PARETO_BY_ID[pareto.y], PARETO_BY_ID[pareto.z]];
    var rows = exploreRows();
    var candidates = rows.filter(function (sc) { return sc.pareto_eligible === true; });
    var contextRows = rows.filter(function (sc) { return sc.pareto_eligible !== true; });
    var complete = [];
    var missing = [];
    candidates.forEach(function (sc) {
      var values = metrics.map(function (metric) { return metric.get(sc); });
      var absent = metrics.filter(function (metric, index) { return values[index] === null; });
      if (absent.length) missing.push({ sc: sc, fields: absent.map(function (metric) { return metric.label; }) });
      else complete.push({ sc: sc, raw: values, score: [] });
    });

    var normalized = metrics.map(function (metric, index) {
      var values = complete.map(function (row) { return row.raw[index]; });
      var min = values.length ? Math.min.apply(null, values) : 0;
      var max = values.length ? Math.max.apply(null, values) : 1;
      return values.map(function (value) {
        return max - min < 1e-12 ? 0.5 : (value - min) / (max - min);
      });
    });
    complete.forEach(function (row, rowIndex) {
      row.score = metrics.map(function (metric, index) {
        var norm = normalized[index][rowIndex];
        return metric.higher ? 1 - norm : norm;
      });
    });

    function dominates(a, b) {
      var strict = false;
      for (var i = 0; i < a.score.length; i += 1) {
        if (a.score[i] > b.score[i] + 1e-12) return false;
        if (a.score[i] < b.score[i] - 1e-12) strict = true;
      }
      return strict;
    }

    complete.forEach(function (row, index) {
      row.front = !complete.some(function (other, otherIndex) {
        return otherIndex !== index && dominates(other, row);
      });
    });

    var frontRows = complete.filter(function (row) { return row.front; });
    var xi = 0;
    var yi = 1;
    var selected = state.core.scenarioById.get(state.selectedId);
    var frontIds = new Set(frontRows.map(function (row) { return row.sc.scenario_id; }));

    if (guard) {
      var guardParts = [];
      if (contextRows.length) {
        guardParts.push(contextRows.length + ' scenario(s) shown as context but excluded from the front because pareto_eligible=false (harvest ladder, allocation-LP, and live runs).');
      }
      if (missing.length) {
        guardParts.push('Excluded for missing selected objectives: ' + missing.map(function (item) {
          return item.sc.label + ' (' + item.fields.join(', ') + ')';
        }).join('; ') + '. Missing metrics are never imputed.');
      }
      guard.hidden = !guardParts.length;
      guard.textContent = guardParts.join(' ');
    }

    if (!window.echarts) {
      chartEl.innerHTML = '<div class="empty-state" style="display:grid">ECharts failed to load. Check vendor/echarts.min.js.</div>';
      countEl.textContent = frontRows.length + ' on front · chart unavailable';
      return;
    }

    if (!state.paretoChart) {
      state.paretoChart = window.echarts.init(chartEl, null, { renderer: 'canvas' });
      state.paretoChart.on('click', function (params) {
        var meta = params && params.data && params.data.meta;
        if (!meta || !meta.id) return;
        selectScenario(meta.id);
      });
    }

    function point(row, onFront) {
      var sc = row.sc;
      var isSelected = sc.scenario_id === state.selectedId;
      return {
        value: [row.raw[xi], row.raw[yi]],
        name: sc.label,
        symbol: sc.flags.canonical ? 'circle' : 'diamond',
        symbolSize: isSelected ? (onFront ? 22 : 16) : (onFront ? 17 : 10),
        itemStyle: {
          color: exploreIsLive(sc) ? '#a94f31' : familyColor(sc.family),
          borderColor: isSelected ? '#17251d' : (onFront ? '#f2b45c' : '#fbf6e9'),
          borderWidth: isSelected ? 4 : (onFront ? 3 : 1),
          shadowBlur: onFront ? 12 : 0,
          shadowColor: 'rgba(217,138,43,0.5)'
        },
        meta: {
          id: sc.scenario_id,
          label: sc.label,
          family: shortFamily(sc.family),
          grade: exploreGrade(sc),
          front: onFront,
          metrics: metrics.map(function (metric, index) {
            return { label: metric.label, unit: metric.unit, text: metric.format(row.raw[index]) };
          })
        }
      };
    }

    var dominated = complete.filter(function (row) { return !row.front; }).map(function (row) { return point(row, false); });
    var front = frontRows.map(function (row) { return point(row, true); });
    var contextPoints = contextRows.map(function (sc) {
      var values = metrics.map(function (metric) { return metric.get(sc); });
      if (values.some(function (value) { return value === null; })) return null;
      return {
        value: [values[xi], values[yi]],
        name: sc.label,
        symbol: 'emptyCircle',
        symbolSize: 11,
        itemStyle: { color: 'rgba(157,139,108,0.45)', borderColor: '#9d8b6c', borderWidth: 1 },
        meta: {
          id: sc.scenario_id,
          label: sc.label,
          family: shortFamily(sc.family),
          grade: exploreGrade(sc),
          front: false,
          context: true,
          metrics: metrics.map(function (metric, index) {
            return { label: metric.label, unit: metric.unit, text: metric.format(values[index]) };
          })
        }
      };
    }).filter(Boolean);
    var unitNote = function (metric) { return metric.unit + ' · ' + (metric.higher ? 'maximize' : 'minimize'); };

    state.paretoChart.setOption({
      animationDuration: 480,
      textStyle: { fontFamily: 'IBM Plex Sans, Segoe UI, sans-serif', color: '#435347' },
      grid: { left: 86, right: 34, top: 52, bottom: 66, containLabel: true },
      legend: {
        bottom: 0,
        left: 'center',
        itemWidth: 11,
        itemHeight: 8,
        textStyle: { fontFamily: 'IBM Plex Mono, monospace', fontSize: 10, color: '#435347' }
      },
      tooltip: {
        trigger: 'item',
        confine: true,
        backgroundColor: '#0c1f19',
        borderColor: '#d98a2b',
        borderWidth: 1,
        padding: 0,
        textStyle: { color: '#f3ead7', fontFamily: 'IBM Plex Sans, sans-serif', fontSize: 12 },
        formatter: function (params) {
          var meta = params.data && params.data.meta;
          if (!meta) return '';
          return '<div class="chart-tip"><div class="chart-tip-head"><span>' + esc(meta.id) + '</span></div>' +
            '<div class="chart-tip-title">' + esc(meta.label) + '</div>' +
            '<div class="chart-tip-sub">' + esc(meta.family) + ' · ' + esc(meta.grade) + '</div>' +
            meta.metrics.map(function (item) {
              return '<div class="chart-tip-kv"><span>' + esc(item.label + ' (' + item.unit + ')') + '</span><b>' + esc(item.text) + '</b></div>';
            }).join('') +
            '<div class="chart-tip-kv"><span>Pareto status</span><b>' + (meta.context ? 'not Pareto eligible' : (meta.front ? 'on front' : 'dominated')) + '</b></div></div>';
        }
      },
      xAxis: {
        type: 'value',
        name: metrics[xi].label + ' (' + unitNote(metrics[xi]) + ')',
        nameLocation: 'middle',
        nameGap: 38,
        scale: true,
        nameTextStyle: { fontFamily: 'IBM Plex Mono, monospace', fontSize: 10, color: '#435347' },
        axisLabel: { fontFamily: 'IBM Plex Mono, monospace', fontSize: 10, color: '#6c786c', formatter: fmtAxis },
        splitLine: { lineStyle: { color: 'rgba(184,165,126,0.35)', type: 'dashed' } },
        axisLine: { lineStyle: { color: '#b8a57e' } }
      },
      yAxis: {
        type: 'value',
        name: metrics[yi].label + ' (' + unitNote(metrics[yi]) + ')',
        nameLocation: 'middle',
        nameGap: 58,
        scale: true,
        nameTextStyle: { fontFamily: 'IBM Plex Mono, monospace', fontSize: 10, color: '#435347' },
        axisLabel: { fontFamily: 'IBM Plex Mono, monospace', fontSize: 10, color: '#6c786c', formatter: fmtAxis },
        splitLine: { lineStyle: { color: 'rgba(184,165,126,0.35)', type: 'dashed' } },
        axisLine: { show: false }
      },
      series: [
        { name: 'Context · not Pareto eligible', type: 'scatter', data: contextPoints, emphasis: { scale: 1.3 } },
        { name: 'Dominated', type: 'scatter', data: dominated, emphasis: { scale: 1.5 } },
        { name: 'Pareto front', type: 'scatter', data: front, z: 3, emphasis: { scale: 1.4 } }
      ]
    }, true);
    state.paretoChart.resize();

    state.explore.lastFront = {
      metrics: metrics,
      rows: frontRows.slice().sort(function (a, b) {
        return a.raw[xi] - b.raw[xi] || a.raw[yi] - b.raw[yi];
      })
    };

    var labelText = frontRows.length + ' on front · ' + complete.length + ' Pareto-eligible evaluated · ' +
      contextRows.length + ' context excluded (ladder, allocation-LP, and live runs are not Pareto eligible) · ' +
      (missing.length ? missing.length + ' excluded for missing metrics' : 'no missing metrics') +
      ' · dominance on min–max normalized values · mechanically computed, not a policy frontier';
    countEl.textContent = labelText;

    if (selected) {
      var onFront = frontIds.has(selected.scenario_id);
      var paretoLabel = selected.pareto_eligible ? (onFront ? 'on front' : 'not on front') : 'not Pareto eligible';
      selectedEl.innerHTML = 'Selected <strong>' + esc(selected.label) + '</strong> ' +
        '<span class="badge ' + (onFront ? 'badge--front' : 'badge--plain') + '">' + esc(paretoLabel) + '</span> ' +
        '<span class="badge badge--plain">' + esc(exploreGrade(selected)) + '</span>';
    } else {
      selectedEl.textContent = 'Select a point to load its scenario.';
    }
  }

  function exportParetoFront() {
    var model = state.explore.lastFront;
    if (!model || !model.rows.length) {
      announce('No Pareto front rows to export.');
      return;
    }
    var header = ['rank', 'scenario_id', 'label', 'family', 'grade'].concat(model.metrics.map(function (metric) {
      return metric.label + ' (' + metric.unit + ')';
    }));
    var rows = model.rows.map(function (row, index) {
      return [index + 1, row.sc.scenario_id, row.sc.label, row.sc.family, exploreGrade(row.sc)].concat(row.raw.map(function (value) {
        return Number.isFinite(value) ? String(value) : '';
      }));
    });
    downloadCsvWithHeader('pareto_front_iteration0.csv', header, rows);
  }

  function compareRows() {
    return state.core.scenarios.scenarios.concat(state.live.sessionRuns);
  }

  function orderedCompareRows() {
    var order = new Map();
    state.core.scenarios.families.forEach(function (family, index) { order.set(family.family, index); });
    return compareRows().slice().sort(function (a, b) {
      if (exploreIsLive(a) !== exploreIsLive(b)) return exploreIsLive(a) ? 1 : -1;
      var familyDelta = (order.get(a.family) || 0) - (order.get(b.family) || 0);
      if (familyDelta !== 0) return familyDelta;
      return a.label.localeCompare(b.label);
    });
  }

  function ensureCompareSelection() {
    var ids = new Set(compareRows().map(function (sc) { return sc.scenario_id; }));
    var preferredA = FLEET_SCENARIO_ID;
    var preferredB = 'fleet_screening_ladder__screening_150m';
    if (!state.explore.compare.a || !ids.has(state.explore.compare.a)) {
      state.explore.compare.a = ids.has(preferredA) ? preferredA : (state.selectedId || null);
    }
    if (!state.explore.compare.b || !ids.has(state.explore.compare.b)) {
      state.explore.compare.b = state.selectedId && state.selectedId !== state.explore.compare.a
        ? state.selectedId
        : (ids.has(preferredB) ? preferredB : null);
    }
    if (!state.explore.compare.a) {
      var first = compareRows()[0];
      state.explore.compare.a = first ? first.scenario_id : null;
    }
    if (!state.explore.compare.b) {
      var second = compareRows()[1];
      state.explore.compare.b = second ? second.scenario_id : state.explore.compare.a;
    }
  }

  function populateCompareSelects() {
    var selectA = $('compare-a');
    var selectB = $('compare-b');
    if (!selectA || !selectB) return;
    var order = new Map();
    state.core.scenarios.families.forEach(function (family, index) { order.set(family.family, index); });
    var staticRows = state.core.scenarios.scenarios.slice().sort(function (a, b) {
      var familyDelta = (order.get(a.family) || 0) - (order.get(b.family) || 0);
      if (familyDelta !== 0) return familyDelta;
      return a.label.localeCompare(b.label);
    });
    function options(rows) {
      return rows.map(function (sc) {
        return '<option value="' + esc(sc.scenario_id) + '">' + esc(sc.label + ' · ' + shortFamily(sc.family)) + '</option>';
      }).join('');
    }
    var html = '<optgroup label="Committed ledger · ' + staticRows.length + ' scenarios">' + options(staticRows) + '</optgroup>';
    if (state.live.sessionRuns.length) {
      html += '<optgroup label="Session runs · screening_only">' + options(state.live.sessionRuns) + '</optgroup>';
    }
    selectA.innerHTML = html;
    selectB.innerHTML = html;
    selectA.value = state.explore.compare.a;
    selectB.value = state.explore.compare.b;
  }

  function compareMetricValue(metric, sc) {
    return finiteOrNull((sc.metrics || {})[metric.key]);
  }

  function compareDisplay(metric, value) {
    if (value === null) return '—';
    if (metric.percent) return fmtPct(value, 3);
    return fmt(value / (metric.scale || 1), metric.digits);
  }

  function compareDelta(metric, a, b) {
    var delta = b - a;
    if (metric.percent) {
      return {
        absolute: (delta >= 0 ? '+' : '') + fmt(delta * 100, 3) + ' pp',
        relative: a === 0 ? 'n/a (A = 0)' : (delta >= 0 ? '+' : '') + fmt(delta / Math.abs(a) * 100, 1) + '%',
        numeric: delta
      };
    }
    return {
      absolute: (delta >= 0 ? '+' : '') + fmt(delta / (metric.scale || 1), metric.digits),
      relative: a === 0 ? 'n/a (A = 0)' : (delta >= 0 ? '+' : '') + fmt(delta / Math.abs(a) * 100, 1) + '%',
      numeric: delta
    };
  }

  function dimensionSnapshot(sc) {
    var dims = sc.dimensions || {};
    var harvest = dims.harvest || {};
    var wind = dims.wind || {};
    var pwrbio = dims.pwrbio_cap;
    var pwrbioText = 'not set';
    if (pwrbio !== null && pwrbio !== undefined) {
      if (typeof pwrbio === 'object' && pwrbio.total_pj !== undefined) {
        pwrbioText = (pwrbio.basis || 'cap') + ' · ' + fmt(pwrbio.total_pj, 2) + ' PJ';
      } else if (typeof pwrbio === 'object' && pwrbio.fraction !== undefined) {
        pwrbioText = (pwrbio.basis || 'fraction') + ' · ' + fmtPct(pwrbio.fraction, 1);
      } else {
        pwrbioText = 'cap · ' + fmt(pwrbio, 2) + ' PJ';
      }
    }
    return [
      { label: 'Harvest', value: harvest.level ? harvest.level + ' · ' + fmt(harvest.m3_per_year / 1e6, 2) + ' Mm³/yr' : 'not set' },
      { label: 'Allocation', value: sc.allocation ? sc.allocation + ' · ' + (sc.allocation_role || 'reallocated') : 'observed 2024' },
      { label: 'Harvest volume', value: dims.harvest_m3_per_year === null || dims.harvest_m3_per_year === undefined ? 'not set' : fmt(dims.harvest_m3_per_year / 1e6, 2) + ' Mm³/yr' },
      { label: 'Carbon price', value: dims.carbon_price_usd_per_t === null || dims.carbon_price_usd_per_t === undefined ? 'not set' : '$' + fmt(dims.carbon_price_usd_per_t, 2) + '/t' },
      { label: 'Bio cost', value: dims.bio_cost_usd_per_gj === null || dims.bio_cost_usd_per_gj === undefined ? 'not set' : '$' + fmt(dims.bio_cost_usd_per_gj, 2) + '/GJ' },
      { label: 'Recovery', value: dims.recovery_fraction === null || dims.recovery_fraction === undefined ? 'not set' : fmtPct(dims.recovery_fraction, 1) },
      { label: 'Supply curve', value: dims.supply_curve || 'not set' },
      { label: 'Hydro', value: dims.hydro_mode || 'not set' },
      { label: 'PWRBIO cap', value: pwrbioText },
      { label: 'Nuclear cap', value: dims.nuclear_cap_gw === null || dims.nuclear_cap_gw === undefined ? 'not set' : fmt(dims.nuclear_cap_gw, 2) + ' GW' },
      { label: 'Wind cap/int', value: (wind.cap || 'none') + ' · ' + (wind.integration_limit == null ? 'no integration limit' : wind.integration_limit) + ' · $' + fmt(wind.cost_usd_per_gj, 2) + '/GJ' },
      { label: 'Zero tiers', value: Array.isArray(dims.zero_tiers) && dims.zero_tiers.length ? dims.zero_tiers.join(', ') : 'none' }
    ];
  }

  function compareDimensionRows(a, b) {
    var left = dimensionSnapshot(a);
    var right = dimensionSnapshot(b);
    var differing = [];
    var same = [];
    left.forEach(function (item, index) {
      var other = right[index];
      if (item.value === other.value) same.push(item.label);
      else differing.push({ label: item.label, a: item.value, b: other.value });
    });
    return { differing: differing, same: same, total: left.length };
  }

  function renderCompare() {
    if (!state.core) return;
    ensureCompareSelection();
    populateCompareSelects();
    var a = state.core.scenarioById.get(state.explore.compare.a);
    var b = state.core.scenarioById.get(state.explore.compare.b);
    var table = $('compare-table');
    var grade = $('compare-grade');
    var dims = $('compare-dims');
    var status = $('compare-status');
    if (!a || !b || !table || !grade || !dims || !status) return;

    grade.innerHTML =
      '<span class="badge">A · ' + esc(shortFamily(a.family)) + ' · ' + esc(exploreGrade(a)) + '</span>' +
      '<span class="badge">B · ' + esc(shortFamily(b.family)) + ' · ' + esc(exploreGrade(b)) + '</span>' +
      (a.feasibility_status ? '<span class="badge ' + feasibilityClass(a.feasibility_status) + '">A · ' + esc(feasibilityLabel(a.feasibility_status)) + '</span>' : '') +
      (b.feasibility_status ? '<span class="badge ' + feasibilityClass(b.feasibility_status) + '">B · ' + esc(feasibilityLabel(b.feasibility_status)) + '</span>' : '') +
      (a.harvest_exogenous || a.flags.harvest_exogenous ? '<span class="badge badge--ink">A · harvest exogenous</span>' : '') +
      (b.harvest_exogenous || b.flags.harvest_exogenous ? '<span class="badge badge--ink">B · harvest exogenous</span>' : '') +
      (a.scenario_id === b.scenario_id ? '<span class="badge badge--live">A and B are the same scenario</span>' : '') +
      (exploreIsLive(a) || exploreIsLive(b) ? '<span class="badge badge--live">screening_only · not policy grade</span>' : '');

    var rows = COMPARE_METRICS.filter(function (metric) {
      if (!metric.optional) return true;
      return compareMetricValue(metric, a) !== null || compareMetricValue(metric, b) !== null;
    });

    var body = rows.map(function (metric) {
      var av = compareMetricValue(metric, a);
      var bv = compareMetricValue(metric, b);
      var delta = av === null || bv === null ? null : compareDelta(metric, av, bv);
      var cls = delta && Math.abs(delta.numeric) > 1e-12 ? (delta.numeric > 0 ? 'is-pos' : 'is-neg') : '';
      return '<tr data-metric="' + esc(metric.key) + '">' +
        '<th scope="row">' + esc(metric.label) + '<span class="unit">' + esc(metric.unit) + '</span></th>' +
        '<td>' + esc(compareDisplay(metric, av)) + '</td>' +
        '<td>' + esc(compareDisplay(metric, bv)) + '</td>' +
        '<td class="' + cls + '">' + esc(delta ? delta.absolute : '—') + '</td>' +
        '<td class="' + cls + '">' + esc(delta ? delta.relative : '—') + '</td>' +
        '</tr>';
    }).join('');

    table.innerHTML = '<caption>Deltas are B − A. Relative delta uses |A|; it is shown as n/a when A = 0. Units are per row; — means the metric is missing and deltas are suppressed.</caption>' +
      '<thead><tr><th scope="col">Metric</th>' +
      '<th scope="col">A <span class="mono muted small">' + esc(a.scenario_id) + '</span></th>' +
      '<th scope="col">B <span class="mono muted small">' + esc(b.scenario_id) + '</span></th>' +
      '<th scope="col">Δ absolute</th><th scope="col">Δ relative</th></tr></thead>' +
      '<tbody>' + body + '</tbody>';

    var diff = compareDimensionRows(a, b);
    var diffHtml = diff.differing.map(function (item) {
      return '<span class="diff-chip"><b>' + esc(item.label) + '</b> ' + esc(item.a) + ' → ' + esc(item.b) + '</span>';
    }).join('');
    if (!diff.differing.length) diffHtml = '<span class="diff-chip diff-chip--same">All ' + diff.total + ' dimensions identical</span>';
    dims.innerHTML = '<span class="kicker">Differing dimensions · ' + diff.differing.length + ' of ' + diff.total + '</span>' + diffHtml;

    status.textContent = 'Comparing ' + rows.length + ' metrics · ' + diff.differing.length + ' differing dimensions · ' +
      (exploreIsLive(a) || exploreIsLive(b) ? 'one or both runs are live screening_only' : 'both runs are committed post-fix scenarios');
  }

  function aggregateLedger(output, energy) {
    var processed;
    try {
      processed = processDispatch(output, energy);
    } catch (error) {
      return null;
    }
    if (!processed) return null;
    var rows = filterDispatchRows(processed, 'ALL');
    var totals = new Map();
    rows.forEach(function (row) {
      totals.set(row.year, (totals.get(row.year) || 0) + row.value);
    });
    return {
      unit: processed.unit,
      values: YEARS.map(function (year) { return totals.has(year) ? totals.get(year) : null; }),
      note: processed.selection.note
    };
  }

  function loadOverlayOutput(id) {
    return getOutput(id).then(function (output) {
      return { ok: true, output: output };
    }, function (error) {
      return { ok: false, error: error && error.message ? error.message : String(error) };
    });
  }

  function renderCompareOverlay() {
    var frame = $('compare-overlay-frame');
    var note = $('compare-overlay-note');
    if (!frame || !note) return;
    if (!state.explore.overlay) {
      frame.hidden = true;
      if (state.compareChart) state.compareChart.clear();
      return;
    }
    frame.hidden = false;
    var token = ++state.explore.overlayToken;
    var aId = state.explore.compare.a;
    var bId = state.explore.compare.b;
    var a = state.core.scenarioById.get(aId);
    var b = state.core.scenarioById.get(bId);
    if (!a || !b) {
      note.textContent = 'Select two scenarios to overlay dispatch.';
      return;
    }
    note.textContent = 'Loading dispatch outputs for A and B…';
    var energy = state.explore.energy;
    Promise.all([loadOverlayOutput(aId), loadOverlayOutput(bId)]).then(function (results) {
      if (token !== state.explore.overlayToken || !state.explore.overlay) return;
      var left = results[0].ok ? aggregateLedger(results[0].output, energy) : null;
      var right = results[1].ok ? aggregateLedger(results[1].output, energy) : null;
      if (!left && !right) {
        note.textContent = 'No ' + energy + ' ledger is available for either scenario. ' + (results[0].error || results[1].error || '');
        if (state.compareChart) state.compareChart.clear();
        return;
      }
      if (!window.echarts) {
        note.textContent = 'ECharts failed to load; dispatch overlay is unavailable.';
        return;
      }
      if (!state.compareChart) state.compareChart = window.echarts.init($('compare-overlay-chart'), null, { renderer: 'canvas' });
      var unit = left ? left.unit : right.unit;
      var series = [];
      if (left) {
        series.push({
          name: 'A · ' + a.label,
          type: 'line',
          data: left.values,
          showSymbol: false,
          lineStyle: { width: 2.6, color: '#d98a2b' },
          itemStyle: { color: '#d98a2b' },
          areaStyle: { color: 'rgba(217,138,43,0.08)' }
        });
      }
      if (right) {
        series.push({
          name: 'B · ' + b.label,
          type: 'line',
          data: right.values,
          showSymbol: false,
          lineStyle: { width: 2.2, color: '#4f7d80', type: left && right ? 'dashed' : 'solid' },
          itemStyle: { color: '#4f7d80' }
        });
      }
      state.compareChart.setOption({
        animationDuration: 420,
        textStyle: { fontFamily: 'IBM Plex Sans, Segoe UI, sans-serif', color: '#435347' },
        grid: { left: 64, right: 28, top: 46, bottom: 44, containLabel: true },
        legend: {
          top: 0,
          left: 0,
          itemWidth: 14,
          itemHeight: 8,
          textStyle: { fontFamily: 'IBM Plex Mono, monospace', fontSize: 10, color: '#435347' }
        },
        tooltip: {
          trigger: 'axis',
          confine: true,
          backgroundColor: '#0c1f19',
          borderColor: '#d98a2b',
          borderWidth: 1,
          textStyle: { color: '#f3ead7', fontFamily: 'IBM Plex Sans, sans-serif', fontSize: 12 },
          valueFormatter: function (value) { return fmt(value, 2) + ' ' + unit; }
        },
        xAxis: {
          type: 'category',
          data: YEARS.map(String),
          axisLabel: { fontFamily: 'IBM Plex Mono, monospace', fontSize: 9, color: '#6c786c', interval: 9 },
          axisLine: { lineStyle: { color: '#b8a57e' } }
        },
        yAxis: {
          type: 'value',
          name: unit,
          scale: true,
          nameTextStyle: { fontFamily: 'IBM Plex Mono, monospace', fontSize: 10, color: '#435347' },
          axisLabel: { fontFamily: 'IBM Plex Mono, monospace', fontSize: 10, color: '#6c786c', formatter: fmtAxis },
          splitLine: { lineStyle: { color: 'rgba(184,165,126,0.35)', type: 'dashed' } }
        },
        series: series
      }, true);
      state.compareChart.resize();
      var skipped = [];
      if (!left) skipped.push('A has no ' + energy + ' ledger');
      if (!right) skipped.push('B has no ' + energy + ' ledger');
      note.textContent = 'Annual national ' + unit + ' · 2021—2070 · ' +
        (left ? left.note : '') + (right && right.note !== (left && left.note) ? ' ' + right.note : '') +
        (skipped.length ? ' · ' + skipped.join('; ') : '') +
        (a.scenario_id === b.scenario_id ? ' · A and B are the same scenario' : '');
    });
  }

  function updatePcFilterHint() {
    var select = $('pc-axis-select');
    var min = $('pc-min');
    var max = $('pc-max');
    if (!select || !min || !max) return;
    var axis = PC_AXIS_BY_ID[select.value] || PC_AXES[0];
    var domain = pcDomain(axis, exploreRows());
    var brush = state.explore.brushes[axis.id];
    min.placeholder = String(Number(domain.min.toPrecision(8)));
    max.placeholder = String(Number(domain.max.toPrecision(8)));
    min.value = brush ? String(brush.min) : '';
    max.value = brush ? String(brush.max) : '';
  }

  function bindExploreControls() {
    var form = $('pc-filter-form');
    var axisSelect = $('pc-axis-select');
    if (axisSelect && !axisSelect.options.length) {
      axisSelect.innerHTML = PC_AXES.map(function (axis) {
        return '<option value="' + esc(axis.id) + '">' + esc(axis.label + ' · ' + pcAxisShortUnit(axis)) + '</option>';
      }).join('');
    }
    if (axisSelect) {
      axisSelect.addEventListener('change', function () {
        state.explore.formError = '';
        updatePcFilterHint();
      });
    }
    if (form) {
      form.addEventListener('submit', function (event) {
        event.preventDefault();
        var axis = PC_AXIS_BY_ID[axisSelect.value];
        var min = finiteOrNull($('pc-min').value);
        var max = finiteOrNull($('pc-max').value);
        if (!axis) {
          state.explore.formError = 'choose an axis';
        } else if (min === null || max === null) {
          state.explore.formError = 'enter finite minimum and maximum values';
        } else if (min > max) {
          state.explore.formError = 'minimum must not exceed maximum';
        } else {
          state.explore.brushes[axis.id] = { min: min, max: max };
          state.explore.formError = '';
          announce('Filtered ' + axis.label + ' to ' + axis.format(min) + ' – ' + axis.format(max) + '.');
        }
        renderParallelCoordinates();
        updatePcFilterHint();
        updateHash();
      });
    }
    var chips = $('pc-chips');
    if (chips) {
      chips.addEventListener('click', function (event) {
        var button = event.target.closest('button[data-axis]');
        if (!button) return;
        delete state.explore.brushes[button.getAttribute('data-axis')];
        renderParallelCoordinates();
        updatePcFilterHint();
        updateHash();
        announce('Removed filter.');
      });
    }
    var reset = $('pc-reset');
    if (reset) {
      reset.addEventListener('click', function () {
        state.explore.brushes = {};
        state.explore.formError = '';
        renderParallelCoordinates();
        updatePcFilterHint();
        updateHash();
        announce('Reset all parallel-coordinate filters.');
      });
    }
    ['x', 'y', 'z'].forEach(function (position) {
      var select = $('pareto-' + position);
      if (!select) return;
      select.addEventListener('change', function () {
        var previous = state.explore.pareto[position];
        var chosen = select.value;
        ['x', 'y', 'z'].forEach(function (other) {
          if (other !== position && state.explore.pareto[other] === chosen) state.explore.pareto[other] = previous;
        });
        state.explore.pareto[position] = chosen;
        ensureParetoAxes();
        renderPareto();
        updateHash();
      });
    });
    var exportButton = $('pareto-export');
    if (exportButton) exportButton.addEventListener('click', exportParetoFront);
    var selectA = $('compare-a');
    var selectB = $('compare-b');
    if (selectA) {
      selectA.addEventListener('change', function () {
        state.explore.compare.a = selectA.value;
        renderCompare();
        if (state.explore.overlay) renderCompareOverlay();
        updateHash();
      });
    }
    if (selectB) {
      selectB.addEventListener('change', function () {
        state.explore.compare.b = selectB.value;
        renderCompare();
        if (state.explore.overlay) renderCompareOverlay();
        updateHash();
      });
    }
    var toggle = $('compare-overlay-toggle');
    if (toggle) {
      toggle.addEventListener('click', function () {
        state.explore.overlay = !state.explore.overlay;
        toggle.setAttribute('aria-pressed', state.explore.overlay ? 'true' : 'false');
        toggle.textContent = state.explore.overlay ? 'Hide dispatch overlay' : 'Show dispatch overlay';
        renderCompareOverlay();
        updateHash();
      });
    }
    var energy = $('compare-energy');
    if (energy) {
      energy.value = state.explore.energy;
      energy.addEventListener('change', function () {
        state.explore.energy = energy.value;
        if (state.explore.overlay) renderCompareOverlay();
        updateHash();
      });
    }
    updatePcFilterHint();
  }

  function renderExplore(options) {
    if (!state.core) return;
    var note = $('explore-mode-note');
    if (note) {
      var sensitivity = (state.core.scenarios.tradeoff.sensitivity_scenario_ids || []).length;
      var allocation = (state.core.scenarios.tradeoff.allocation_scenario_ids || []).length;
      var canonical = state.eligible.filter(function (sc) { return sc.flags.canonical; }).length;
      var noteParts = [];
      if (canonical) noteParts.push(canonical + ' canonical 119 Mm³ case (Pareto eligible)');
      if (sensitivity) noteParts.push(sensitivity + ' harvest ladder scenarios (compare only: 150 conditional, 200 fail; harvest exogenous)');
      if (allocation) noteParts.push(allocation + ' allocation-LP comparison rows (reallocated; not Pareto)');
      if (state.live.sessionRuns.length) noteParts.push(state.live.sessionRuns.length + ' live session run(s)');
      note.hidden = !noteParts.length;
      note.textContent = noteParts.length ? noteParts.join(' · ') + '. Only pareto_eligible=true rows enter the front; ladder, allocation-LP, and live rows remain context.' : '';
    }
    ensureParetoAxes();
    renderParallelCoordinates();
    renderPareto();
    renderCompare();
    var toggle = $('compare-overlay-toggle');
    if (toggle) {
      toggle.setAttribute('aria-pressed', state.explore.overlay ? 'true' : 'false');
      toggle.textContent = state.explore.overlay ? 'Hide dispatch overlay' : 'Show dispatch overlay';
    }
    var energy = $('compare-energy');
    if (energy) energy.value = state.explore.energy;
    if (state.explore.overlay && (!options || options.refreshOverlay !== false)) renderCompareOverlay();
  }

  /* ---------------- Map ---------------- */

  function quantileBreaks(values, count) {
    var sorted = values.slice().sort(function (a, b) { return a - b; });
    var breaks = [];
    for (var i = 1; i < count; i += 1) {
      var position = (sorted.length - 1) * (i / count);
      var lower = Math.floor(position);
      var upper = Math.ceil(position);
      var value = lower === upper ? sorted[lower] : sorted[lower] + (sorted[upper] - sorted[lower]) * (position - lower);
      if (breaks.length === 0 || value > breaks[breaks.length - 1]) breaks.push(value);
    }
    return breaks;
  }

  function eachGeometryCoordinate(geometry, callback) {
    if (!geometry || !geometry.coordinates) return;
    var stack = [geometry.coordinates];
    while (stack.length) {
      var item = stack.pop();
      if (!item) continue;
      if (typeof item[0] === 'number' && typeof item[1] === 'number') {
        callback(item[0], item[1]);
      } else {
        for (var i = 0; i < item.length; i += 1) stack.push(item[i]);
      }
    }
  }

  function geometryBBox(geometry) {
    var box = [Infinity, Infinity, -Infinity, -Infinity];
    eachGeometryCoordinate(geometry, function (lng, lat) {
      if (lng < box[0]) box[0] = lng;
      if (lat < box[1]) box[1] = lat;
      if (lng > box[2]) box[2] = lng;
      if (lat > box[3]) box[3] = lat;
    });
    return box;
  }

  function geometryCentroid(geometry) {
    var sumX = 0;
    var sumY = 0;
    var count = 0;
    eachGeometryCoordinate(geometry, function (lng, lat) {
      sumX += lng;
      sumY += lat;
      count += 1;
    });
    return count ? [sumX / count, sumY / count] : [0, 0];
  }

  function ringContains(lng, lat, ring) {
    var inside = false;
    for (var i = 0, j = ring.length - 1; i < ring.length; j = i, i += 1) {
      var xi = ring[i][0];
      var yi = ring[i][1];
      var xj = ring[j][0];
      var yj = ring[j][1];
      if (((yi > lat) !== (yj > lat)) && (lng < ((xj - xi) * (lat - yi)) / (yj - yi) + xi)) {
        inside = !inside;
      }
    }
    return inside;
  }

  function polygonContains(coordinates, lng, lat) {
    if (!coordinates.length || !ringContains(lng, lat, coordinates[0])) return false;
    for (var i = 1; i < coordinates.length; i += 1) {
      if (ringContains(lng, lat, coordinates[i])) return false;
    }
    return true;
  }

  function geometryContains(geometry, lng, lat) {
    if (!geometry) return false;
    if (geometry.type === 'Polygon') return polygonContains(geometry.coordinates, lng, lat);
    if (geometry.type === 'MultiPolygon') {
      return geometry.coordinates.some(function (polygon) { return polygonContains(polygon, lng, lat); });
    }
    return false;
  }

  function featureBoxIntersectsPoint(box, lng, lat) {
    return lng >= box[0] && lng <= box[2] && lat >= box[1] && lat <= box[3];
  }

  function geometrySamplePoints(geometry) {
    var points = [];
    if (geometry.type === 'Polygon' || geometry.type === 'MultiPolygon') {
      var polygons = geometry.type === 'Polygon' ? [geometry.coordinates] : geometry.coordinates;
      polygons.forEach(function (polygon) {
        var ring = polygon[0];
        if (!ring || !ring.length) return;
        points.push(ring[0]);
        points.push(ring[Math.floor(ring.length / 2)]);
      });
    }
    var centroid = geometryCentroid(geometry);
    points.push(centroid);
    var box = geometryBBox(geometry);
    points.push([(box[0] + box[2]) / 2, (box[1] + box[3]) / 2]);
    return points;
  }

  function prepareSpatialData(provinces, ecoprovinces, tiles, zoneNodes) {
    var provinceFeatures = provinces.features.map(function (feature) {
      feature._bbox = geometryBBox(feature.geometry);
      return feature;
    });
    var provinceByIso = new Map();
    provinceFeatures.forEach(function (feature) { provinceByIso.set(feature.properties.iso, feature); });

    var ecoFeatures = ecoprovinces.features.map(function (feature) {
      feature._bbox = geometryBBox(feature.geometry);
      feature._centroid = geometryCentroid(feature.geometry);
      feature._tiles = [];
      feature._provinceIso = null;
      return feature;
    });
    var ecoById = new Map();
    ecoFeatures.forEach(function (feature) { ecoById.set(feature.properties.ecoprovince_id, feature); });

    var tileById = new Map();
    var tileEco = new Map();
    var tilesByProvince = new Map();
    tiles.features.forEach(function (tile) {
      tile._bbox = geometryBBox(tile.geometry);
      tile._centroid = geometryCentroid(tile.geometry);
      tile._provinceCodes = String(tile.properties.provinces || '').split(';').filter(Boolean);
      tile._provinceIso = tile._provinceCodes.length ? (PROVINCE_ALIAS[tile._provinceCodes[0]] || 'CA-' + tile._provinceCodes[0]) : null;
      tileById.set(tile.properties.tile_id, tile);
      tile._provinceCodes.forEach(function (code) {
        var iso = PROVINCE_ALIAS[code] || 'CA-' + code;
        if (!tilesByProvince.has(iso)) tilesByProvince.set(iso, []);
        tilesByProvince.get(iso).push(tile);
      });
    });

    tiles.features.forEach(function (tile) {
      var chosen = null;
      var centroid = tile._centroid;
      ecoFeatures.some(function (eco) {
        if (!featureBoxIntersectsPoint(eco._bbox, centroid[0], centroid[1])) return false;
        if (geometryContains(eco.geometry, centroid[0], centroid[1])) { chosen = eco; return true; }
        return false;
      });
      if (!chosen) {
        var samples = [];
        var ring = tile.geometry.type === 'Polygon' ? tile.geometry.coordinates[0] : tile.geometry.coordinates[0][0];
        if (ring) {
          ring.forEach(function (point) { samples.push(point); });
        }
        samples.push([(tile._bbox[0] + tile._bbox[2]) / 2, (tile._bbox[1] + tile._bbox[3]) / 2]);
        samples.some(function (point) {
          return ecoFeatures.some(function (eco) {
            if (!featureBoxIntersectsPoint(eco._bbox, point[0], point[1])) return false;
            if (geometryContains(eco.geometry, point[0], point[1])) { chosen = eco; return true; }
            return false;
          });
        });
      }
      if (!chosen) {
        var best = Infinity;
        ecoFeatures.forEach(function (eco) {
          var dx = eco._centroid[0] - centroid[0];
          var dy = eco._centroid[1] - centroid[1];
          var distance = dx * dx + dy * dy;
          if (distance < best) { best = distance; chosen = eco; }
        });
      }
      if (chosen) {
        tileEco.set(tile.properties.tile_id, chosen.properties.ecoprovince_id);
        chosen._tiles.push(tile);
      }
    });

    ecoFeatures.forEach(function (eco) {
      var centroid = eco._centroid;
      var province = null;
      if (featureBoxIntersectsPoint(eco._bbox, centroid[0], centroid[1])) {
        province = provinceFeatures.filter(function (feature) {
          return featureBoxIntersectsPoint(feature._bbox, centroid[0], centroid[1]) &&
            geometryContains(feature.geometry, centroid[0], centroid[1]);
        })[0] || null;
      }
      if (!province && eco._tiles.length) {
        var counts = {};
        eco._tiles.forEach(function (tile) {
          tile._provinceCodes.forEach(function (code) {
            var iso = PROVINCE_ALIAS[code] || 'CA-' + code;
            counts[iso] = (counts[iso] || 0) + 1;
          });
        });
        var bestIso = Object.keys(counts).sort(function (a, b) { return counts[b] - counts[a]; })[0];
        province = bestIso ? provinceByIso.get(bestIso) : null;
      }
      eco._provinceIso = province ? province.properties.iso : null;
    });

    return {
      provinces: provinces,
      ecoprovinces: ecoprovinces,
      tiles: tiles,
      zoneNodes: zoneNodes,
      provinceFeatures: provinceFeatures,
      ecoFeatures: ecoFeatures,
      provinceByIso: provinceByIso,
      ecoById: ecoById,
      tileById: tileById,
      tileEco: tileEco,
      tilesByProvince: tilesByProvince
    };
  }

  function selectedTilesFor(selection) {
    var data = state.mapState.data;
    if (!data || !selection) return [];
    if (selection.kind === 'tile') {
      var tile = data.tileById.get(selection.id);
      return tile ? [tile] : [];
    }
    if (selection.kind === 'province') return data.tilesByProvince.get(selection.id) || [];
    if (selection.kind === 'ecoprovince') {
      var eco = data.ecoById.get(selection.id);
      return eco ? eco._tiles.slice() : [];
    }
    if (selection.kind === 'canada') return data.tiles.features.slice();
    return [];
  }

  function selectionStats(selection) {
    var tiles = selectedTilesFor(selection);
    var area = 0;
    var pj = 0;
    var over = 0;
    tiles.forEach(function (tile) {
      var a = Number(tile.properties.area_ha);
      var p = Number(tile.properties.recoverable_pj_base);
      if (Number.isFinite(a)) area += a;
      if (Number.isFinite(p)) pj += p;
      if (tile.properties.over_capacity) over += 1;
    });
    return { tiles: tiles, area: area, pj: pj, cells: tiles.length, over: over };
  }

  function buildSpatialSelection(kind, id) {
    var data = state.mapState.data;
    if (!data) return null;
    if (kind === 'province') {
      var province = data.provinceByIso.get(id);
      if (!province) return null;
      return {
        kind: 'province', id: id, title: province.properties.name, subtitle: id + ' · province',
        provinceIso: id, ecoId: null, tile: null, zoneId: null, feature: province, bbox: province._bbox
      };
    }
    if (kind === 'ecoprovince') {
      var eco = data.ecoById.get(id);
      if (!eco) return null;
      return {
        kind: 'ecoprovince', id: id, title: eco.properties.ecoprovince,
        subtitle: 'Ecoprovince ' + id + ' · ' + eco.properties.ecozone,
        provinceIso: eco._provinceIso, ecoId: id, tile: null, zoneId: null, feature: eco, bbox: eco._bbox
      };
    }
    if (kind === 'tile') {
      var tile = data.tileById.get(id);
      if (!tile) return null;
      var ecoId = data.tileEco.get(id) || null;
      return {
        kind: 'tile', id: id, title: 'RSYC tile ' + id, subtitle: 'Supply tile · ' + tile.properties.provinces,
        provinceIso: tile._provinceIso, ecoId: ecoId, tile: tile, zoneId: null, feature: tile, bbox: tile._bbox
      };
    }
    if (kind === 'zone') {
      var zone = data.zoneNodes.zones.filter(function (item) { return item.zone_id === id; })[0];
      if (!zone || !zone.anchor) return null;
      return {
        kind: 'zone', id: id, title: 'C2070 zone ' + id,
        subtitle: 'Authoritative point anchor · no polygon drawn',
        provinceIso: null, ecoId: null, tile: null, zoneId: id, zone: zone, bbox: null
      };
    }
    return null;
  }

  function selectionZoneMessage(selection) {
    if (selection.zoneId) {
      var status = 'zone filter pending';
      if (state.dispatch.processed) {
        status = state.dispatch.processed.zones.indexOf(selection.zoneId) !== -1
          ? 'dispatch filtered to zone ' + selection.zoneId
          : 'zone ' + selection.zoneId + ' is absent from this output — dispatch stays national';
      }
      return { mapped: true, text: 'Mapped through the authoritative anchor. ' + status + '. No zone polygon is drawn.' };
    }
    return {
      mapped: false,
      text: 'No documented mapping from this ' + selection.kind + ' to a C2070 zone. Dispatch and overview stay national; no zone geometry is invented.'
    };
  }

  function renderBreadcrumb() {
    var el = $('map-breadcrumb');
    if (!el) return;
    var sel = state.spatial.selection;
    var crumbs = [{ label: 'Canada', action: 'root', current: !sel, root: true }];
    if (sel) {
      if (sel.provinceIso && sel.kind !== 'province') {
        crumbs.push({ label: provinceDisplayName(sel.provinceIso), action: 'province:' + sel.provinceIso, current: false });
      }
      if (sel.kind === 'province') {
        crumbs.push({ label: sel.title, action: 'province:' + sel.id, current: true });
      } else if (sel.kind === 'ecoprovince') {
        crumbs.push({ label: sel.title, action: 'ecoprovince:' + sel.id, current: true });
      } else if (sel.kind === 'tile') {
        if (sel.ecoId) crumbs.push({ label: ecoDisplayName(sel.ecoId), action: 'ecoprovince:' + sel.ecoId, current: false });
        crumbs.push({ label: sel.id, action: 'tile:' + sel.id, current: true });
      } else if (sel.kind === 'zone') {
        crumbs.push({ label: 'Zone ' + sel.id, action: 'zone:' + sel.id, current: true });
      }
    }
    el.innerHTML = crumbs.map(function (crumb, index) {
      var html = index ? '<span class="crumb-sep" aria-hidden="true">/</span>' : '';
      if (crumb.current) {
        return html + '<span class="is-current" aria-current="page">' + esc(crumb.label) + '</span>';
      }
      return html + '<button type="button" data-spatial-nav="' + esc(crumb.action) + '"' +
        (crumb.root ? ' class="crumb-root"' : '') + '>' + esc(crumb.label) + '</button>';
    }).join('');
  }

  function provinceDisplayName(iso) {
    var data = state.mapState.data;
    var feature = data && data.provinceByIso.get(iso);
    return feature ? feature.properties.name : iso;
  }

  function ecoDisplayName(id) {
    var data = state.mapState.data;
    var feature = data && data.ecoById.get(id);
    return feature ? feature.properties.ecoprovince : id;
  }

  function renderSelectionPanel() {
    var el = $('map-selection');
    if (!el) return;
    var sel = state.spatial.selection;
    var data = state.mapState.data;
    if (!sel) {
      el.innerHTML = '<p class="selection-kicker">Linked spatial selection</p>' +
        '<h4>Start with a province</h4>' +
        '<p class="selection-empty">Click a province, an ecoprovince boundary, or an RSYC tile. The selection stays linked to the shared year and the URL hash. No C2070 zone is inferred without a documented anchor.</p>' +
        (data ? '<div class="selection-drill"><h5>Provinces</h5><div class="selection-chip-list">' +
          data.provinceFeatures.map(function (feature) {
            return '<button type="button" class="selection-chip" data-spatial-pick="province:' + esc(feature.properties.iso) + '">' +
              esc(feature.properties.name) + '</button>';
          }).join('') + '</div></div>' : '');
      return;
    }
    var stats = selectionStats(sel);
    var zoneMessage = selectionZoneMessage(sel);
    var areaText = sel.zoneId ? '—' : fmt(stats.area / 1e6, 2) + ' Mha';
    var pjText = sel.zoneId ? '—' : fmt(stats.pj, 1) + ' PJ';
    var cellsText = sel.zoneId ? 'anchor only' : stats.cells + ' RSYC tile' + (stats.cells === 1 ? '' : 's');
    var speciesText = sel.zoneId ? 'not applicable' : 'not joined in this bundle';
    var provinceText = sel.provinceIso ? provinceDisplayName(sel.provinceIso) : (sel.kind === 'zone' ? 'British Columbia anchor' : 'not inferred');
    var ecoText = sel.ecoId ? ecoDisplayName(sel.ecoId) + ' (' + sel.ecoId + ')' : (sel.kind === 'zone' ? 'no ecoprovince crosswalk' : '—');
    var facts = sel.kind === 'zone'
      ? '<div><dt>Anchor</dt><dd>' + esc(sel.zone.node_id) + '</dd></div>' +
        '<div><dt>Lon / lat</dt><dd>' + fmt(sel.zone.lon, 3) + ', ' + fmt(sel.zone.lat, 3) + '</dd></div>' +
        '<div><dt>Weight basis</dt><dd>' + esc(sel.zone.weight_basis) + '</dd></div>' +
        '<div><dt>Geometry</dt><dd>point only</dd></div>'
      : '<div><dt>Area</dt><dd>' + areaText + '</dd></div>' +
        '<div><dt>Recoverable base</dt><dd>' + pjText + '</dd></div>' +
        '<div><dt>Cells / tiles</dt><dd>' + cellsText + '</dd></div>' +
        '<div><dt>Species</dt><dd>' + speciesText + '</dd></div>' +
        '<div><dt>Province</dt><dd>' + esc(provinceText) + '</dd></div>' +
        '<div><dt>Ecoprovince</dt><dd>' + esc(ecoText) + '</dd></div>';

    var actions = '<button class="button button--quiet" type="button" data-selection-action="fit">Fit selection</button>' +
      (sel.zoneId ? '<button class="button button--quiet" type="button" data-selection-action="dispatch">Open dispatch · ' + esc(sel.zoneId) + '</button>' : '') +
      '<button class="button button--quiet" type="button" data-selection-action="reset">Reset</button>';

    var drill = '';
    if (data) {
      if (sel.kind === 'province') {
        var ecos = data.ecoFeatures.filter(function (eco) { return eco._provinceIso === sel.id; });
        drill = '<div class="selection-drill"><h5>Ecoprovinces in this province</h5><div class="selection-chip-list">' +
          (ecos.length ? ecos.map(function (eco) {
            return '<button type="button" class="selection-chip" data-spatial-pick="ecoprovince:' + esc(eco.properties.ecoprovince_id) + '">' +
              esc(eco.properties.ecoprovince) + ' · ' + eco._tiles.length + ' tiles</button>';
          }).join('') : '<span class="selection-empty">No ecoprovince centroid falls in this province.</span>') +
          '</div></div>';
      } else if (sel.kind === 'ecoprovince') {
        var ecoTiles = stats.tiles.slice().sort(function (a, b) {
          return Number(b.properties.recoverable_pj_base) - Number(a.properties.recoverable_pj_base);
        });
        drill = '<div class="selection-drill"><h5>RSYC tiles in this ecoprovince</h5><div class="selection-chip-list">' +
          (ecoTiles.length ? ecoTiles.map(function (tile) {
            return '<button type="button" class="selection-chip" data-spatial-pick="tile:' + esc(tile.properties.tile_id) + '">' +
              esc(tile.properties.tile_id) + ' · ' + fmt(tile.properties.recoverable_pj_base, 1) + ' PJ</button>';
          }).join('') : '<span class="selection-empty">No RSYC tile centroid or vertex falls in this ecoprovince.</span>') +
          '</div></div>';
      } else if (sel.kind === 'tile' && sel.ecoId) {
        var siblings = (data.ecoById.get(sel.ecoId)._tiles || []).filter(function (tile) { return tile.properties.tile_id !== sel.id; });
        drill = '<div class="selection-drill"><h5>Other tiles in this ecoprovince</h5><div class="selection-chip-list">' +
          (siblings.length ? siblings.slice(0, 24).map(function (tile) {
            return '<button type="button" class="selection-chip" data-spatial-pick="tile:' + esc(tile.properties.tile_id) + '">' +
              esc(tile.properties.tile_id) + ' · ' + fmt(tile.properties.recoverable_pj_base, 1) + ' PJ</button>';
          }).join('') : '<span class="selection-empty">No sibling tiles assigned.</span>') +
          '</div></div>';
      } else if (sel.kind === 'zone') {
        drill = '<div class="selection-drill"><h5>Other anchor</h5><div class="selection-chip-list">' +
          data.zoneNodes.zones.filter(function (zone) { return zone.anchor && zone.zone_id !== sel.id; }).map(function (zone) {
            return '<button type="button" class="selection-chip" data-spatial-pick="zone:' + esc(zone.zone_id) + '">Zone ' + esc(zone.zone_id) + '</button>';
          }).join('') + '</div></div>';
      }
    }

    var evidence = [];
    evidence.push('Geometry sources: spatial/provinces.geojson (13), spatial/ecoprovinces.geojson (36), spatial/rsyc_tiles.geojson (385).');
    if (!sel.zoneId) evidence.push('Recoverable base is the committed recoverable_pj_base field, not solved dispatch. Species composition is not present in this spatial bundle and is never imputed.');
    if (sel.kind === 'ecoprovince' || sel.kind === 'tile') evidence.push('Ecoprovince assignment uses tile-centroid/vertex containment; boundary-straddling tiles are approximate.');
    if (sel.kind === 'province') evidence.push('RSYC tiles can list more than one province; provincial sums are not additive.');
    if (sel.zoneId) evidence.push('B1/B2 coordinates come from spatial/zone_nodes.json. The other 11 zones carry explicit gaps; no polygon is fabricated.');
    if (stats.over) evidence.push(stats.over + ' tile(s) in this selection carry the over_capacity flag.');

    el.innerHTML = '<p class="selection-kicker">' + esc(sel.kind === 'zone' ? 'C2070 anchor' : 'Linked spatial selection') + '</p>' +
      '<h4>' + esc(sel.title) + '</h4>' +
      '<p class="selection-sub">' + esc(sel.subtitle) + '</p>' +
      '<dl class="selection-facts">' + facts + '</dl>' +
      '<div class="selection-zone ' + (zoneMessage.mapped ? 'is-mapped' : 'is-none') + '"><strong>C2070 zone mapping</strong>' +
        esc(zoneMessage.text) + '</div>' +
      '<div class="selection-actions">' + actions + '</div>' +
      drill +
      '<details class="selection-evidence"><summary>Evidence &amp; caveats</summary><ul>' +
        evidence.map(function (line) { return '<li>' + esc(line) + '</li>'; }).join('') +
      '</ul></details>';
  }

  function applySelectionSource(selection) {
    var map = state.mapState.map;
    if (!map || !map.getSource('spatial-selection')) return;
    var features = [];
    if (selection && selection.feature) {
      features.push({ type: 'Feature', properties: { kind: selection.kind }, geometry: selection.feature.geometry });
    }
    map.getSource('spatial-selection').setData({ type: 'FeatureCollection', features: features });
  }

  function updateAnchorSelectionState() {
    var sel = state.spatial.selection;
    state.mapState.markers.forEach(function (marker) {
      var el = marker.getElement();
      var id = el.getAttribute('data-zone-id');
      el.classList.toggle('is-selected', !!sel && sel.kind === 'zone' && sel.id === id);
    });
  }

  function fitSpatialSelection(selection, duration) {
    var map = state.mapState.map;
    if (!map || !selection) return;
    if (selection.kind === 'zone' && selection.zone) {
      map.easeTo({ center: [selection.zone.lon, selection.zone.lat], zoom: 5.2, duration: duration === undefined ? 650 : duration });
      return;
    }
    if (selection.bbox) {
      map.fitBounds([[selection.bbox[0], selection.bbox[1]], [selection.bbox[2], selection.bbox[3]]], {
        padding: 46,
        maxZoom: selection.kind === 'tile' ? 8 : 6,
        duration: duration === undefined ? 650 : duration
      });
    }
  }

  function applyDispatchZone(zoneId) {
    if (zoneId && state.dispatch.processed && state.dispatch.processed.zones.indexOf(zoneId) === -1) {
      state.dispatch.zone = 'ALL';
    } else {
      state.dispatch.zone = zoneId || 'ALL';
    }
    if ($('dispatch-zone')) {
      renderZoneOptions(state.dispatch.processed);
      if (state.dispatch.processed) renderDispatchChart();
    }
  }

  function selectSpatial(selection, options) {
    if (!selection) return;
    var opts = options || {};
    var previousZone = state.spatial.mappedZone;
    state.spatial.selection = selection;
    state.spatial.mappedZone = selection.zoneId || null;
    state.mapState.pendingSelection = null;
    if (selection.zoneId) applyDispatchZone(selection.zoneId);
    else if (previousZone) applyDispatchZone(null);
    applySelectionSource(selection);
    updateAnchorSelectionState();
    renderBreadcrumb();
    renderSelectionPanel();
    if (state.tab === 'overview' && state.core) renderOverview();
    if (state.tab === 'dispatch' && state.dispatch.processed) renderDispatchChart();
    if (opts.fit !== false) fitSpatialSelection(selection, opts.duration);
    if (!opts.skipHash) updateHash();
    if (!opts.silent) announce('Selected ' + selection.title + '.');
  }

  function clearSpatialSelection(options) {
    var opts = options || {};
    var previousZone = state.spatial.mappedZone;
    state.spatial.selection = null;
    state.spatial.mappedZone = null;
    state.mapState.pendingSelection = null;
    if (previousZone) applyDispatchZone(null);
    applySelectionSource(null);
    updateAnchorSelectionState();
    renderBreadcrumb();
    renderSelectionPanel();
    if (state.tab === 'overview' && state.core) renderOverview();
    if (opts.fit !== false && state.mapState.map) {
      state.mapState.map.fitBounds(CANADA_BOUNDS, { padding: CANADA_FIT_OPTIONS.padding, duration: opts.duration === undefined ? 600 : opts.duration });
    }
    if (!opts.skipHash) updateHash();
    if (!opts.silent) announce('Spatial selection reset.');
  }

  function restoreSelection(parsed, options) {
    var selection = buildSpatialSelection(parsed.kind, parsed.id);
    if (!selection) {
      state.mapState.pendingSelection = null;
      return false;
    }
    selectSpatial(selection, {
      skipHash: true,
      silent: true,
      fit: (options && options.fit) !== false,
      duration: options && options.duration
    });
    return true;
  }

  function spatialNavigation(action) {
    if (!action || action === 'root') {
      clearSpatialSelection();
      return;
    }
    var split = action.indexOf(':');
    if (split === -1) return;
    var kind = action.slice(0, split);
    var id = action.slice(split + 1);
    var selection = buildSpatialSelection(kind, id);
    if (selection) selectSpatial(selection);
  }

  async function initMap() {
    if (state.mapState.initialized || state.mapState.loading || state.mapState.error) return;
    state.mapState.loading = true;
    var mapState = $('map-load-state');
    mapState.hidden = false;
    mapState.classList.remove('is-error');
    mapState.textContent = 'Loading spatial bundle (provinces, ecoprovinces, 385 tiles)…';
    if (typeof window.maplibregl === 'undefined') {
      mapState.classList.add('is-error');
      mapState.textContent = 'MapLibre GL failed to load. Check vendor/maplibre-gl.js.';
      state.mapState.error = true;
      return;
    }
    try {
      var bundle = await Promise.all([
        loadJSON('spatial/provinces.geojson'),
        loadJSON('spatial/ecoprovinces.geojson'),
        loadJSON('spatial/rsyc_tiles.geojson'),
        loadJSON('spatial/zone_nodes.json')
      ]);
      var provinces = bundle[0];
      var ecoprovinces = bundle[1];
      var tiles = bundle[2];
      var zoneNodes = bundle[3];
      requireTrue(provinces.features && provinces.features.length === 13, 'expected 13 provinces, found ' + (provinces.features || []).length);
      requireTrue(ecoprovinces.features && ecoprovinces.features.length === 36, 'expected 36 ecoprovinces, found ' + (ecoprovinces.features || []).length);
      requireTrue(tiles.features && tiles.features.length === 385, 'expected 385 RSYC tiles, found ' + (tiles.features || []).length);
      requireTrue(zoneNodes.zone_count === 13 && zoneNodes.gap_count === 11 && zoneNodes.anchor_count === 2, 'zone-node contract mismatch');
      var spatialData = prepareSpatialData(provinces, ecoprovinces, tiles, zoneNodes);

      var values = tiles.features.map(function (feature) { return Number(feature.properties.recoverable_pj_base); }).filter(Number.isFinite);
      var breaks = quantileBreaks(values, 5);
      var colors = ['#f7e7c4', '#efcd8e', '#e3a955', '#c87832', '#9c4728'];
      var fillExpression = ['step', ['coalesce', ['get', 'recoverable_pj_base'], 0], colors[0]];
      breaks.forEach(function (value, index) { fillExpression.push(value, colors[index + 1]); });

      var map = new window.maplibregl.Map({
        container: 'map',
        style: {
          version: 8,
          sources: {},
          layers: [{ id: 'background', type: 'background', paint: { 'background-color': '#0c1f19' } }]
        },
        center: [-101, 58],
        zoom: 2.6,
        minZoom: 1.6,
        maxZoom: 9,
        attributionControl: false,
        dragRotate: false
      });
      state.mapState.map = map;
      map.addControl(new window.maplibregl.NavigationControl({ showCompass: false }), 'top-right');
      map.addControl(new window.maplibregl.ScaleControl({ maxWidth: 110, unit: 'metric' }), 'bottom-right');

      map.on('load', function () {
        map.addSource('provinces', { type: 'geojson', data: provinces });
        map.addSource('ecoprovinces', { type: 'geojson', data: ecoprovinces });
        map.addSource('tiles', { type: 'geojson', data: tiles });

        map.addLayer({
          id: 'province-fill',
          type: 'fill',
          source: 'provinces',
          paint: { 'fill-color': '#17382c', 'fill-opacity': 0.92 }
        });
        map.addLayer({
          id: 'province-line',
          type: 'line',
          source: 'provinces',
          paint: { 'line-color': '#cfc09c', 'line-width': 1.15, 'line-opacity': 0.82 }
        });
        map.addLayer({
          id: 'tiles-fill',
          type: 'fill',
          source: 'tiles',
          paint: { 'fill-color': fillExpression, 'fill-opacity': 0.82 }
        });
        map.addLayer({
          id: 'ecoprovince-line',
          type: 'line',
          source: 'ecoprovinces',
          paint: { 'line-color': '#8aa892', 'line-width': 0.7, 'line-opacity': 0.55, 'line-dasharray': [3, 2] }
        });
        map.addLayer({
          id: 'ecoprovince-hit',
          type: 'line',
          source: 'ecoprovinces',
          paint: { 'line-color': '#8aa892', 'line-width': 9, 'line-opacity': 0.01 }
        });
        map.addLayer({
          id: 'tiles-line',
          type: 'line',
          source: 'tiles',
          paint: { 'line-color': '#5b351f', 'line-width': 0.45, 'line-opacity': 0.6 }
        });
        map.addSource('spatial-selection', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } });
        map.addLayer({
          id: 'spatial-selection-fill',
          type: 'fill',
          source: 'spatial-selection',
          paint: { 'fill-color': '#f2b45c', 'fill-opacity': 0.18 }
        });
        map.addLayer({
          id: 'spatial-selection-line',
          type: 'line',
          source: 'spatial-selection',
          paint: { 'line-color': '#f2b45c', 'line-width': 2.2, 'line-opacity': 0.95 }
        });

        map.on('click', function (event) {
          var tileFeatures = map.queryRenderedFeatures(event.point, { layers: ['tiles-fill'] });
          if (tileFeatures.length) {
            var tileId = tileFeatures[0].properties.tile_id;
            var tileSelection = buildSpatialSelection('tile', tileId);
            if (tileSelection) selectSpatial(tileSelection);
            return;
          }
          var ecoBox = [[event.point.x - 5, event.point.y - 5], [event.point.x + 5, event.point.y + 5]];
          var ecoFeatures = map.queryRenderedFeatures(ecoBox, { layers: ['ecoprovince-hit'] });
          if (ecoFeatures.length) {
            var ecoSelection = buildSpatialSelection('ecoprovince', ecoFeatures[0].properties.ecoprovince_id);
            if (ecoSelection) selectSpatial(ecoSelection);
            return;
          }
          var provinceFeatures = map.queryRenderedFeatures(event.point, { layers: ['province-fill'] });
          if (provinceFeatures.length) {
            var provinceSelection = buildSpatialSelection('province', provinceFeatures[0].properties.iso);
            if (provinceSelection) selectSpatial(provinceSelection);
            return;
          }
          if (state.spatial.selection) clearSpatialSelection({ fit: false, silent: true });
        });
        map.on('mouseenter', 'tiles-fill', function () { map.getCanvas().style.cursor = 'pointer'; });
        map.on('mouseleave', 'tiles-fill', function () { map.getCanvas().style.cursor = ''; });
        map.on('mouseenter', 'province-fill', function () { map.getCanvas().style.cursor = 'pointer'; });
        map.on('mouseleave', 'province-fill', function () { map.getCanvas().style.cursor = ''; });
        map.on('mouseenter', 'ecoprovince-line', function () { map.getCanvas().style.cursor = 'pointer'; });
        map.on('mouseleave', 'ecoprovince-line', function () { map.getCanvas().style.cursor = ''; });

        applyMapVisibility();
        mapState.hidden = true;
        $('map-legend').hidden = false;
        renderMapLegend(breaks, colors);
        renderMapStats(provinces, ecoprovinces, tiles, zoneNodes);
        addZoneAnchors(map, zoneNodes);
        applyMapVisibility();
        state.mapState.initialized = true;
        state.mapState.loading = false;
        state.mapState.data = spatialData;
        state.mapState.data.breaks = breaks;
        state.mapState.data.colors = colors;
        map.resize();
        if (state.mapState.pendingSelection) {
          var pending = state.mapState.pendingSelection;
          state.mapState.pendingSelection = null;
          restoreSelection(pending, { duration: 0, fit: true });
        } else {
          map.fitBounds(CANADA_BOUNDS, { padding: CANADA_FIT_OPTIONS.padding, duration: 0 });
        }
        renderBreadcrumb();
        renderSelectionPanel();
      });
      $('map-fit').onclick = function () {
        if (state.mapState.pendingSelection) state.mapState.pendingSelection = null;
        map.fitBounds(CANADA_BOUNDS, { padding: CANADA_FIT_OPTIONS.padding, duration: 700 });
      };
      $('map-reset').onclick = function () { clearSpatialSelection(); };
      $('map-breadcrumb').onclick = function (event) {
        var button = event.target.closest('button[data-spatial-nav]');
        if (!button) return;
        spatialNavigation(button.getAttribute('data-spatial-nav'));
      };
      $('map-selection').onclick = function (event) {
        var pick = event.target.closest('[data-spatial-pick]');
        if (pick) {
          spatialNavigation(pick.getAttribute('data-spatial-pick'));
          return;
        }
        var action = event.target.closest('[data-selection-action]');
        if (!action) return;
        var name = action.getAttribute('data-selection-action');
        if (name === 'reset') clearSpatialSelection();
        else if (name === 'fit' && state.spatial.selection) fitSpatialSelection(state.spatial.selection);
        else if (name === 'dispatch') activateTab('dispatch');
      };
    } catch (error) {
      state.mapState.loading = false;
      state.mapState.error = true;
      mapState.classList.add('is-error');
      mapState.textContent = 'Spatial bundle failed its guard: ' + error.message;
    }
  }

  function addZoneAnchors(map, zoneNodes) {
    state.mapState.markers.forEach(function (marker) { marker.remove(); });
    state.mapState.markers = [];
    var anchors = zoneNodes.zones.filter(function (zone) { return zone.anchor; });
    anchors.forEach(function (zone) {
      var element = document.createElement('div');
      element.className = 'anchor-label';
      element.textContent = zone.zone_id;
      element.setAttribute('data-zone-id', zone.zone_id);
      element.addEventListener('click', function (event) {
        event.stopPropagation();
        var selection = buildSpatialSelection('zone', zone.zone_id);
        if (selection) selectSpatial(selection);
      });
      var popup = new window.maplibregl.Popup({ closeButton: true, offset: 18 })
        .setHTML('<h4>C2070 zone ' + esc(zone.zone_id) + '</h4>' +
          '<div class="popup-grid"><span>Node</span><b>' + esc(zone.node_id) + '</b>' +
          '<span>Lon / lat</span><b>' + fmt(zone.lon, 4) + ', ' + fmt(zone.lat, 4) + '</b>' +
          '<span>Weight basis</span><b>' + esc(zone.weight_basis) + '</b></div>' +
          '<p style="margin-top:6px;color:#6c786c;font-size:11px">Authoritative anchor; no zone polygon is drawn.</p>');
      var marker = new window.maplibregl.Marker({ element: element, anchor: 'bottom' })
        .setLngLat([zone.lon, zone.lat]).setPopup(popup).addTo(map);
      state.mapState.markers.push(marker);
    });
  }

  function applyMapVisibility() {
    var map = state.mapState.map;
    if (!map || !map.getLayer('province-fill')) return;
    var provinces = $('layer-provinces').checked;
    var ecoprovinces = $('layer-ecoprovinces').checked;
    var tiles = $('layer-tiles').checked;
    var anchors = $('layer-anchors').checked;
    map.setLayoutProperty('province-fill', 'visibility', provinces ? 'visible' : 'none');
    map.setLayoutProperty('province-line', 'visibility', provinces ? 'visible' : 'none');
    map.setLayoutProperty('ecoprovince-line', 'visibility', ecoprovinces ? 'visible' : 'none');
    map.setLayoutProperty('ecoprovince-hit', 'visibility', ecoprovinces ? 'visible' : 'none');
    map.setLayoutProperty('tiles-fill', 'visibility', tiles ? 'visible' : 'none');
    map.setLayoutProperty('tiles-line', 'visibility', tiles ? 'visible' : 'none');
    state.mapState.markers.forEach(function (marker) {
      marker.getElement().style.display = anchors ? '' : 'none';
    });
  }

  function renderMapLegend(breaks, colors) {
    var labels = [];
    var previous = 0;
    breaks.forEach(function (value, index) {
      labels.push({ color: colors[index], text: fmt(previous, 1) + ' – ' + fmt(value, 1) });
      previous = value;
    });
    labels.push({ color: colors[colors.length - 1], text: fmt(previous, 1) + ' +' });
    $('map-legend-items').innerHTML = labels.map(function (item) {
      return '<div class="legend-class"><i style="background:' + item.color + '"></i><span>' + item.text + '</span></div>';
    }).join('');
  }

  function renderMapStats(provinces, ecoprovinces, tiles, zoneNodes) {
    var totalPj = tiles.features.reduce(function (sum, feature) {
      var value = Number(feature.properties.recoverable_pj_base);
      return sum + (Number.isFinite(value) ? value : 0);
    }, 0);
    $('map-stats').innerHTML =
      '<div><dt>Provinces</dt><dd>' + provinces.features.length + '</dd></div>' +
      '<div><dt>Ecoprovinces</dt><dd>' + ecoprovinces.features.length + '</dd></div>' +
      '<div><dt>RSYC tiles</dt><dd>' + tiles.features.length + '</dd></div>' +
      '<div><dt>Tile recoverable base</dt><dd>' + fmt(totalPj, 1) + ' PJ</dd></div>' +
      '<div><dt>Zone anchors</dt><dd>' + zoneNodes.anchor_count + ' / ' + zoneNodes.zone_count + '</dd></div>' +
      '<div><dt>Zone gaps</dt><dd>' + zoneNodes.gap_count + '</dd></div>';
    var gaps = zoneNodes.zones.filter(function (zone) { return zone.gap; });
    $('gap-zones').innerHTML = gaps.map(function (zone) {
      return '<span class="zone-chip" title="' + esc(zone.gap_reason) + '">' + esc(zone.zone_id) + '</span>';
    }).join('');
  }

  /* ---------------- OSeCAN ---------------- */

  function populateOsecanControls() {
    var harvest = $('osecan-harvest');
    harvest.innerHTML = [
      ['100', '100 Mm³ (scenario low)'],
      ['119', '119 Mm³ (observed 2024, base)'],
      ['150', '150 Mm³ (scenario high, conditional)']
    ].map(function (row) { return '<option value="' + row[0] + '">' + row[1] + '</option>'; }).join('');
    harvest.value = String(state.osecan.harvest);

    var recovery = $('osecan-recovery');
    recovery.innerHTML = [
      ['0.35', '0.35 — low recovery'],
      ['0.6', '0.60 — base recovery'],
      ['0.75', '0.75 — high recovery']
    ].map(function (row) { return '<option value="' + row[0] + '">' + row[1] + '</option>'; }).join('');
    recovery.value = String(state.osecan.recovery);

    var cost = $('osecan-cost');
    cost.innerHTML = '<option value="weighted">Weighted across consumed tiers</option>' +
      state.core.supply.tiers.map(function (tier) {
        return '<option value="' + tier.tier + '">' + tier.tier + ' — $' + fmt(tier.variable_cost_usd_per_gj, 3) + '/GJ</option>';
      }).join('');
    cost.value = state.osecan.cost;
  }

  function bindOsecanControls() {
    populateOsecanControls();
    $('osecan-harvest').addEventListener('change', function (event) {
      state.osecan.harvest = Number(event.target.value);
      renderOsecan();
    });
    $('osecan-recovery').addEventListener('change', function (event) {
      state.osecan.recovery = Number(event.target.value);
      renderOsecan();
    });
    $('osecan-cost').addEventListener('change', function (event) {
      state.osecan.cost = event.target.value;
      renderOsecan();
    });
    $('export-limits').addEventListener('click', exportActivityLimits);
    $('export-costs').addEventListener('click', exportVariableCosts);
    $('osecan-queue').addEventListener('click', queueOsecanScenario);
    qsa('.layer-toggles input').forEach(function (input) {
      input.addEventListener('change', applyMapVisibility);
    });
  }

  function computeOsecan() {
    var core = state.core;
    var supply = core.supply;
    var basis = supply.supply_basis;
    var observed = Number(basis.harvest_basis.observed_national_harvest_m3);
    var referenceIndex = 2050 - YEAR_FIRST;
    var referenceNational = Number(basis.national_cap_pj_by_year.base[referenceIndex]);
    var factor = (state.osecan.harvest * 1e6 / observed) * (state.osecan.recovery / 0.6);
    var requested = referenceNational * factor;
    var tiers = supply.tiers.map(function (tier) {
      return {
        tier: tier.tier,
        technology: tier.technology,
        cap: Number(tier.incremental_cap_pj),
        cost: Number(tier.variable_cost_usd_per_gj),
        costBasis: tier.cost_basis,
        allocated: 0
      };
    });
    var tierSum = tiers.reduce(function (sum, tier) { return sum + tier.cap; }, 0);
    var remaining = Math.min(requested, tierSum);
    tiers.forEach(function (tier) {
      var take = Math.max(0, Math.min(remaining, tier.cap));
      tier.allocated = take;
      remaining -= take;
    });
    var delivered = tiers.reduce(function (sum, tier) { return sum + tier.allocated; }, 0);
    var weightedCost = delivered > 0
      ? tiers.reduce(function (sum, tier) { return sum + tier.allocated * tier.cost; }, 0) / delivered
      : 0;
    var selectedCost = state.osecan.cost === 'weighted'
      ? weightedCost
      : Number((tiers.filter(function (tier) { return tier.tier === state.osecan.cost; })[0] || tiers[0]).cost);
    var bcBase = Number(basis.bc_zonal_total_pj);
    var bc = Math.min(delivered, bcBase * factor);
    var rest = Math.max(0, delivered - bc);
    var over = requested > tierSum + 1e-6;
    var tierSumCheck = Math.abs(tiers.reduce(function (sum, tier) { return sum + tier.cap; }, 0) - Number(supply.tier_sum_pj)) <= 1e-6;
    var residual = Number(supply.reconciliation.max_abs_tier_residual_pj);
    return {
      harvest: state.osecan.harvest,
      recovery: state.osecan.recovery,
      factor: factor,
      observed: observed,
      referenceNational: referenceNational,
      requested: requested,
      delivered: delivered,
      bc: bc,
      rest: rest,
      bcBase: bcBase,
      tierSum: tierSum,
      tiers: tiers,
      weightedCost: weightedCost,
      selectedCost: selectedCost,
      over: over,
      tierSumCheck: tierSumCheck,
      residual: residual,
      costMode: state.osecan.cost
    };
  }

  function renderOsecan() {
    if (!state.core) return;
    var model = computeOsecan();
    state.osecan.lastModel = model;
    $('osecan-national').textContent = fmt(model.delivered, 2);
    $('osecan-bc').textContent = fmt(model.bc, 2);
    $('osecan-rest').textContent = fmt(model.rest, 2);
    $('osecan-cost-value').textContent = '$' + fmt(model.selectedCost, 3);

    var validation = $('osecan-validation');
    if (model.tierSumCheck && !model.over && model.residual <= 1e-6) {
      validation.className = 'validation-strip';
      validation.innerHTML = '✓ tier-sum validated · 4 tiers = ' + fmt(model.tierSum, 3) + ' PJ · max reconciliation residual ' + fmt(model.residual, 6) + ' PJ';
    } else {
      validation.className = 'validation-strip is-warn';
      validation.innerHTML = (model.over ? '! requested ' + fmt(model.requested, 2) + ' PJ exceeds tier-sum ceiling ' + fmt(model.tierSum, 2) + ' PJ — output clamped. ' : '') +
        (model.tierSumCheck ? '' : '! tier sum does not reconcile. ') +
        (model.residual > 1e-6 ? '! reconciliation residual ' + fmt(model.residual, 6) + ' PJ. ' : '');
    }

    var note = 'Reference 2050 cap: ' + fmt(model.referenceNational, 2) + ' PJ at 119 Mm³ / 0.60. ' +
      'Requested target: ' + fmt(model.requested, 2) + ' PJ' + (model.over ? ' → clamped to ' + fmt(model.delivered, 2) + ' PJ.' : '.') +
      ' BC/rest split uses the committed BC zonal total of ' + fmt(model.bcBase, 2) + ' PJ, scaled proportionally.';
    $('osecan-result-note').textContent = note;

    var stack = model.tiers.map(function (tier) {
      if (tier.allocated <= 0) return '';
      var width = model.delivered > 0 ? (tier.allocated / model.delivered) * 100 : 0;
      return '<div class="tier-seg" style="width:' + width + '%;background:' + TIER_COLORS[tier.tier] +
        '" title="' + tier.tier + ': ' + fmt(tier.allocated, 2) + ' PJ"><span>' + tier.tier + '</span></div>';
    }).join('');
    $('osecan-tier-stack').innerHTML = stack || '<div class="tier-seg" style="width:100%;background:#d6c6a5"></div>';

    var rows = model.tiers.map(function (tier) {
      return '<tr><td>' + tier.tier + '</td><td>' + esc(tier.technology) + '</td>' +
        '<td class="num">' + fmt(tier.cap, 3) + '</td>' +
        '<td class="num">' + fmt(tier.allocated, 3) + '</td>' +
        '<td class="num">$' + fmt(tier.cost, 3) + '</td>' +
        '<td>' + esc(tier.costBasis) + '</td></tr>';
    }).join('');
    $('osecan-tier-table').innerHTML = '<caption>Tier allocation at ' + model.harvest + ' Mm³ / recovery ' + fmt(model.recovery, 2) + '</caption>' +
      '<thead><tr><th>Tier</th><th>Technology</th><th class="num">Cap (PJ)</th><th class="num">Allocated (PJ)</th><th class="num">Cost ($/GJ)</th><th>Cost basis</th></tr></thead><tbody>' + rows + '</tbody>';

    var slug = 'h' + model.harvest + 'm_r' + String(Math.round(model.recovery * 100)).padStart(3, '0');
    $('export-note').innerHTML = 'REGION,TECHNOLOGY,YEAR,VALUE · national tier rows, 2021—2070 · ' +
      'activity limits in PJ fuel/yr · variable cost in USD/GJ · <span class="mono">SUPBCW_activity_limits_' + slug + '.csv</span>';
  }

  function tierCsvRows(model, valueSelector) {
    var rows = [];
    YEARS.forEach(function (year) {
      model.tiers.forEach(function (tier) {
        rows.push(['CAN', tier.technology, year, valueSelector(tier)]);
      });
    });
    return rows;
  }

  function csvCell(value) {
    var text = String(value);
    if (/[",\n]/.test(text)) return '"' + text.replace(/"/g, '""') + '"';
    return text;
  }

  function downloadCsvWithHeader(filename, header, rows) {
    var lines = [header.map(csvCell).join(',')];
    rows.forEach(function (row) {
      lines.push(row.map(csvCell).join(','));
    });
    var blob = new Blob([lines.join('\n') + '\n'], { type: 'text/csv;charset=utf-8' });
    var url = URL.createObjectURL(blob);
    var link = document.createElement('a');
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.setTimeout(function () { URL.revokeObjectURL(url); }, 1500);
    announce('Downloaded ' + filename);
  }

  function downloadCsv(filename, rows) {
    downloadCsvWithHeader(filename, ['REGION', 'TECHNOLOGY', 'YEAR', 'VALUE'], rows);
  }

  function exportActivityLimits() {
    var model = state.osecan.lastModel || computeOsecan();
    var slug = 'h' + model.harvest + 'm_r' + String(Math.round(model.recovery * 100)).padStart(3, '0');
    var rows = tierCsvRows(model, function (tier) { return Number(tier.allocated).toFixed(6); });
    downloadCsv('SUPBCW_activity_limits_' + slug + '.csv', rows);
  }

  function exportVariableCosts() {
    var model = state.osecan.lastModel || computeOsecan();
    var slug = 'h' + model.harvest + 'm_r' + String(Math.round(model.recovery * 100)).padStart(3, '0');
    var rows = tierCsvRows(model, function (tier) { return Number(tier.cost).toFixed(6); });
    downloadCsv('SUPBCW_variable_cost_' + slug + '.csv', rows);
  }

  /* ---------------- Live runner ---------------- */

  function liveApi() { return window.ForestLedgerApi || null; }

  function constraintSets() {
    return state.live.constraints && Array.isArray(state.live.constraints.sets)
      ? state.live.constraints.sets
      : [];
  }

  function constraintSetById(id) {
    var sets = constraintSets();
    for (var i = 0; i < sets.length; i += 1) {
      if (sets[i] && sets[i].set_id === id) return sets[i];
    }
    if (id === 'screening_v0') return { set_id: 'screening_v0', status: 'screening_only', policy_grade: false, available: true, defaults: FALLBACK_DEFAULTS };
    if (id === 'policy_test_v1') return { set_id: 'policy_test_v1', status: 'draft', policy_grade: false, available: false };
    return null;
  }

  function renderConstraintSelector() {
    var select = $('run-constraint-set');
    if (!select) return;
    var sets = constraintSets();
    var live = state.live.mode === 'live' || state.live.mode === 'no-runs' || state.live.mode === 'readonly';
    var options = [];
    if (sets.length) {
      sets.forEach(function (set) {
        var available = set.available !== false;
        var suffix = set.set_id === 'policy_test_v1'
          ? (available ? ' — draft · policy_grade=false' : ' — unavailable')
          : ' — screening only';
        options.push('<option value="' + esc(set.set_id) + '"' +
          (available && (set.set_id === 'screening_v0' || live) ? '' : ' disabled') + '>' +
          esc(set.set_id + suffix) + '</option>');
      });
    } else {
      options.push('<option value="screening_v0">screening_v0 — screening only</option>');
      options.push('<option value="policy_test_v1" disabled>policy_test_v1 — unavailable in ' + esc(state.live.mode === 'static' ? 'static mode' : 'this mode') + '</option>');
    }
    select.innerHTML = options.join('');
    var current = select.value;
    if (!current || !constraintSetById(current)) {
      var preferred = (state.live.constraints && state.live.constraints.default_set_id) || 'screening_v0';
      select.value = constraintSetById(preferred) ? preferred : (sets[0] ? sets[0].set_id : 'screening_v0');
    }
    renderConstraintBadge();
  }

  function renderConstraintBadge() {
    var badge = $('run-constraint-badge');
    var flagTitle = $('run-policy-flag-title');
    var flagText = $('run-policy-flag-text');
    var select = $('run-constraint-set');
    if (!badge || !select) return;
    var set = constraintSetById(select.value);
    if (!set) {
      badge.textContent = 'constraint set unavailable';
      return;
    }
    if (select.value === 'policy_test_v1') {
      var available = set.available !== false;
      badge.textContent = available
        ? 'draft · policy_grade=false · Stage 1 reserve/build caps'
        : 'policy_test_v1 unavailable — screening only';
      if (flagTitle) flagTitle.textContent = available ? 'policy_test_v1 · draft · policy_grade=false' : 'policy_test_v1 unavailable';
      if (flagText) flagText.textContent = available
        ? 'Stage-1 draft: national peak-proxy reserve margin, capacity credits, build rates, and explicit caps. Not policy-grade; no transmission, timeslices, curtailment, or unit commitment.'
        : 'The policy constraint set could not be loaded. Select screening_v0 or restart the live server with the policy file available.';
    } else {
      badge.textContent = 'screening_only · policy_grade=false';
      if (flagTitle) flagTitle.textContent = 'screening_only · policy_grade=false';
      if (flagText) flagText.textContent = 'No reserve margin, transmission, curtailment, or build-rate constraints. Never policy or forecast.';
    }
  }

  function syncHarvestCustom() {
    var select = $('run-harvest');
    var customField = $('run-harvest-custom-field');
    var customInput = $('run-harvest-custom');
    if (!select || !customField || !customInput) return;
    var custom = select.value === 'custom';
    customField.hidden = !custom;
    customInput.required = custom;
    if (custom && !customInput.value) {
      customInput.value = String(Math.round(state.live.defaults.default_harvest_level_m3_per_year || 118977339));
    }
  }

  function applyRunDefaults(defaults) {
    var d = defaults || FALLBACK_DEFAULTS;
    state.live.defaults = d;
    var harvest = d.default_harvest_level_m3_per_year || 118977339;
    var levelKey = String(Math.round(harvest / 1e6));
    if ($('run-harvest')) {
      $('run-harvest').value = Object.prototype.hasOwnProperty.call(d.harvest_levels_m3_per_year || {}, levelKey) ? levelKey : '119';
    }
    if ($('run-harvest-custom')) $('run-harvest-custom').value = String(harvest);
    if ($('run-recovery')) $('run-recovery').value = String(d.default_recovery_fraction == null ? 0.6 : d.default_recovery_fraction);
    if ($('run-cost')) $('run-cost').value = d.cost_basis || 'adopted_rest_of_canada_curve';
    if ($('run-carbon')) $('run-carbon').value = String(d.carbon_price_usd_per_tco2e_2026 == null ? 115 : d.carbon_price_usd_per_tco2e_2026);
    if ($('run-hydro')) $('run-hydro').value = d.hydro_mode || 'cap_2021';
    if ($('run-pwrbio')) $('run-pwrbio').value = String(d.pwr_bio_cap_fraction == null ? 0.05 : d.pwr_bio_cap_fraction);
    if ($('run-nuclear')) $('run-nuclear').value = String(d.nuclear_cap_gw == null ? 0 : d.nuclear_cap_gw);
    if ($('run-wind-cost')) $('run-wind-cost').value = String(d.wind_cost_usd_per_gj == null ? 3 : d.wind_cost_usd_per_gj);
    if ($('run-wind-cap')) $('run-wind-cap').value = String(d.wind_cap_fraction == null ? 0.2 : d.wind_cap_fraction);
    if ($('run-t3')) $('run-t3').value = String(d.t3_cap_pj == null ? 39.873714 : d.t3_cap_pj);
    if ($('run-t4')) $('run-t4').value = String(d.t4_cap_pj == null ? 64.265464 : d.t4_cap_pj);
    renderConstraintSelector();
    syncHarvestCustom();
    updateFormDisabled();
  }

  function updateFormDisabled() {
    var mode = state.live.mode;
    var profile = roleProfile();
    var disabled = state.live.busy || mode === 'checking' || mode === 'static' || mode === 'readonly' || mode === 'degraded' || profile.forestryLocked;
    qsa('#run-form input, #run-form select').forEach(function (input) { input.disabled = disabled; });
    var activeRun = Boolean(state.live.activeRun);
    var create = $('run-create');
    var queue = $('run-queue');
    if (create) create.disabled = disabled || activeRun;
    if (queue) queue.disabled = state.live.busy || mode !== 'live' || !state.live.createdScenario || activeRun || profile.forestryLocked;
    var osecanQueue = $('osecan-queue');
    if (osecanQueue) {
      osecanQueue.disabled = state.live.busy || mode !== 'live' || activeRun;
      if (profile.forestryLocked || profile.energyReadOnly) osecanQueue.disabled = true;
    }
    var cancel = $('run-cancel');
    if (cancel) {
      cancel.hidden = !activeRun;
      cancel.disabled = !activeRun || state.live.busy || state.live.cancelBusy || profile.forestryLocked;
    }
  }

  function setModeBadge(mode, detail) {
    var badge = $('mode-badge');
    var text = $('mode-badge-text');
    if (!badge || !text) return;
    badge.classList.remove('is-checking', 'is-live', 'is-static', 'is-readonly');
    var label = 'Checking live API…';
    if (mode === 'live' || mode === 'no-runs') {
      badge.classList.add('is-live');
      label = mode === 'live' ? 'Live API · runner ready' : 'Live API · runs disabled';
    } else if (mode === 'readonly') {
      badge.classList.add('is-readonly');
      label = 'Live API · read-only';
    } else if (mode === 'static') {
      badge.classList.add('is-static');
      label = 'Static mode · no backend';
    } else if (mode === 'degraded') {
      badge.classList.add('is-static');
      label = 'Live API · defaults unavailable';
    }
    text.textContent = label;
    badge.title = detail || label;
  }

  function renderRunMode() {
    var mode = state.live.mode;
    var banner = $('run-mode-banner');
    var title = $('run-mode-title');
    var text = $('run-mode-text');
    if (!banner || !title || !text) return;
    banner.classList.remove('is-live', 'is-readonly');
    if (mode === 'live') {
      banner.classList.add('is-live');
      title.textContent = 'Live runner ready — screening or draft policy.';
      text.textContent = 'Create a scenario, queue it, and watch SSE status. screening_v0 is screening_only; policy_test_v1 is a draft and policy_grade=false. Neither is Pareto eligible in the canonical ledger.';
      setModeBadge('live', 'POST /api/scenarios and /api/runs are available.');
    } else if (mode === 'no-runs') {
      banner.classList.add('is-live');
      title.textContent = 'Live API connected; run queueing is disabled.';
      text.textContent = 'Read-only scenario and constraint endpoints respond, but the server needs --allow-runs before POST /api/runs will accept work. Static views still work.';
      setModeBadge('no-runs', 'The live API is up without --allow-runs.');
    } else if (mode === 'readonly') {
      banner.classList.add('is-readonly');
      var role = roleProfile();
      title.textContent = role.forestryLocked ? 'Read-only role — create and queue are disabled.' : 'Live API is read-only.';
      text.textContent = role.forestryLocked
        ? 'Deployment role: ' + role.label + '. Run creation, queueing, and forestry edits are disabled. The committed static views and OSeCAN exports remain available.'
        : 'Create and queue are disabled. The committed static views and OSeCAN exports remain available.';
      setModeBadge('readonly', 'The server is running with --read-only.');
    } else if (mode === 'degraded') {
      title.textContent = 'Live API connected, but screening defaults failed to load.';
      text.textContent = 'The canonical screening_v0 payload did not validate. Create and queue are disabled rather than running with guessed defaults.';
      setModeBadge('degraded', 'GET /api/constraints failed validation.');
    } else if (mode === 'static') {
      title.textContent = 'Static mode — no backend reachable.';
      text.textContent = 'Showing the committed iteration-0 scenarios and outputs. policy_test_v1 is unavailable in static mode; start the FastAPI server with --allow-runs to use the live constraint-set selector.';
      setModeBadge('static', 'GET /api/health failed; using precomputed data only.');
    } else {
      title.textContent = 'Checking live API…';
      text.textContent = 'Static views remain available if no backend responds.';
      setModeBadge('checking');
    }
    renderConstraintSelector();
    updateFormDisabled();

    var osecanBanner = $('osecan-run-banner');
    var osecanNote = $('osecan-live-note');
    var osecanCopy = {
      live: {
        banner: '<span class="needs-run-mark">i</span><strong>Live runner available — screening or draft policy.</strong> “Queue this scenario” creates a live scenario from the calculator levers; screening and policy_test_v1 results are policy_grade=false.',
        note: 'Queue this scenario is available.',
        status: 'Defaults loaded from screening_v0. No run yet.'
      },
      'no-runs': {
        banner: '<span class="needs-run-mark">!</span><strong>Live API connected — run queueing is disabled.</strong> Start the server with --allow-runs to create live screening scenarios; static exports remain illustrative only.',
        note: 'Queue this scenario needs a server started with --allow-runs.',
        status: 'Live API is up, but run queueing is disabled without --allow-runs.'
      },
      readonly: {
        banner: '<span class="needs-run-mark">!</span><strong>Live API is read-only.</strong> Create and queue are disabled; the committed static views and OSeCAN exports remain available.',
        note: 'Queue this scenario is unavailable on a read-only server.',
        status: 'Read-only server: create and queue are disabled.'
      },
      degraded: {
        banner: '<span class="needs-run-mark">!</span><strong>Screening defaults unavailable.</strong> The canonical screening_v0 payload failed validation, so live creation is disabled rather than guessing defaults.',
        note: 'Queue this scenario is unavailable until screening defaults load.',
        status: 'Could not load screening_v0 defaults; create and queue are disabled.'
      },
      static: {
        banner: '<span class="needs-run-mark">!</span><strong>Static mode — no live solver.</strong> Static exports are illustrative inputs, not solved CLEWS results.',
        note: 'Live queueing is unavailable in static mode.',
        status: 'Static mode: create and queue are disabled.'
      }
    };
    var copy = osecanCopy[mode] || {
      banner: '<span class="needs-run-mark">!</span><strong>Checking for a live API.</strong> Static exports remain available while the health probe runs.',
      note: 'Live queueing is unavailable while the API is checked.',
      status: 'Checking for a live runner.'
    };
    if (osecanBanner) osecanBanner.innerHTML = copy.banner;
    if (osecanNote) osecanNote.textContent = copy.note;
    if (!state.live.activeRun && !state.live.createdScenario) {
      setFormStatus(copy.status, false);
    }
  }

  function setFormStatus(message, isError) {
    var status = $('run-form-status');
    if (!status) return;
    status.textContent = message;
    status.classList.toggle('is-error', Boolean(isError));
  }

  function setFormError(message) {
    var error = $('run-form-error');
    if (!error) return;
    if (!message) {
      error.hidden = true;
      error.textContent = '';
      return;
    }
    error.hidden = false;
    error.textContent = message;
  }

  function fieldNumber(id, label) {
    var raw = $(id).value.trim();
    var value = Number(raw);
    if (raw === '' || !Number.isFinite(value)) throw new Error(label + ' must be a finite number.');
    return value;
  }

  function slugify(label) {
    var base = String(label).toLowerCase().normalize('NFKD')
      .replace(/[\u0300-\u036f]/g, '')
      .replace(/[^a-z0-9]+/g, '-')
      .replace(/^-+|-+$/g, '')
      .slice(0, 38);
    if (!base) base = 'live-scenario';
    return base + '-' + Date.now().toString(36);
  }

  function readRunForm() {
    var d = state.live.defaults || FALLBACK_DEFAULTS;
    var label = $('run-label').value.trim();
    if (!label) throw new Error('Scenario label is required.');
    if (label.length > 200) throw new Error('Scenario label must be 200 characters or fewer.');
    var choice = $('run-harvest').value;
    var level = choice === 'custom' ? fieldNumber('run-harvest-custom', 'Custom harvest') : Number(d.harvest_levels_m3_per_year[choice]);
    if (!Number.isFinite(level) || level <= 0) throw new Error('Harvest must be a positive m³/year value.');
    if (level > MAX_NORMAL_HARVEST_M3) {
      throw new Error('Harvest above 150,000,000 m³/yr is not admissible under documented AAC/NFD; use the CLI --allow-infeasible diagnostic path for the historical 200 Mm³ case.');
    }
    var constraintSet = $('run-constraint-set').value;
    var selectedSet = constraintSetById(constraintSet);
    if (!selectedSet || selectedSet.available === false) {
      throw new Error('Constraint set ' + constraintSet + ' is unavailable; select screening_v0.');
    }
    var path = choice === 'custom' ? 'custom' : (d.harvest_path_by_level[choice] || 'custom');
    var recovery = fieldNumber('run-recovery', 'Recovery fraction');
    if (recovery <= 0 || recovery > 1) throw new Error('Recovery fraction must be greater than 0 and at most 1.');
    var carbon = fieldNumber('run-carbon', 'Carbon price 2026');
    if (carbon < 0) throw new Error('Carbon price must be non-negative.');
    var pwrbio = fieldNumber('run-pwrbio', 'PWRBIO cap');
    var windCap = fieldNumber('run-wind-cap', 'Wind cap');
    if (pwrbio < 0 || pwrbio > 1) throw new Error('PWRBIO cap must be between 0 and 1.');
    if (windCap < 0 || windCap > 1) throw new Error('Wind cap must be between 0 and 1.');
    var numbers = {
      nuclear: fieldNumber('run-nuclear', 'Nuclear cap'),
      windCost: fieldNumber('run-wind-cost', 'Wind cost'),
      t3: fieldNumber('run-t3', 'T3 cap'),
      t4: fieldNumber('run-t4', 'T4 cap')
    };
    Object.keys(numbers).forEach(function (key) {
      if (numbers[key] < 0) throw new Error('Caps and costs must be non-negative.');
    });
    return {
      label: label,
      harvestChoice: choice,
      level: level,
      path: path,
      constraintSet: constraintSet,
      recovery: recovery,
      cost: $('run-cost').value,
      carbon: carbon,
      hydro: $('run-hydro').value,
      pwrbio: pwrbio,
      nuclear: numbers.nuclear,
      windCost: numbers.windCost,
      windCap: windCap,
      t3: numbers.t3,
      t4: numbers.t4
    };
  }

  function buildScenarioPayload() {
    var form = readRunForm();
    var d = state.live.defaults || FALLBACK_DEFAULTS;
    var selectedSet = form.constraintSet || 'screening_v0';
    var provenance = (state.live.constraints && state.live.constraints.provenance) || {};
    var payload = {
      scenario_id: slugify(form.label),
      label: form.label,
      description: 'Created in the Forest Ledger Run panel with constraint set ' + selectedSet + '. ' +
        (selectedSet === 'policy_test_v1' ? 'Stage-1 draft policy test; not policy-grade.' : 'Live screening only; not policy grade.'),
      schema_version: 'clews.scenario.v1',
      harvest: {
        level_m3_per_year: form.level,
        path: form.path,
        recovery_fraction: form.recovery,
        cost_basis: form.cost,
        supply_curve: 'tiered'
      },
      energy: {
        carbon_price_schedule: [
          { year: 2021, price_usd_per_tco2e: Number(d.carbon_price_usd_per_tco2e_2021 == null ? 95 : d.carbon_price_usd_per_tco2e_2021) },
          { year: 2026, price_usd_per_tco2e: form.carbon }
        ],
        hydro_mode: form.hydro,
        pwr_bio_cap_fraction: form.pwrbio,
        nuclear_cap_gw: form.nuclear,
        wind_cost_usd_per_gj: form.windCost,
        wind_cap_fraction: form.windCap,
        t3_cap_pj: form.t3,
        t4_cap_pj: form.t4,
        generic_bio_cost_usd_per_gj: Number(d.generic_bio_cost_usd_per_gj == null ? 3 : d.generic_bio_cost_usd_per_gj)
      },
      constraints: { set_id: selectedSet },
      provenance: {
        base_data_commit: provenance.base_data_commit || 'session-live-ui',
        model_commit: provenance.model_commit || LIVE_MODEL_COMMIT,
        created_utc: new Date().toISOString()
      }
    };
    return { payload: payload, form: form };
  }

  async function createScenarioFromForm(autoQueue) {
    if (state.live.busy) return null;
    if (state.live.activeRun) {
      setFormError('Wait for the active run to finish before creating another scenario.');
      return null;
    }
    if (roleProfile().forestryLocked) {
      setFormError('This deployment role is read-only for forestry actions; creating a scenario is disabled.');
      return null;
    }
    var client = liveApi();
    if (!client) {
      setFormError('Live API client is unavailable.');
      return null;
    }
    if (state.live.mode !== 'live' && state.live.mode !== 'no-runs') {
      setFormError('Create is unavailable in ' + state.live.mode + ' mode.');
      return null;
    }
    var built;
    try {
      built = buildScenarioPayload();
      setFormError('');
    } catch (error) {
      setFormError(error.message);
      setFormStatus(error.message, true);
      return null;
    }
    state.live.busy = true;
    updateFormDisabled();
    setFormStatus('Creating scenario ' + built.payload.scenario_id + '…', false);
    var created = null;
    try {
      created = await client.createScenario(built.payload);
      state.live.createdScenario = created;
      state.live.lastForm = built.form;
      state.live.activeRun = null;
      $('run-meta-scenario').textContent = created.scenario_id;
      setRunState('created', 'created');
      setFormStatus('Created ' + created.scenario_id + '. Queue it to start the runner.', false);
      announce('Created live scenario ' + created.label + '.');
      renderRunMode();
    } catch (error) {
      setFormError(error.message);
      setFormStatus('Create failed: ' + error.message, true);
    } finally {
      state.live.busy = false;
      updateFormDisabled();
    }
    if (created && autoQueue) await queueCreatedScenario();
    return created;
  }

  async function queueCreatedScenario() {
    var client = liveApi();
    var created = state.live.createdScenario;
    if (roleProfile().forestryLocked) {
      setFormError('This deployment role is read-only for forestry actions; queueing is disabled.');
      return;
    }
    if (!client || !created || state.live.activeRun) return;
    if (state.live.mode !== 'live') {
      setFormError('Queue is disabled; the server was not started with --allow-runs.');
      return;
    }
    if (state.live.pollTimer) {
      window.clearInterval(state.live.pollTimer);
      state.live.pollTimer = null;
    }
    state.live.pollFailures = 0;
    state.live.finalizingRunId = null;
    if (state.live.eventSource) {
      state.live.eventSource.close();
      state.live.eventSource = null;
    }
    state.live.busy = true;
    updateFormDisabled();
    setFormStatus('Queueing ' + created.scenario_id + '…', false);
    try {
      var run = await client.queueRun(created.scenario_id);
      state.live.activeRun = run;
      state.live.currentJob = run;
      state.live.activeForm = state.live.lastForm;
      state.live.runStartedAt = Date.now();
      state.live.logLines = [];
      state.live.logCount = 0;
      renderRunLog();
      $('run-policy-flag').hidden = false;
      $('run-output-summary').hidden = true;
      $('run-output-summary').innerHTML = '';
      $('run-meta-scenario').textContent = created.scenario_id;
      $('run-meta-run').textContent = run.run_id;
      setRunState(run.status || 'queued', run.status || 'queued');
      upsertRunJob(run);
      renderRunHistory();
      startElapsed();
      setFormStatus('Queued ' + run.run_id + '; connecting to the event stream…', false);
      announce('Queued live run ' + run.run_id + '.');
      subscribeToRun(run.run_id);
    } catch (error) {
      setFormError(error.message);
      setFormStatus('Queue failed: ' + error.message, true);
    } finally {
      state.live.busy = false;
      updateFormDisabled();
    }
  }

  function startElapsed() {
    stopElapsed();
    updateElapsed();
    state.live.elapsedTimer = window.setInterval(updateElapsed, 1000);
  }

  function stopElapsed() {
    if (state.live.elapsedTimer) {
      window.clearInterval(state.live.elapsedTimer);
      state.live.elapsedTimer = null;
    }
    updateElapsed();
  }

  function updateElapsed() {
    var out = $('run-meta-elapsed');
    if (!out) return;
    if (!state.live.runStartedAt) {
      out.textContent = '—';
      return;
    }
    var seconds = Math.max(0, Math.round((Date.now() - state.live.runStartedAt) / 1000));
    if (seconds < 60) out.textContent = seconds + ' s';
    else out.textContent = Math.floor(seconds / 60) + 'm ' + (seconds % 60) + 's';
  }

  function parseRunTime(value) {
    var ms = Date.parse(value || '');
    return Number.isFinite(ms) ? ms : 0;
  }

  function runLabel(job) {
    if (job && job.scenario && job.scenario.label) return job.scenario.label;
    return (job && job.scenario_id) || 'unknown scenario';
  }

  function runFormFromJob(job) {
    var sc = job && job.scenario;
    if (!sc || !sc.label) return null;
    var level = Number(sc.harvest_level_m3_per_year);
    var choice = sc.harvest_path === 'custom' ? 'custom' : String(Math.round(level / 1e6));
    return {
      label: sc.label,
      harvestChoice: choice,
      level: Number.isFinite(level) ? level : null,
      path: sc.harvest_path,
      recovery: sc.recovery_fraction,
      carbon: sc.carbon_price_usd_per_tco2e_2026,
      hydro: sc.hydro_mode,
      pwrbio: sc.pwr_bio_cap_fraction,
      nuclear: sc.nuclear_cap_gw,
      windCost: sc.wind_cost_usd_per_gj,
      windCap: sc.wind_cap_fraction,
      t3: sc.t3_cap_pj,
      t4: sc.t4_cap_pj
    };
  }

  function runElapsedText(job) {
    var start = parseRunTime(job && (job.started_utc || job.created_utc));
    if (!start) return '—';
    var end = parseRunTime(job && job.finished_utc) || Date.now();
    var seconds = Math.max(0, Math.round((end - start) / 1000));
    if (seconds < 60) return seconds + ' s';
    return Math.floor(seconds / 60) + 'm ' + (seconds % 60) + 's';
  }

  function upsertRunJob(job) {
    if (!job || !job.run_id) return;
    state.live.runHistory = state.live.runHistory.filter(function (item) {
      return item.run_id !== job.run_id;
    });
    state.live.runHistory.unshift(job);
    if (state.live.runHistory.length > 80) state.live.runHistory.length = 80;
  }

  function renderRunHistory() {
    var list = $('run-history-list');
    var count = $('run-history-count');
    if (!list) return;
    var jobs = state.live.runHistory || [];
    if (count) count.textContent = jobs.length + ' run' + (jobs.length === 1 ? '' : 's');
    if (!jobs.length) {
      list.innerHTML = '<p class="run-history-empty">No live runs loaded yet.</p>';
      return;
    }
    var canMutate = state.live.mode === 'live';
    list.innerHTML = jobs.map(function (job) {
      var status = job.status || 'unknown';
      var active = status === 'queued' || status === 'running';
      var actions = '';
      if (active && canMutate) {
        actions += '<button class="button button--quiet run-row-action" type="button" data-run-action="cancel" data-run-id="' + esc(job.run_id) + '">Cancel</button>';
      } else if (canMutate && isTerminalStatus(status)) {
        actions += '<button class="button button--quiet run-row-action" type="button" data-run-action="retry" data-run-id="' + esc(job.run_id) + '">Retry</button>';
      }
      if (status === 'completed' && job.output_available) {
        actions += '<button class="button button--quiet run-row-action" type="button" data-run-action="open" data-run-id="' + esc(job.run_id) + '">Open result</button>';
      }
      return '<div class="run-history-row is-' + esc(status) + '">' +
        '<div class="run-history-main"><strong>' + esc(runLabel(job)) + '</strong>' +
          '<span class="mono">' + esc(job.run_id) + '</span></div>' +
        '<div class="run-history-meta"><span class="run-history-status">' + esc(status) + '</span>' +
          '<span class="mono">' + esc(runElapsedText(job)) + '</span></div>' +
        '<div class="run-history-actions">' + actions + '</div></div>';
    }).join('');
  }

  function updateRunStatusNote(status) {
    var note = $('run-status-note');
    if (!note) return;
    var copy = {
      queued: 'Queued — waiting for a runner slot. Elapsed time includes queue wait; no progress percentage is estimated.',
      running: 'Running — status comes from SSE, with polling fallback. Duration is unbounded; elapsed time is exact.',
      completed: 'Completed — normalized output fetched and added to the session rail once.',
      cancelled: 'Cancelled — the runner was stopped and no result was added.',
      failed: 'Failed — no result was added. Retry the immutable snapshot from the history below.',
      interrupted: 'Interrupted — the server or worker stopped before completion. Retry the immutable snapshot.',
      not_implemented: 'Not implemented — this runner cannot produce a result yet.'
    };
    note.textContent = copy[status] || 'No progress estimate is shown; elapsed time is the only clock.';
  }

  function setRunState(status, label) {
    var text = $('run-state');
    var badge = $('run-state-badge');
    if (text) text.textContent = label || status || 'idle';
    if (!badge) return;
    badge.textContent = status || 'idle';
    badge.classList.remove('is-running', 'is-completed', 'is-failed', 'is-cancelled');
    if (status === 'queued' || status === 'running') badge.classList.add('is-running');
    if (status === 'completed') badge.classList.add('is-completed');
    if (status === 'cancelled') badge.classList.add('is-cancelled');
    if (status === 'failed' || status === 'interrupted' || status === 'not_implemented') badge.classList.add('is-failed');
    updateRunStatusNote(status);
  }

  function attachActiveRun(job, options) {
    var opts = options || {};
    if (!job || !job.run_id) return;
    clearPollTimer();
    if (state.live.logRenderTimer) {
      window.clearTimeout(state.live.logRenderTimer);
      state.live.logRenderTimer = null;
    }
    state.live.activeRun = job;
    state.live.currentJob = job;
    state.live.finalizingRunId = null;
    state.live.runStartedAt = parseRunTime(job.started_utc || job.created_utc) || Date.now();
    state.live.logLines = [];
    state.live.logCount = 0;
    if (!opts.keepOutput) {
      renderRunOutputIdle();
      $('run-policy-flag').hidden = false;
    }
    if ($('run-meta-scenario')) $('run-meta-scenario').textContent = job.scenario_id || '—';
    if ($('run-meta-run')) $('run-meta-run').textContent = job.run_id;
    setRunState(job.status || 'queued', job.status || 'queued');
    upsertRunJob(job);
    renderRunHistory();
    startElapsed();
    renderRunLog();
    updateFormDisabled();
    subscribeToRun(job.run_id);
  }

  async function hydrateRuns() {
    var client = liveApi();
    if (!client) return;
    var payload = await client.listRuns();
    var jobs = Array.isArray(payload.runs) ? payload.runs.slice(0, 80) : [];
    state.live.runHistory = jobs;
    renderRunHistory();

    var completed = jobs.filter(function (job) {
      return job.status === 'completed' && job.output_available;
    }).slice().reverse();
    var fetched = {};
    for (var i = 0; i < completed.length; i += 1) {
      var job = completed[i];
      try {
        var output = await client.getRunOutput(job.run_id);
        fetched[job.run_id] = output;
        addSessionRun(job, output, runFormFromJob(job));
      } catch (error) {
        /* A completed run without readable output stays in history with Retry. */
      }
    }

    if (state.live.activeRun) return;
    var active = jobs.filter(function (item) {
      return item.status === 'queued' || item.status === 'running';
    })[0];
    if (active) {
      attachActiveRun(active, { keepOutput: true });
      setFormStatus('Reattached to ' + active.status + ' run ' + active.run_id + '.', false);
      announce('Reattached to live run ' + active.run_id + '.');
      return;
    }
    var latest = jobs[0];
    if (!latest) return;
    state.live.currentJob = latest;
    $('run-meta-scenario').textContent = latest.scenario_id || '—';
    $('run-meta-run').textContent = latest.run_id;
    $('run-meta-elapsed').textContent = runElapsedText(latest);
    setRunState(latest.status, latest.status);
    if (latest.status === 'completed' && fetched[latest.run_id]) {
      renderRunOutput(latest, fetched[latest.run_id]);
    } else if (isTerminalStatus(latest.status)) {
      renderRunOutputError(latest, latest.message || ('Run ended with status ' + latest.status + '.'));
    }
    updateFormDisabled();
  }

  async function refreshRunHistory() {
    var client = liveApi();
    if (!client) return;
    try {
      var payload = await client.listRuns();
      if (payload && Array.isArray(payload.runs)) {
        state.live.runHistory = payload.runs.slice(0, 80);
        renderRunHistory();
      }
    } catch (error) {
      /* History is advisory; SSE/polling remains authoritative for the active run. */
    }
  }

  async function cancelRunById(runId) {
    var client = liveApi();
    if (!client || !runId || state.live.cancelBusy) return;
    state.live.cancelBusy = true;
    updateFormDisabled();
    setFormStatus('Cancelling ' + runId + '…', false);
    try {
      var job = await client.cancelRun(runId);
      upsertRunJob(job);
      if (activeRunMatches(runId)) {
        if (state.live.eventSource) {
          state.live.eventSource.close();
          state.live.eventSource = null;
        }
        clearPollTimer();
        stopElapsed();
        state.live.currentJob = job;
        setRunState(job.status, job.status);
        $('run-meta-elapsed').textContent = runElapsedText(job);
        renderRunOutputError(job, 'Run cancelled by user. The process group was stopped and no result was added.');
        state.live.activeRun = null;
        state.live.finalizingRunId = null;
      }
      renderRunHistory();
      updateFormDisabled();
      setFormStatus(job.status === 'cancelled' ? 'Cancelled ' + runId + '. No result was added.' : 'Run is already ' + job.status + '.', false);
      announce('Live run ' + runId + ' ' + job.status + '.');
      refreshRunHistory();
    } catch (error) {
      setFormError('Cancel failed: ' + error.message);
      setFormStatus('Cancel failed: ' + error.message, true);
      refreshRunHistory();
    } finally {
      state.live.cancelBusy = false;
      updateFormDisabled();
    }
  }

  async function retryRunById(runId) {
    var client = liveApi();
    if (!client || !runId || state.live.retryBusy) return;
    if (state.live.activeRun) {
      setFormError('Wait for the active run to finish or cancel it before retrying.');
      return;
    }
    state.live.retryBusy = true;
    setFormError('');
    setFormStatus('Retrying ' + runId + ' from its immutable scenario snapshot…', false);
    try {
      var job = await client.retryRun(runId);
      state.live.activeForm = runFormFromJob(job) || state.live.lastForm;
      attachActiveRun(job);
      setFormStatus('Retry queued as ' + job.run_id + '; connecting to the event stream…', false);
      announce('Retry queued for ' + runLabel(job) + '.');
    } catch (error) {
      setFormError('Retry failed: ' + error.message);
      setFormStatus('Retry failed: ' + error.message, true);
      refreshRunHistory();
    } finally {
      state.live.retryBusy = false;
      updateFormDisabled();
    }
  }

  function formatLogTime(ts) {
    var date = ts ? new Date(ts) : new Date();
    if (Number.isNaN(date.getTime())) return '--:--:--';
    return date.toTimeString().slice(0, 8);
  }

  function appendRunLog(level, event, message, ts) {
    state.live.logLines.push({
      level: level || 'info',
      event: event || 'log',
      message: message || '',
      ts: ts || new Date().toISOString()
    });
    if (state.live.logLines.length > 250) state.live.logLines.shift();
    state.live.logCount += 1;
    if (!state.live.logRenderTimer) {
      state.live.logRenderTimer = window.setTimeout(function () {
        state.live.logRenderTimer = null;
        renderRunLog();
      }, 180);
    }
  }

  function renderRunLog() {
    var log = $('run-log');
    if (!log) return;
    if (!state.live.logLines.length) {
      log.textContent = state.live.activeRun ? 'Waiting for runner events…' : 'No live run yet.';
      $('run-log-count').textContent = '0 events';
      return;
    }
    log.innerHTML = state.live.logLines.map(function (line) {
      var cls = line.level === 'error' ? 'log-error' : (line.level === 'warning' ? 'log-warning' : (line.event === 'completed' ? 'log-completed' : ''));
      return '<span class="' + cls + '">' + esc(formatLogTime(line.ts)) + ' · ' + esc(line.event) + ' · ' + esc(line.message) + '</span>';
    }).join('\n');
    log.scrollTop = log.scrollHeight;
    $('run-log-count').textContent = state.live.logCount + ' event' + (state.live.logCount === 1 ? '' : 's');
  }

  function isTerminalStatus(status) {
    return ['completed', 'failed', 'interrupted', 'not_implemented', 'cancelled'].indexOf(status) !== -1;
  }

  function activeRunMatches(runId) {
    return Boolean(state.live.activeRun && state.live.activeRun.run_id === runId);
  }

  function clearPollTimer() {
    if (!state.live.pollTimer) return;
    window.clearInterval(state.live.pollTimer);
    state.live.pollTimer = null;
  }

  function subscribeToRun(runId) {
    var client = liveApi();
    if (!client) return;
    if (state.live.eventSource) state.live.eventSource.close();
    state.live.eventSource = client.subscribe(runId, {
      onEvent: function (type, event) {
        if (!activeRunMatches(runId)) return;
        appendRunLog(event.level, event.event, event.message, event.ts);
        if (event.event === 'started') {
          if (state.live.activeRun) {
            state.live.activeRun.status = 'running';
            state.live.activeRun.started_utc = state.live.activeRun.started_utc || event.ts;
            upsertRunJob(state.live.activeRun);
            renderRunHistory();
          }
          setRunState('running', 'running');
          setFormStatus('Runner started. Streaming logs…', false);
          updateFormDisabled();
        }
        if (isTerminalStatus(event.event)) {
          if (state.live.eventSource) {
            state.live.eventSource.close();
            state.live.eventSource = null;
          }
          stopElapsed();
          finalizeRun(runId);
        }
      },
      onOpen: function () {
        if (!activeRunMatches(runId)) return;
        // A reconnect can race with polling; let the stream own status again.
        clearPollTimer();
        state.live.pollFailures = 0;
      },
      onError: function () {
        if (!activeRunMatches(runId)) return;
        setFormStatus('Event stream disconnected; polling run status…', true);
        startPolling(runId);
      }
    });
  }

  function startPolling(runId) {
    if (!activeRunMatches(runId)) return;
    if (state.live.pollTimer) return;
    state.live.pollFailures = 0;
    var current = state.live.activeRun;
    setRunState((current && current.status) || 'running', (current && current.status) || 'running');
    state.live.pollTimer = window.setInterval(async function () {
      if (!activeRunMatches(runId)) {
        clearPollTimer();
        return;
      }
      try {
        var job = await liveApi().getRun(runId);
        if (!activeRunMatches(runId)) {
          clearPollTimer();
          return;
        }
        if (state.live.activeRun && job.status !== state.live.activeRun.status && !isTerminalStatus(job.status)) {
          state.live.activeRun.status = job.status;
          state.live.currentJob = job;
          upsertRunJob(job);
          renderRunHistory();
          setRunState(job.status, job.status);
        }
        if (isTerminalStatus(job.status)) {
          clearPollTimer();
          stopElapsed();
          finalizeRun(runId);
        }
      } catch (error) {
        state.live.pollFailures += 1;
        if (state.live.pollFailures < 20) return;
        clearPollTimer();
        if (state.live.eventSource) {
          state.live.eventSource.close();
          state.live.eventSource = null;
        }
        stopElapsed();
        setFormError('Run status polling failed: ' + error.message);
        setFormStatus('Run status polling stopped after repeated failures. Refresh the run list to reconnect.', true);
        renderRunOutputError({ status: 'unavailable', run_id: runId }, 'Run status polling failed after repeated attempts: ' + error.message);
        state.live.activeRun = null;
        state.live.currentJob = null;
        state.live.finalizingRunId = null;
        updateFormDisabled();
      }
    }, 1200);
  }

  async function terminalJob(runId) {
    var job = null;
    for (var attempt = 0; attempt < 30; attempt += 1) {
      job = await liveApi().getRun(runId);
      if (isTerminalStatus(job.status)) return job;
      await new Promise(function (resolve) { window.setTimeout(resolve, 100); });
    }
    return job;
  }

  async function finalizeRun(runId) {
    var client = liveApi();
    if (!client) return;
    if (!activeRunMatches(runId)) return;
    if (state.live.finalizingRunId === runId) return;
    state.live.finalizingRunId = runId;
    clearPollTimer();
    if (state.live.eventSource) {
      state.live.eventSource.close();
      state.live.eventSource = null;
    }
    var job;
    try {
      job = await terminalJob(runId);
    } catch (error) {
      if (!activeRunMatches(runId)) return;
      stopElapsed();
      setFormError('Could not read final run status: ' + error.message);
      setFormStatus('Could not read final run status: ' + error.message, true);
      renderRunOutputError({ status: 'unknown', run_id: runId }, 'Could not read final run status: ' + error.message);
      state.live.activeRun = null;
      state.live.currentJob = null;
      state.live.finalizingRunId = null;
      updateFormDisabled();
      return;
    }
    if (!activeRunMatches(runId)) return;
    if (!job || !isTerminalStatus(job.status)) {
      state.live.finalizingRunId = null;
      setFormStatus('Final status is not available yet; resuming status polling…', true);
      startPolling(runId);
      return;
    }
    state.live.currentJob = job;
    setRunState(job.status, job.status);
    $('run-meta-run').textContent = job.run_id;
    if (job.status === 'completed') {
      setFormStatus('Run completed. Fetching normalized dispatch…', false);
      try {
        var output = await client.getRunOutput(runId);
        if (!activeRunMatches(runId)) return;
        addSessionRun(job, output);
        renderRunOutput(job, output);
        setFormStatus('Completed ' + job.run_id + '. Added to the session rail and comparison only (not Pareto eligible).', false);
        announce('Live run ' + job.run_id + ' completed. Screening-only result added to the session rail.');
      } catch (error) {
        if (!activeRunMatches(runId)) return;
        renderRunOutputError(job, 'Run completed but normalized output is unavailable: ' + error.message);
        setFormStatus('Completed, but output unavailable: ' + error.message, true);
      }
    } else if (job.status === 'cancelled') {
      renderRunOutputError(job, job.message || 'Run cancelled by user.');
      setFormStatus('Cancelled ' + job.run_id + '. No result was added.', false);
      announce('Live run ' + job.run_id + ' cancelled.');
    } else {
      renderRunOutputError(job, job.message || ('Run ended with status ' + job.status + '.'));
      setFormStatus('Run ' + job.status + ': ' + (job.message || 'no message'), true);
      announce('Live run ' + job.run_id + ' ' + job.status + '. No result was added.');
    }
    upsertRunJob(job);
    renderRunHistory();
    refreshRunHistory();
    if (activeRunMatches(runId)) {
      state.live.activeRun = null;
      state.live.finalizingRunId = null;
      updateFormDisabled();
    }
  }

  function validateLiveOutput(output) {
    requireTrue(output && typeof output === 'object', 'live output is not an object');
    var n = output.row_count;
    requireTrue(Number.isInteger(n) && n > 0, 'live output row_count is invalid');
    ['technology', 'category', 'zone', 'year', 'value_pj'].forEach(function (key) {
      requireTrue(Array.isArray(output[key]) && output[key].length === n, 'live output column ' + key + ' has wrong length');
    });
    requireTrue(output.units_by_category && typeof output.units_by_category === 'object', 'live output units are missing');
    for (var i = 0; i < n; i += 1) {
      requireTrue(Number.isFinite(Number(output.value_pj[i])), 'live output contains a non-finite value');
      requireTrue(typeof output.units_by_category[output.category[i]] === 'string', 'live output is missing a category unit');
    }
    return output;
  }

  function addSessionRun(job, output, formOverride) {
    var checked = validateLiveOutput(output);
    var form = formOverride || state.live.activeForm || state.live.lastForm || {};
    var summary = output.summary || {};
    var metrics = output.metrics || {};
    var railId = 'live:' + job.run_id;
    var label = summary.scenario_label || form.label || output.scenario_id || job.scenario_id;
    var setSummary = summary.constraints || {};
    var feasibilityStatus = summary.feasibility_status || (Number(form.level) > MAX_NORMAL_HARVEST_M3 ? 'fail' : (Number(form.level) > 118977339 ? 'conditional' : 'pass'));
    var feasibilityNotes = summary.feasibility_notes || [(setSummary.set_id === 'policy_test_v1' ? 'Policy-test draft; not policy-grade. ' : '') + 'Harvest feasibility is screened at the runner boundary.'];
    var zeroTiers = [];
    if (Number(form.t3) === 0) zeroTiers.push('T3');
    if (Number(form.t4) === 0) zeroTiers.push('T4');
    var scenario = {
      scenario_id: railId,
      contract_scenario_id: output.scenario_id || job.scenario_id,
      liveRun: true,
      runId: job.run_id,
      family: SESSION_FAMILY,
      family_label: 'Session live runs',
      label: label,
      description: 'Live session run. Constraint set ' + (setSummary.set_id || form.constraintSet || 'screening_v0') +
        (setSummary.set_id === 'policy_test_v1' ? ' (draft, policy_grade=false)' : ' (screening_only)') +
        '; harvest feasibility=' + feasibilityStatus + '.',
      feasibility_status: feasibilityStatus,
      feasibility_notes: feasibilityNotes,
      pareto_eligible: false,
      harvest_exogenous: true,
      constraint_set_id: setSummary.set_id || form.constraintSet || 'screening_v0',
      source_run: job.run_id,
      sources: [output.source || ('run ' + job.run_id + '/output/dispatch_by_zone.csv')],
      dimensions: {
        harvest: { level: form.harvestChoice === 'custom' ? 'custom' : form.harvestChoice + 'm', m3_per_year: form.level, basis: form.path },
        carbon_price_usd_per_t: form.carbon,
        bio_cost_usd_per_gj: (state.live.defaults || {}).generic_bio_cost_usd_per_gj,
        recovery_fraction: form.recovery,
        supply_curve: 'tiered',
        hydro_mode: form.hydro,
        pwrbio_cap: { fraction: form.pwrbio },
        nuclear_cap_gw: form.nuclear,
        wind: { cap: fmtPct(form.windCap, 0), integration_limit: null, cost_usd_per_gj: form.windCost },
        hydrated: Boolean(formOverride),
        zero_tiers: zeroTiers
      },
      metrics: {
        objective: finiteOrNull(metrics.objective),
        emissions_total: finiteOrNull(metrics.emissions_total),
        emissions_2050: finiteOrNull(metrics.emissions_2050),
        national_bcw_2050: finiteOrNull(metrics.national_bcw_2050),
        pwrbcw_2050: finiteOrNull(metrics.pwrbcw_2050),
        pwrbio_2050: finiteOrNull(metrics.pwrbio_2050),
        bio_share_2050: finiteOrNull(metrics.bio_share_2050),
        bio_share_basis: metrics.bio_share_basis || 'derived_from_dispatch_2050',
        solver_status: metrics.solver_status || summary.solver_status || 'completed'
      },
      flags: {
        solver: metrics.solver_status || summary.solver_status || 'completed',
        publishable: false,
        superseded_for_emissions: false,
        diagnostic: false,
        post_fix_emissions: false,
        screening_only: (setSummary.set_id || form.constraintSet) !== 'policy_test_v1',
        policy_grade: false,
        harvest_exogenous: true,
        feasibility_status: feasibilityStatus,
        pareto_eligible: false,
        live: true
      }
    };
    state.outputs.set(railId, checked);
    state.core.scenarioById.set(railId, scenario);
    state.live.sessionRuns = state.live.sessionRuns.filter(function (item) { return item.runId !== job.run_id; });
    state.live.sessionRuns.unshift(scenario);
    updateHeaderCounts();
    renderHeader(state.core);
    renderScenarioList();
    if (state.tab === 'tradeoff') renderTradeoff();
    if (state.tab === 'explore') renderExplore();
    if (state.selectedId === railId) renderOverview();
  }

  function renderRunOutput(job, output) {
    var container = $('run-output-summary');
    if (!container) return;
    var metrics = output.metrics || {};
    var summary = output.summary || {};
    var setSummary = summary.constraints || {};
    var isPolicy = setSummary.set_id === 'policy_test_v1';
    var railId = 'live:' + job.run_id;
    container.hidden = false;
    container.innerHTML = '<div class="run-output-card">' +
      '<div class="run-output-head"><h3>Completed · ' + esc(isPolicy ? 'policy draft output' : 'screening-only output') + '</h3><span class="mono">' + esc(output.source || '') + '</span></div>' +
      '<p class="run-output-message">' + esc((output.summary && output.summary.message) || 'Run completed.') + '</p>' +
      '<div class="result-grid">' +
        '<div class="result"><span>Objective</span><strong>' + fmt(metrics.objective, 2) + '</strong><small>M$</small></div>' +
        '<div class="result"><span>Cumulative emissions</span><strong>' + fmt(metrics.emissions_total, 3) + '</strong><small>Mt CO₂</small></div>' +
        '<div class="result"><span>National BCW 2050</span><strong>' + fmt(metrics.national_bcw_2050, 2) + '</strong><small>PJ fuel</small></div>' +
        '<div class="result"><span>PWRBCW 2050</span><strong>' + fmt(metrics.pwrbcw_2050, 2) + '</strong><small>PJ electricity</small></div>' +
      '</div>' +
      '<div class="run-output-flag"><strong>' + esc(isPolicy ? 'policy_test_v1 · draft · policy_grade=false' : 'screening_only · policy_grade=false') +
      '</strong><br>Added to the session rail and comparison only. This is not a publishable or policy-grade C2070 result and is not Pareto eligible.</div>' +
      '<div class="run-output-actions">' +
        '<button class="button" id="run-open-dispatch" type="button">Open dispatch</button>' +
        '<button class="button button--quiet" id="run-open-overview" type="button">Open overview</button>' +
      '</div>' +
    '</div>';
    $('run-open-dispatch').addEventListener('click', function () {
      selectScenario(railId);
      activateTab('dispatch');
    });
    $('run-open-overview').addEventListener('click', function () {
      selectScenario(railId);
      activateTab('overview');
    });
  }

  function renderRunOutputError(job, message) {
    var container = $('run-output-summary');
    if (!container) return;
    var canRetry = job && job.run_id && isTerminalStatus(job.status);
    container.hidden = false;
    container.innerHTML = '<div class="run-output-card ' + (job.status === 'cancelled' ? 'is-cancelled' : 'is-failed') + '">' +
      '<div class="run-output-head"><h3>No result — ' + esc(job.status) + '</h3><span class="mono">' + esc(job.run_id) + '</span></div>' +
      '<p class="run-output-message">' + esc(message || 'The run did not complete.') + '</p>' +
      '<div class="run-output-flag"><strong>No fake results.</strong><br>Nothing was added to the scenario rail, trade-off, or dispatch.' +
        (job.status === 'cancelled' ? ' The process group was stopped; retry the immutable snapshot to run it again.' : ' Inspect the event log and runner summary for diagnosis.') + '</div>' +
      (canRetry ? '<div class="run-output-actions"><button class="button button--quiet" id="run-retry-failed" type="button">Retry this run</button></div>' : '') +
    '</div>';
    var retry = $('run-retry-failed');
    if (retry) {
      retry.addEventListener('click', function () { retryRunById(job.run_id); });
    }
  }

  function renderRunOutputIdle() {
    var container = $('run-output-summary');
    if (!container) return;
    container.hidden = true;
    container.innerHTML = '';
  }

  async function queueOsecanScenario() {
    if (roleProfile().energyReadOnly) {
      setFormStatus('The OSeCAN/energy linkage is read-only for this role; queueing is disabled.', true);
      return;
    }
    if (state.live.mode !== 'live' || state.live.activeRun) return;
    var model = state.osecan.lastModel || (state.core ? computeOsecan() : null);
    if (!model) return;
    // Start from the canonical Run-tab defaults, then apply OSeCAN levers, so
    // stale form edits cannot leak into the queued scenario.
    applyRunDefaults(state.live.defaults || FALLBACK_DEFAULTS);
    var level = Number(model.harvest);
    var select = $('run-harvest');
    if (['100', '119', '150', '200'].indexOf(String(level)) !== -1) {
      select.value = String(level);
    } else {
      select.value = 'custom';
      $('run-harvest-custom').value = String(Math.round(level * 1e6));
    }
    $('run-recovery').value = String(model.recovery);
    $('run-cost').value = 'adopted_rest_of_canada_curve';
    $('run-label').value = 'OSeCAN ' + level + ' Mm³ · recovery ' + fmt(model.recovery, 2) + ' · live screening';
    syncHarvestCustom();
    renderRunOutputIdle();
    activateTab('run');
    await createScenarioFromForm(true);
  }

  function roleProfile() {
    var health = state.live.health;
    var mode = state.live.mode;
    if (!health || mode === 'static') {
      return {
        id: null,
        label: mode === 'static' ? 'static · no role' : 'checking…',
        staticMode: true,
        known: true,
        forestryLocked: false,
        energyReadOnly: false,
        canRun: false
      };
    }
    var role = String(health.role || '').toLowerCase();
    var known = Object.prototype.hasOwnProperty.call(ROLE_LABELS, role);
    var locked = !known || health.read_only === true || role === 'public' || role === 'energy_modeller';
    var energyReadOnly = locked || role !== 'analyst';
    return {
      id: role || null,
      label: known ? ROLE_LABELS[role] : 'unrecognised role · locked',
      staticMode: false,
      known: known,
      forestryLocked: locked,
      energyReadOnly: energyReadOnly,
      canRun: Boolean(health.allow_runs) && !locked
    };
  }

  function updateRoleUI() {
    var profile = roleProfile();
    var badge = $('role-badge');
    var badgeText = $('role-badge-text');
    var notice = $('role-notice');
    if (badge && badgeText) {
      badge.hidden = false;
      badge.classList.remove('is-checking', 'is-public', 'is-analyst', 'is-model-builder', 'is-energy');
      var badgeClass = profile.staticMode ? 'is-analyst' : (profile.id === 'model_builder' ? 'is-model-builder' : (profile.id === 'analyst' ? 'is-analyst' : (profile.id === 'energy_modeller' ? 'is-energy' : 'is-public')));
      badge.classList.add(badgeClass);
      badgeText.textContent = 'Role · ' + profile.label;
      badge.title = profile.staticMode
        ? 'No live API role. Static mode behavior is unchanged.'
        : 'Deployment role from /api/health. Roles select UI/action envelopes; they do not authenticate users.';
    }
    if (notice) {
      var message = '';
      if (!profile.staticMode) {
        if (!profile.known) {
          message = 'Unrecognised deployment role. The UI fails closed: run creation, queueing, and edits are disabled.';
        } else if (profile.id === 'public') {
          message = 'Read-only role: public. Run creation, queueing, and forestry edits are disabled. Zone, dispatch, map, and OSeCAN export surfaces remain available.';
        } else if (profile.id === 'energy_modeller') {
          message = 'Read-only role: energy modeller. Forestry edits, run creation, and queueing are disabled; the OSeCAN/energy linkage is inspection-only.';
        } else if (profile.id === 'model_builder') {
          message = 'Model builder: forestry scenario actions are enabled. The OSeCAN/energy linkage remains read-only; model rebuilds and publication stay host-operator work.';
        } else if (profile.id === 'analyst' && state.live.health.read_only) {
          message = 'Analyst role on a read-only server. Run creation, queueing, and edits are disabled.';
        }
      }
      notice.hidden = !message;
      notice.textContent = message;
      notice.classList.toggle('is-warning', Boolean(message));
    }
    document.body.setAttribute('data-role', profile.staticMode ? 'static' : (profile.id || 'unknown'));
    var runTab = $('tab-run');
    if (runTab) {
      runTab.classList.toggle('is-role-locked', profile.forestryLocked);
      runTab.setAttribute('data-role-locked', profile.forestryLocked ? 'true' : 'false');
      runTab.title = profile.forestryLocked ? 'Read-only role: run controls are disabled' : '';
    }
    qsa('#osecan-harvest, #osecan-recovery, #osecan-cost').forEach(function (control) {
      control.disabled = profile.energyReadOnly && !profile.staticMode;
    });
    var osecanQueue = $('osecan-queue');
    if (osecanQueue) {
      osecanQueue.disabled = profile.staticMode
        ? state.live.mode !== 'live'
        : (profile.energyReadOnly || !profile.canRun || state.live.busy || Boolean(state.live.activeRun));
      osecanQueue.title = profile.energyReadOnly && !profile.staticMode
        ? 'Energy linkage is read-only for this role.'
        : (profile.canRun ? '' : 'Run queueing is not available for this role or server mode.');
    }
    updateFormDisabled();
  }

  async function initLiveMode() {
    var client = liveApi();
    if (!client) {
      state.live.mode = 'static';
      applyRunDefaults(FALLBACK_DEFAULTS);
      updateRoleUI();
      renderRunMode();
      return;
    }
    var probe = await client.probe();
    if (!probe.available) {
      state.live.mode = 'static';
      state.live.health = null;
      applyRunDefaults(FALLBACK_DEFAULTS);
      updateRoleUI();
      renderRunMode();
      return;
    }
    state.live.health = probe.health;
    try {
      var constraints = await client.getConstraints();
      var defaultId = constraints.default_set_id || (constraints.sets[0] && constraints.sets[0].set_id);
      var set = (constraints.sets || []).filter(function (item) { return item.set_id === defaultId; })[0] || constraints.sets[0];
      state.live.constraints = constraints;
      state.live.defaults = (set && set.defaults) || FALLBACK_DEFAULTS;
      state.live.mode = probe.health.read_only ? 'readonly' : (probe.health.allow_runs ? 'live' : 'no-runs');
      applyRunDefaults(state.live.defaults);
    } catch (error) {
      state.live.mode = 'degraded';
      state.live.defaults = FALLBACK_DEFAULTS;
      applyRunDefaults(FALLBACK_DEFAULTS);
    }
    updateRoleUI();
    renderRunMode();
    try {
      await hydrateRuns();
    } catch (error) {
      setFormStatus('Live API ready; run history could not be hydrated: ' + error.message, true);
    }
  }

  function invalidateCreatedScenario() {
    if (!state.live.createdScenario) return;
    state.live.createdScenario = null;
    state.live.lastForm = null;
    setFormStatus('Run form changed; create the scenario again before queueing.', false);
    updateFormDisabled();
  }

  function bindRunControls() {
    var form = $('run-form');
    if (!form) return;
    form.addEventListener('submit', function (event) {
      event.preventDefault();
      createScenarioFromForm(false);
    });
    qsa('#run-form input, #run-form select').forEach(function (input) {
      input.addEventListener('change', invalidateCreatedScenario);
    });
    $('run-harvest').addEventListener('change', syncHarvestCustom);
    var constraintSelect = $('run-constraint-set');
    if (constraintSelect) {
      constraintSelect.addEventListener('change', function () {
        renderConstraintBadge();
        invalidateCreatedScenario();
      });
    }
    $('run-queue').addEventListener('click', queueCreatedScenario);
    var cancel = $('run-cancel');
    if (cancel) {
      cancel.addEventListener('click', function () {
        if (state.live.activeRun) cancelRunById(state.live.activeRun.run_id);
      });
    }
    var history = $('run-history-list');
    if (history) {
      history.addEventListener('click', function (event) {
        var button = event.target.closest('[data-run-action]');
        if (!button) return;
        var action = button.getAttribute('data-run-action');
        var runId = button.getAttribute('data-run-id');
        if (action === 'cancel') cancelRunById(runId);
        if (action === 'retry') retryRunById(runId);
        if (action === 'open') {
          selectScenario('live:' + runId);
          activateTab('dispatch');
        }
      });
    }
    renderRunHistory();
  }

  function fileTable(files) {
    var rows = files.map(function (file) {
      return '<tr><td>' + esc(file.role) + '</td>' +
        '<td class="path-cell">' + esc(file.path) + '</td>' +
        '<td class="num">' + fmtBytes(file.bytes) + '</td>' +
        '<td class="num">' + (file.rows == null ? '—' : fmt(file.rows, 0)) + '</td>' +
        '<td class="sha-cell" title="' + esc(file.sha256) + '">' + esc(String(file.sha256).slice(0, 12)) + '…</td></tr>';
    }).join('');
    return '<div class="table-wrap"><table class="data-table"><thead><tr><th>Role</th><th>Path</th><th class="num">Bytes</th><th class="num">Rows</th><th>SHA-256</th></tr></thead><tbody>' + rows + '</tbody></table></div>';
  }

  function renderOsecanStatic() {
    if (!state.core) return;
    var links = state.core.links;
    var validation = links.validation.national_cap_reconciliation;
    var familyHtml = '<div class="validation-strip">National cap reconciliation: ' + validation.rows +
      ' rows · tier sum = rest ' + (validation.all_tier_sum_equals_rest ? '✓' : '✗') +
      ' · national = 200 Mm³ total ' + (validation.all_national_equals_200m_total ? '✓' : '✗') +
      ' · max residual ' + fmt(validation.max_abs_tier_residual_pj, 6) + ' PJ</div>';

    var familyRows = links.families.map(function (family) {
      var scenarioFamily = state.core.scenarios.families.filter(function (f) { return f.family === family.family; })[0];
      var familyScenarios = state.core.scenarios.scenarios.filter(function (sc) { return sc.family === family.family; });
      var diagnostic = familyScenarios.some(function (sc) { return sc.flags.diagnostic; });
      var filesOk = family.files.length === 3;
      var shaOk = family.files.every(function (file) { return String(file.sha256).length === 64; });
      var statusBadge = family.fleet_corrected
        ? '<span class="badge badge--fleet">fleet-corrected</span>'
        : (family.superseded_for_fleet
          ? '<span class="badge badge--prefleet">' + esc(FLEET_BANNER_TEXT) + '</span>'
          : (family.superseded_for_emissions
            ? '<span class="badge badge--superseded">superseded</span>'
            : (family.post_fix_emissions ? '<span class="badge badge--postfix">post-fix</span>' : '<span class="badge badge--ink">pre-fix</span>')));
      return '<details class="family-row"><summary>' +
        '<span class="check-pill' + (filesOk && shaOk ? '' : ' is-warn') + '">' + (filesOk && shaOk ? 'files recorded' : 'check') + '</span>' +
        '<span class="family-summary-label">' + esc(scenarioFamily ? scenarioFamily.label : family.family) + '</span>' +
        statusBadge + (diagnostic ? '<span class="badge badge--diag">diagnostic</span>' : '') +
        '<span class="family-summary-path">' + esc(family.source_dir) + '</span></summary>' +
        '<div class="family-body">' + fileTable(family.files) + '</div></details>';
    }).join('');
    $('osecan-family-table').innerHTML = familyHtml + familyRows;
    $('osecan-input-table').innerHTML = fileTable(links.input_files);
    $('osecan-supbcw-table').innerHTML = fileTable(links.supbcw_inputs);
  }

  /* ---------------- Economics ---------------- */

  function validateEconomics(econ) {
    requireTrue(econ && econ.schema_version === 'economics/1', 'economics schema mismatch');
    var h = econ.headline || {};
    requireTrue(h.rows === 945 && h.zone_system_groups === 21, 'economics row count mismatch');
    requireTrue(Math.abs(h.median_base_net_model_cad_m3 - 48.84) < 1e-9, 'stale economics median');
    requireTrue(Math.abs(h.min_base_net_model_cad_m3 + 23.38) < 1e-9, 'stale economics minimum');
    requireTrue(Math.abs(h.max_base_net_model_cad_m3 - 86.85) < 1e-9, 'stale economics maximum');
    requireTrue(h.negative_net_base_rows === 168, 'stale economics negative-row count');
    requireTrue(Array.isArray(econ.zones) && econ.zones.length === 7, 'economics zone count mismatch');
    econ.zones.forEach(function (zone) {
      requireTrue(zone && Array.isArray(zone.systems) && zone.systems.length === 3, 'economics system count mismatch');
      zone.systems.forEach(function (group) {
        requireTrue(ECONOMICS_SYSTEMS.indexOf(group.system) !== -1, 'unknown economics system');
        [group.low_cad_m3, group.base_cad_m3, group.high_cad_m3].forEach(function (value) {
          requireTrue(Number.isFinite(value), 'non-finite economics value');
        });
      });
    });
    requireTrue(econ.qc_reference &&
      econ.qc_reference.net_value_status === 'separate_reference_not_net_value', 'QC reference is not separated');
    requireTrue(Math.abs(econ.qc_reference.cost_spread_after_transfers_cad_m3 - 0.81) < 1e-9, 'stale QC spread');
    requireTrue(Array.isArray(econ.evidence_rows) && econ.evidence_rows.length > 0, 'evidence tier rows are missing');
    requireTrue(econ.labels && econ.labels.evidence === 'model_estimate' &&
      econ.labels.policy_grade === false, 'economics evidence labels mismatch');
    requireTrue(econ.labels.forest_lp_input === false && econ.labels.public_osecan_input === false,
      'economics must stay outside the Forest LP and public OSeCAN');
    requireTrue(econ.downloads && econ.downloads.detail_csv && econ.downloads.model_inputs_zip,
      'economics downloads are missing');
  }

  function economicsScale(econ) {
    var values = [];
    econ.zones.forEach(function (zone) {
      zone.systems.forEach(function (group) {
        values.push(group.low_cad_m3, group.base_cad_m3, group.high_cad_m3);
      });
    });
    var low = Math.min.apply(null, values);
    var high = Math.max.apply(null, values);
    var padding = Math.max(5, (high - low) * 0.04);
    return { min: Math.floor(low - padding), max: Math.ceil(high + padding) };
  }

  function economicsPct(value, scale) {
    return ((value - scale.min) / (scale.max - scale.min)) * 100;
  }

  function economicsBadges(econ) {
    return '<span class="badge badge--econ-public">public_reference</span>' +
      '<span class="badge badge--econ-model">' + esc(econ.labels.evidence) + '</span>' +
      '<span class="badge badge--econ-policy">policy_grade=' + (econ.labels.policy_grade ? 'true' : 'false') + '</span>' +
      '<span class="badge badge--econ-readonly">reported sensitivity · read-only</span>' +
      '<span class="badge badge--econ-readonly">no Forest LP / OSeCAN input</span>';
  }

  function renderEconomicsRange(econ) {
    var h = econ.headline;
    var scale = economicsScale(econ);
    var low = economicsPct(h.min_base_net_model_cad_m3, scale);
    var high = economicsPct(h.max_base_net_model_cad_m3, scale);
    var median = economicsPct(h.median_base_net_model_cad_m3, scale);
    var zero = economicsPct(0, scale);
    var negativeWidth = Math.max(0, Math.min(high, zero) - low);
    $('economics-range').innerHTML =
      '<div class="economics-range-axis">' +
        '<span class="economics-range-zero-label" style="left:' + zero + '%">0</span>' +
      '</div>' +
      '<div class="economics-range-track" aria-hidden="true">' +
        '<span class="economics-range-band" style="left:' + low + '%;width:' + Math.max(0, high - low) + '%"></span>' +
        '<span class="economics-range-negative" style="left:' + low + '%;width:' + negativeWidth + '%"></span>' +
        '<span class="economics-range-zero" style="left:' + zero + '%"></span>' +
        '<span class="economics-range-median" style="left:' + median + '%"></span>' +
      '</div>' +
      '<div class="economics-range-labels">' +
        '<span>' + fmt(h.min_base_net_model_cad_m3, 2) + '</span>' +
        '<span>median <strong>' + fmt(h.median_base_net_model_cad_m3, 2) + '</strong></span>' +
        '<span>' + fmt(h.max_base_net_model_cad_m3, 2) + '</span>' +
      '</div>' +
      '<div class="economics-range-foot">' +
        '<span class="economics-range-key"><i class="is-negative"></i>negative part of base range</span>' +
        '<span class="economics-range-key"><i class="is-median"></i>median</span>' +
        '<span class="mono small">' + fmt(h.negative_net_base_rows, 0) + ' / ' + fmt(h.rows, 0) +
          ' rows below zero · CAD/m³</span>' +
      '</div>';
  }

  function renderEconomicsQc(econ) {
    var qc = econ.qc_reference;
    $('economics-qc').innerHTML =
      '<p class="kicker">Separate reference · QC</p>' +
      '<h3>Not net value</h3>' +
      '<div class="economics-qc-hero">' +
        '<strong>' + fmt(qc.cost_spread_after_transfers_cad_m3, 2) + '</strong>' +
        '<span>CAD/m³ after-transfer cost spread</span>' +
      '</div>' +
      '<span class="badge badge--econ-qc">separate_reference_not_net_value</span>' +
      '<dl class="economics-qc-list">' +
        '<div><dt>Purchase cost</dt><dd>' + fmt(qc.purchase_cost_cad_m3, 2) + '</dd></div>' +
        '<div><dt>BGAD before transfers</dt><dd>' + fmt(qc.bgad_before_transfers_cad_m3, 2) + '</dd></div>' +
        '<div><dt>Transfers</dt><dd>' + fmt(qc.transfers_total_cad_m3, 2) + '</dd></div>' +
        '<div><dt>BGAD after transfers</dt><dd>' + fmt(qc.bgad_after_transfers_cad_m3, 2) + '</dd></div>' +
        '<div><dt>Spread before transfers</dt><dd>' + fmt(qc.cost_spread_before_transfers_cad_m3, 2) + '</dd></div>' +
      '</dl>' +
      '<p class="method-note">' + esc(qc.notes) + '</p>' +
      '<p class="method-note mono small">' + esc(qc.geography) + ' · ' + esc(qc.species_group) +
        ' · ' + fmt(qc.price_year, 0) + ' · ' + esc(qc.evidence) + ' · policy_grade=false</p>';
  }

  function renderEconomicsTable(econ) {
    var scale = economicsScale(econ);
    var rows = '';
    econ.zones.forEach(function (zone) {
      zone.systems.forEach(function (group, index) {
        var lowPct = economicsPct(group.low_cad_m3, scale);
        var highPct = economicsPct(group.high_cad_m3, scale);
        rows += '<tr class="' + (group.negative ? 'is-negative' : '') + '">' +
          (index === 0
            ? '<td class="economics-zone-cell" rowspan="' + zone.systems.length + '"><strong>' +
              esc(zone.zone) + '</strong><span>' + esc(zone.price_region) + ' · ' + fmt(zone.n_rows, 0) +
              ' rows</span></td>'
            : '') +
          '<td><span class="badge badge--system badge--system-' + esc(group.system) + '">' +
            esc(group.system) + '</span></td>' +
          '<td class="num' + (group.low_cad_m3 < 0 ? ' is-negative-value' : '') + '">' +
            fmt(group.low_cad_m3, 2) + '</td>' +
          '<td class="num economics-base' + (group.base_cad_m3 < 0 ? ' is-negative-value' : '') + '">' +
            fmt(group.base_cad_m3, 2) + '</td>' +
          '<td class="num' + (group.high_cad_m3 < 0 ? ' is-negative-value' : '') + '">' +
            fmt(group.high_cad_m3, 2) + '</td>' +
          '<td class="num mono">' + fmt(group.base_min_cad_m3, 2) + ' to ' + fmt(group.base_max_cad_m3, 2) + '</td>' +
          '<td><span class="economics-range-mini" aria-hidden="true">' +
            '<span class="economics-range-mini-fill" style="left:' + lowPct + '%;width:' +
              Math.max(0.8, highPct - lowPct) + '%"></span>' +
            '<span class="economics-range-mini-zero" style="left:' + economicsPct(0, scale) + '%"></span>' +
          '</span></td>' +
          '<td class="num' + (group.negative_rows ? ' is-negative-value' : '') + '">' +
            fmt(group.negative_rows, 0) + ' / ' + fmt(group.n_rows, 0) + '</td>' +
          '</tr>';
      });
    });
    $('economics-table').innerHTML =
      '<caption>Modeled base net_model by zone and system · CAD/m³ · summary medians · low/base/high are model scenarios, not observations</caption>' +
      '<thead><tr><th>Zone</th><th>System</th><th class="num">Low</th><th class="num">Base</th>' +
      '<th class="num">High</th><th class="num">Base range</th><th>Position</th><th class="num">Negative</th></tr></thead>' +
      '<tbody>' + rows + '</tbody>';
  }

  function renderEconomicsEvidence(econ) {
    var badges = econ.evidence_tiers.map(function (tier) {
      return '<span class="badge badge--econ-tier">' + esc(tier) + '</span>';
    }).join('');
    var rows = econ.evidence_rows.map(function (row) {
      var revenue = row.revenue_median_cad_m3 == null
        ? '<span class="muted">not estimated</span>'
        : '<span class="mono">' + fmt(row.revenue_min_cad_m3, 2) + ' / ' +
          fmt(row.revenue_median_cad_m3, 2) + ' / ' + fmt(row.revenue_max_cad_m3, 2) + '</span>';
      return '<tr>' +
        '<td>' + esc(row.jurisdiction) + '</td>' +
        '<td><span class="badge badge--econ-tier">' + esc(row.evidence_tier) + '</span></td>' +
        '<td>' + esc(row.revenue_basis) + '<span class="economics-evidence-measure">' +
          esc(row.revenue_measure) + '</span></td>' +
        '<td class="num">' + revenue + '</td>' +
        '<td><span class="badge badge--econ-status">' + esc(row.net_value_status) + '</span>' +
          '<span class="badge badge--econ-policy">policy_grade=' + (row.policy_grade ? 'true' : 'false') + '</span></td>' +
        '<td>' + esc(row.cost_coverage) + '</td></tr>';
    }).join('');
    $('economics-evidence').innerHTML =
      '<div class="economics-tier-strip">' + badges + '</div>' +
      '<details class="fold-block economics-evidence-fold">' +
        '<summary>' + fmt(econ.evidence_rows.length, 0) + ' evidence rows · all not_estimated · policy_grade=false</summary>' +
        '<div><div class="table-wrap"><table class="data-table data-table--compact economics-evidence-table">' +
          '<caption>Separated evidence register; revenue is never combined with the QC procurement cost or a modeled margin.</caption>' +
          '<thead><tr><th>Jurisdiction</th><th>Evidence tier</th><th>Revenue basis</th><th class="num">Min / median / max (CAD/m³)</th><th>Net value</th><th>Cost coverage</th></tr></thead>' +
          '<tbody>' + rows + '</tbody></table></div></div>' +
      '</details>';
  }

  function renderEconomicsCaveat(econ) {
    var caveats = econ.caveats || [];
    var visible = caveats.slice(0, 6);
    var rest = caveats.slice(6);
    $('economics-caveat').innerHTML =
      '<strong>Published averages + proxy cost model · not observed · not policy · no BC+QC total</strong>' +
      '<p>Corrected reported sensitivity: published mill-delivered price averages plus a proxy logging/haul cost model and a published Interior silviculture allowance. Not observed transactions, not a mill margin, not policy grade, and never a combined BC+QC national total.</p>' +
      '<ul>' + visible.map(function (item) { return '<li>' + esc(item) + '</li>'; }).join('') + '</ul>' +
      (rest.length
        ? '<details><summary>Full caveat register (' + fmt(rest.length, 0) + ' more)</summary><ul>' +
          rest.map(function (item) { return '<li>' + esc(item) + '</li>'; }).join('') + '</ul></details>'
        : '') +
      '<p class="economics-nonclaims">Non-claims: ' + esc((econ.non_claims || []).join(' · ')) + '</p>';
  }

  function renderEconomicsDownloads(econ) {
    var detail = econ.downloads.detail_csv;
    var bundle = econ.downloads.model_inputs_zip;
    var manifest = econ.downloads.manifest;
    $('economics-downloads').innerHTML =
      '<a class="economics-download" href="' + esc(DATA_ROOT + detail.path) + '" download>' +
        '<span class="economics-download-label">' + esc(detail.label) + '</span>' +
        '<span class="economics-download-meta">' + fmt(detail.rows, 0) + ' rows · ' +
          fmtBytes(detail.bytes) + '</span>' +
        '<span class="economics-download-hash mono">sha256 ' + esc(String(detail.sha256).slice(0, 16)) + '…</span>' +
      '</a>' +
      '<a class="economics-download" href="' + esc(DATA_ROOT + bundle.path) + '" download>' +
        '<span class="economics-download-label">' + esc(bundle.label) + '</span>' +
        '<span class="economics-download-meta">' + fmt(bundle.files.length, 0) + ' files · ' +
          fmtBytes(bundle.bytes) + '</span>' +
        '<span class="economics-download-hash mono">sha256 ' + esc(String(bundle.sha256).slice(0, 16)) + '…</span>' +
      '</a>' +
      '<a class="economics-download" href="' + esc(DATA_ROOT + manifest.path) + '" download>' +
        '<span class="economics-download-label">' + esc(manifest.label) + '</span>' +
        '<span class="economics-download-meta">source hashes · bundle hashes · validation checks</span>' +
        '<span class="economics-download-hash mono">' + esc(manifest.media_type) + '</span>' +
      '</a>';
  }

  function renderEconomicsChart() {
    if (!state.economics) return;
    var container = $('economics-chart');
    if (!container) return;
    if (!window.echarts) {
      container.innerHTML = '<div class="empty-state" style="display:grid">ECharts failed to load. Check vendor/echarts.min.js.</div>';
      return;
    }
    var econ = state.economics;
    var zoneLabels = econ.zones.map(function (zone) { return zone.zone.replace(/ Zone$/, ''); });
    var data = [];
    var bases = [];
    econ.zones.forEach(function (zone, zoneIndex) {
      zone.systems.forEach(function (group, systemIndex) {
        data.push({ value: [systemIndex, zoneIndex, group.base_cad_m3], group: group, zone: zone.zone });
        bases.push(group.base_cad_m3);
      });
    });
    var minBase = Math.min.apply(null, bases);
    var maxBase = Math.max.apply(null, bases);
    if (!state.economicsChart) {
      state.economicsChart = window.echarts.init(container, null, { renderer: 'canvas' });
    }
    state.economicsChart.setOption({
      animationDuration: 520,
      textStyle: { fontFamily: 'IBM Plex Sans, Segoe UI, sans-serif', color: '#435347' },
      grid: { left: 158, right: 26, top: 18, bottom: 82, containLabel: false },
      tooltip: {
        trigger: 'item',
        confine: true,
        backgroundColor: '#0c1f19',
        borderColor: '#d98a2b',
        borderWidth: 1,
        textStyle: { color: '#f3ead7', fontFamily: 'IBM Plex Sans, sans-serif', fontSize: 12 },
        formatter: function (params) {
          var group = params.data.group;
          return '<strong>' + esc(params.data.zone) + ' · ' + esc(group.system) + '</strong><br>' +
            'Base median: ' + fmt(group.base_cad_m3, 2) + ' CAD/m³<br>' +
            'Low / high: ' + fmt(group.low_cad_m3, 2) + ' / ' + fmt(group.high_cad_m3, 2) + '<br>' +
            'Negative rows: ' + fmt(group.negative_rows, 0) + ' / ' + fmt(group.n_rows, 0);
        }
      },
      xAxis: {
        type: 'category',
        data: ECONOMICS_SYSTEMS,
        axisTick: { show: false },
        axisLine: { lineStyle: { color: '#b8a57e' } },
        axisLabel: { fontFamily: 'IBM Plex Mono, monospace', fontSize: 10, color: '#6c786c' },
        splitArea: { show: false }
      },
      yAxis: {
        type: 'category',
        data: zoneLabels,
        axisTick: { show: false },
        axisLine: { lineStyle: { color: '#b8a57e' } },
        axisLabel: { fontFamily: 'IBM Plex Sans, sans-serif', fontSize: 10, color: '#435347' },
        splitArea: { show: false }
      },
      visualMap: {
        min: minBase,
        max: maxBase,
        calculable: false,
        orient: 'horizontal',
        left: 'center',
        bottom: 8,
        text: ['high', 'low'],
        textStyle: { fontFamily: 'IBM Plex Mono, monospace', fontSize: 9, color: '#6c786c' },
        inRange: { color: ['#7e3823', '#a94f31', '#e9dcc3', '#fbf6e9', '#93a894', '#2c5746', '#17382c'] }
      },
      series: [{
        name: 'Base median',
        type: 'heatmap',
        data: data,
        label: {
          show: true,
          fontFamily: 'IBM Plex Mono, monospace',
          fontSize: 9,
          color: '#17251d',
          formatter: function (params) { return fmt(params.value[2], 2); }
        },
        itemStyle: { borderColor: '#f3ead7', borderWidth: 2 },
        emphasis: { itemStyle: { borderColor: '#d98a2b', borderWidth: 2 } }
      }]
    }, true);
  }

  function renderEconomics() {
    if (!state.economics) return;
    var econ = state.economics;
    var h = econ.headline;
    $('economics-badges').innerHTML = economicsBadges(econ);
    var summarySource = econ.sources.filter(function (source) {
      return /bc_open_net_value_summary\.csv$/.test(source.path);
    })[0];
    var detailSource = econ.sources.filter(function (source) {
      return /bc_open_net_value\.csv$/.test(source.path) && !/summary/.test(source.path);
    })[0];
    $('economics-source-note').innerHTML = 'Display medians: <span class="mono">' +
      esc(summarySource ? summarySource.path : 'bc_open_net_value_summary.csv') + '</span> · full detail/download: <span class="mono">' +
      esc(detailSource ? detailSource.path : 'bc_open_net_value.csv') + '</span> · ' + fmt(h.rows, 0) + ' rows.';
    $('economics-generated').textContent = 'Generated ' + fmtDate(econ.generated_utc) + ' · ' + econ.zones.length +
      ' zones · ' + fmt(h.zone_system_groups, 0) + ' groups · ' + fmt(econ.downloads.model_inputs_zip.files.length, 0) +
      ' model-input files · schema ' + econ.schema_version;
    $('economics-headline').innerHTML =
      metricCard('Median modeled margin', fmt(h.median_base_net_model_cad_m3, 2), 'CAD/m³',
        fmt(h.rows, 0) + ' rows · ' + fmt(h.zone_system_groups, 0) + ' zone × system groups', true) +
      metricCard('Base range', fmt(h.min_base_net_model_cad_m3, 2) + ' to ' + fmt(h.max_base_net_model_cad_m3, 2),
        'CAD/m³', 'lowest and highest modeled base row', false) +
      metricCard('Negative rows', fmt(h.negative_net_base_rows, 0) + ' / ' + fmt(h.rows, 0),
        'rows', fmtPct(h.negative_net_base_share, 1) + ' of modeled base rows', false) +
      metricCard('Evidence tier', econ.labels.evidence, 'not observed',
        'source: ' + econ.labels.source_licensing + ' · policy_grade=false', false);
    renderEconomicsRange(econ);
    renderEconomicsQc(econ);
    renderEconomicsTable(econ);
    renderEconomicsEvidence(econ);
    renderEconomicsCaveat(econ);
    renderEconomicsDownloads(econ);
    $('economics-loading').hidden = true;
    $('economics-content').hidden = false;
    if (state.tab === 'economics' && state.economicsView === 'bc') renderEconomicsChart();
  }

  /* ---------------- National economics ---------------- */

  function validateNational(national, manifest) {
    requireTrue(national && national.schema_version === NATIONAL_SCHEMA, 'national economics schema mismatch');
    requireTrue(national.model_id === 'national_economics_v2_3', 'national economics model id mismatch');
    requireTrue(national.default_view === 'evidence_coverage', 'national economics must default to evidence coverage');
    requireTrue(national.role === 'evidence_coverage_with_national_diagnostic',
      'national economics role must be evidence coverage');
    var labels = national.labels || {};
    requireTrue(labels.evidence === 'model_estimate' && labels.observed === false &&
      labels.policy_grade === false, 'national evidence labels mismatch');
    requireTrue(labels.not_decision_grade === true && labels.ranking_performed === false,
      'national evidence must declare not-decision-grade and no ranking');
    requireTrue(labels.combined_national_net_value === false,
      'national economics must not claim a combined national net value');
    requireTrue(labels.forest_lp_input === false && labels.public_osecan_input === false,
      'national economics must stay outside the Forest LP and public OSeCAN');
    requireTrue(labels.national_diagnostic_label === 'model_estimate_not_policy',
      'national diagnostic label mismatch');

    var decision = national.decision || {};
    requireTrue(decision.base_scenario === 'donor_flat' && decision.sensitivity_scenario === 'stumpage_scaled',
      'national base/sensitivity decision mismatch');
    requireTrue(decision.stumpage_scaled_observed === false &&
      decision.stumpage_scaled_policy_grade === false,
      'national sensitivity must not be observed or policy grade');

    requireTrue(Array.isArray(national.scenarios) && national.scenarios.length === 2,
      'national scenario list is incomplete');
    requireTrue(national.scenarios.filter(function (scenario) { return scenario.is_base === true; }).length === 1,
      'national scenario list must declare exactly one base');

    var diagnostic = national.national_diagnostic || {};
    ['donor_flat', 'stumpage_scaled'].forEach(function (scenario) {
      var values = diagnostic[scenario];
      requireTrue(values && Number.isFinite(values.low_cad_m3) &&
        Number.isFinite(values.base_cad_m3) && Number.isFinite(values.high_cad_m3),
        'national diagnostic is incomplete for ' + scenario);
      requireTrue(values.low_cad_m3 <= values.base_cad_m3 && values.base_cad_m3 <= values.high_cad_m3,
        'national diagnostic is unordered for ' + scenario);
    });
    requireTrue(diagnostic.not_decision_grade === true && diagnostic.display_role === 'diagnostic_not_headline',
      'national diagnostic must be quiet and labelled');
    requireTrue(diagnostic.donor_flat.base_cad_m3 > 40 && diagnostic.donor_flat.base_cad_m3 < 46,
      'national base diagnostic is not the v2.3 donor_flat value');
    requireTrue(diagnostic.stumpage_scaled.base_cad_m3 < 0,
      'national sensitivity diagnostic is not the v2.3 stumpage_scaled value');

    var totals = national.national_margin_totals || {};
    requireTrue(totals.label === 'model_estimate_not_policy' &&
      totals.observed === false && totals.policy_grade === false,
      'national total margin labels mismatch');
    requireTrue(totals.not_policy_result === true && totals.ranking_performed === false &&
      totals.combined_national_net_value === false,
      'national total margin must stay a non-policy diagnostic without ranking');
    requireTrue(totals.province_count === 13 && totals.volume_basis === '119m_allocation',
      'national total margin coverage or volume basis mismatch');
    ['donor_flat', 'stumpage_scaled'].forEach(function (scenario) {
      var values = (totals.scenarios || {})[scenario];
      requireTrue(values && Number.isFinite(values.national_total_low_m_cad) &&
        Number.isFinite(values.national_total_base_m_cad) &&
        Number.isFinite(values.national_total_high_m_cad),
        'national total margin is incomplete for ' + scenario);
      requireTrue(values.national_total_low_m_cad <= values.national_total_base_m_cad &&
        values.national_total_base_m_cad <= values.national_total_high_m_cad,
        'national total margin is unordered for ' + scenario);
    });
    var totalDonor = 0;
    var totalScaled = 0;
    var totalRows = 0;
    (national.jurisdictions || []).forEach(function (row) {
      var total = row.total_margin_119m || {};
      var donor = total.donor_flat || {};
      var scaled = total.stumpage_scaled || {};
      requireTrue(Number.isFinite(donor.total_base_m_cad) &&
        Number.isFinite(scaled.total_base_m_cad),
        'province total margin is missing for ' + row.province);
      requireTrue(donor.total_low_m_cad <= donor.total_base_m_cad &&
        donor.total_base_m_cad <= donor.total_high_m_cad,
        'province total margin is unordered for ' + row.province);
      if (donor.zero_volume) {
        requireTrue(row.province === 'NU' && donor.total_base_m_cad === 0,
          'zero-volume total margin must only be NU');
      }
      totalDonor += donor.total_base_m_cad;
      totalScaled += scaled.total_base_m_cad;
      totalRows += 1;
    });
    requireTrue(totalRows === 13,
      'province total margin rows are incomplete');
    requireTrue(Math.abs(totalDonor - totals.scenarios.donor_flat.national_total_base_m_cad) < 0.01,
      'national donor_flat total margin does not equal the province sum');
    requireTrue(Math.abs(totalScaled - totals.scenarios.stumpage_scaled.national_total_base_m_cad) < 0.01,
      'national stumpage_scaled total margin does not equal the province sum');

    var netValue = national.forest_lp_net_value_sensitivity || {};
    requireTrue(netValue.model_id === 'forest_lp_net_value_sensitivity_v1' &&
      netValue.schema_version === 'national/forest-lp-net-value-sensitivity/1',
      'Forest LP net-value sensitivity schema mismatch');
    var netLabels = netValue.labels || {};
    requireTrue(netLabels.net_value_status === 'model_estimate_not_policy' &&
      netLabels.observed === false && netLabels.policy_grade === false,
      'Forest LP net-value sensitivity labels mismatch');
    requireTrue(netLabels.lp_objective === 'not_used' && netLabels.forest_lp_input === false &&
      netLabels.public_osecan_input === false,
      'Forest LP net-value sensitivity must stay outside the LP objective and public OSeCAN');
    requireTrue(netLabels.forest_lp_objective_changed === false &&
      netLabels.v1_outputs_changed === false && netLabels.combined_national_net_value === false &&
      netLabels.ranking_performed === false,
      'Forest LP net-value sensitivity must not change the LP, rank, or claim a combined total');
    var netCoverage = netValue.coverage || {};
    requireTrue(netCoverage.allocation_rows === 117 && netCoverage.group_rows === 18 &&
      netCoverage.documented_ceiling_rows === 6 && netCoverage.infeasible_rows === 4,
      'Forest LP net-value sensitivity coverage mismatch');
    requireTrue(Array.isArray(netValue.rows) && netValue.rows.length === 18,
      'Forest LP net-value sensitivity rows are incomplete');
    var documentedRows = 0;
    var infeasibleRows = 0;
    var documentedKeys = new Set();
    netValue.rows.forEach(function (row) {
      requireTrue(row.cap_case === 'documented_ceiling' || row.cap_case === 'intensity_1.0' ||
        row.cap_case === 'intensity_1.2', 'unexpected net-value cap case');
      requireTrue(['100m', '119m', '150m'].indexOf(row.allocation_case) !== -1 &&
        ['donor_flat', 'stumpage_scaled'].indexOf(row.scenario) !== -1,
        'unexpected net-value allocation case or scenario');
      requireTrue(row.scenario_label === row.scenario_role &&
        (row.scenario_role === 'base' || row.scenario_role === 'sensitivity'),
        'net-value scenario role mismatch');
      requireTrue(row.observed === false && row.policy_grade === false &&
        row.net_value_status === 'model_estimate_not_policy' && row.lp_objective === 'not_used',
        'net-value row labels mismatch');
      if (row.feasible) {
        requireTrue(row.case_status === 'optimal' && Number.isFinite(row.net_value_low_m_cad) &&
          Number.isFinite(row.net_value_base_m_cad) && Number.isFinite(row.net_value_high_m_cad),
          'feasible net-value row is blank');
        requireTrue(row.net_value_low_m_cad <= row.net_value_base_m_cad &&
          row.net_value_base_m_cad <= row.net_value_high_m_cad,
          'feasible net-value row is unordered');
        requireTrue(Number.isFinite(row.negative_province_count),
          'feasible net-value row is missing its negative province count');
      } else {
        infeasibleRows += 1;
        requireTrue(row.case_status === 'infeasible' &&
          row.net_value_low_m_cad === null && row.net_value_base_m_cad === null &&
          row.net_value_high_m_cad === null && row.negative_province_count === null,
          'infeasible net-value row must stay blank, not zero');
      }
      if (row.cap_case === 'documented_ceiling') {
        documentedRows += 1;
        documentedKeys.add(row.allocation_case + '/' + row.scenario);
      }
    });
    requireTrue(documentedRows === 6 && documentedKeys.size === 6,
      'documented-ceiling net-value table must have 3 cases x 2 scenarios');
    requireTrue(infeasibleRows === 4,
      '150m intensity 1.0 and 1.2 net-value rows must stay infeasible and blank');

    var allocationLp = netValue.economic_allocation_sensitivity || {};
    requireTrue(allocationLp.model_id === 'provincial_allocation_net_value_lp_v1' &&
      allocationLp.schema_version === 'national/provincial-allocation-net-value-lp/1',
      'economic allocation sensitivity schema mismatch');
    var allocationLabels = allocationLp.labels || {};
    requireTrue(allocationLabels.evidence === 'model_estimate' &&
      allocationLabels.lp_objective === 'net_value_sensitivity' &&
      allocationLabels.canonical_changed === false,
      'economic allocation sensitivity labels mismatch');
    requireTrue(allocationLabels.observed === false && allocationLabels.policy_grade === false &&
      allocationLabels.public_osecan_input === false && allocationLabels.ranking_performed === false &&
      allocationLabels.combined_national_net_value === false,
      'economic allocation sensitivity must stay read-only and model-only');
    var allocationCoverage = allocationLp.coverage || {};
    requireTrue(allocationCoverage.documented_ceiling_rows === 6 &&
      allocationCoverage.province_shift_rows === 13 &&
      allocationCoverage.province_shift_level === '119m' &&
      allocationCoverage.province_count === 13,
      'economic allocation sensitivity coverage mismatch');
    requireTrue(Array.isArray(allocationLp.rows) && allocationLp.rows.length === 6,
      'economic allocation sensitivity must have six rows');
    var allocationKeys = new Set();
    allocationLp.rows.forEach(function (row) {
      requireTrue(['100m', '119m', '150m'].indexOf(row.level) !== -1 &&
        ['donor_flat', 'stumpage_scaled'].indexOf(row.scenario) !== -1,
        'unexpected economic allocation case or scenario');
      requireTrue(row.evidence === 'model_estimate' && row.observed === false &&
        row.policy_grade === false && row.lp_objective === 'net_value_sensitivity' &&
        row.canonical_changed === false,
        'economic allocation row labels mismatch');
      requireTrue(Number.isFinite(row.baseline_m_cad) && Number.isFinite(row.optimized_m_cad) &&
        Number.isFinite(row.delta_m_cad),
        'economic allocation row is blank');
      requireTrue(Math.abs(row.delta_m_cad - (row.optimized_m_cad - row.baseline_m_cad)) < 0.001,
        'economic allocation delta does not equal optimized minus baseline');
      allocationKeys.add(row.level + '/' + row.scenario);
    });
    requireTrue(allocationKeys.size === 6,
      'economic allocation rows must be 3 cases x 2 scenarios');
    requireTrue(Array.isArray(allocationLp.province_shifts) &&
      allocationLp.province_shifts.length === 13,
      'province allocation shift table must have 13 provinces');
    var shiftProvinces = new Set();
    allocationLp.province_shifts.forEach(function (row) {
      requireTrue(row.level === '119m' && Number.isFinite(row.baseline_m3) &&
        row.scenarios && row.scenarios.donor_flat && row.scenarios.stumpage_scaled,
        'province allocation shift row is incomplete');
      requireTrue(Number.isFinite(row.scenarios.donor_flat.optimized_m3) &&
        Number.isFinite(row.scenarios.donor_flat.delta_m3) &&
        Number.isFinite(row.scenarios.stumpage_scaled.optimized_m3) &&
        Number.isFinite(row.scenarios.stumpage_scaled.delta_m3),
        'province allocation shift values are incomplete');
      shiftProvinces.add(row.province);
    });
    requireTrue(shiftProvinces.size === 13,
      'province allocation shifts must cover 13 unique provinces');
    requireTrue(typeof allocationLp.donor_price_caveat === 'string' &&
      allocationLp.donor_price_caveat.indexOf('donor/flat price proxy') !== -1,
      'economic allocation sensitivity is missing the donor-price caveat');

    var coverage = national.evidence_coverage || {};
    requireTrue(coverage.default_view === 'evidence_coverage' && coverage.not_decision_grade === true,
      'national evidence coverage is not evidence-first');
    requireTrue(coverage.jurisdiction_count === 13 && coverage.cell_count === 65 &&
      coverage.component_count === 5, 'national evidence coverage counts mismatch');
    var price = coverage.volume_weighted || {};
    requireTrue(price.direct_reported && Math.abs(price.direct_reported.share - 0.33601842) < 1e-8,
      'direct/reported price share is not the v2.3 value');
    requireTrue(price.direct_reported.volume_basis === '119m_allocation_sensitivity',
      'direct/reported price share must state its volume basis');
    requireTrue(price.donor && Math.abs(price.direct_reported.share + price.donor.share +
      (price.assumption ? price.assumption.share : 0) - 1) < 1e-6,
      'national price coverage shares do not sum to one');
    var cost = coverage.cost_evidence || {};
    var costShares = cost.volume_weighted || {};
    requireTrue(cost.volume_basis === 'observed_2024_m3' &&
      cost.sensitivity_volume_basis === '119m_allocation_sensitivity',
      'cost coverage volume basis mismatch');
    requireTrue(costShares.component_stack && Math.abs(costShares.component_stack.share - 0.54477285) < 1e-8,
      'component-stack cost share mismatch');
    requireTrue(costShares.industry_aggregate_proxy &&
      Math.abs(costShares.industry_aggregate_proxy.share - 0.45522715) < 1e-8,
      'industry aggregate proxy cost share mismatch');
    requireTrue(costShares.donor_fallback && Math.abs(costShares.donor_fallback.share) < 1e-12,
      'donor fallback cost share must be zero');
    requireTrue(costShares.component_stack.share + costShares.industry_aggregate_proxy.share +
      costShares.donor_fallback.share - 1 < 1e-6,
      'national cost coverage shares do not sum to one');
    requireTrue(costShares.industry_aggregate_proxy.cells === 10 &&
      costShares.component_stack.cells === 2 && costShares.donor_fallback.cells === 1,
      'national cost cell counts mismatch');
    requireTrue(Array.isArray(coverage.aggregate_proxy_jurisdictions) &&
      coverage.aggregate_proxy_jurisdictions.length === 10,
      'aggregate-proxy jurisdiction list is incomplete');
    requireTrue(Array.isArray(coverage.donor_fallback_jurisdictions) &&
      coverage.donor_fallback_jurisdictions.join(',') === 'NU',
      'NU must be the only donor-fallback jurisdiction');
    requireTrue(Array.isArray(coverage.direct_jurisdictions) &&
      coverage.direct_jurisdictions.join(',') === 'BC',
      'direct/reported price jurisdiction mismatch');
    requireTrue(coverage.direct_cell_count === 3 && coverage.proxy_cell_count === 2 &&
      coverage.donor_cell_count === 60, 'national evidence cell counts mismatch');
    requireTrue(coverage.donor_only_count === 11 && coverage.donor_price_count === 12,
      'national price evidence jurisdiction counts mismatch');
    requireTrue(typeof coverage.warning === 'string' &&
      coverage.warning.toLowerCase().indexOf('provisional aggregate') !== -1,
      'aggregate-proxy warning is missing');

    var ranking = national.ranking || {};
    requireTrue(ranking.performed === false && ranking.aggregate_proxy_excluded === true,
      'national economics must not rank aggregate-proxy margins');

    requireTrue(Array.isArray(national.jurisdictions) && national.jurisdictions.length === 13,
      'national jurisdiction count mismatch');
    var provinces = new Set();
    var breakEvenRanks = new Set();
    var costTierCounts = { component_stack: 0, industry_aggregate_proxy: 0, donor_fallback: 0 };
    var rateCount = 0;
    var fallbackCount = 0;
    national.jurisdictions.forEach(function (row) {
      requireTrue(row && typeof row.province === 'string' && !provinces.has(row.province),
        'national jurisdiction is duplicated or missing');
      provinces.add(row.province);
      requireTrue(typeof row.province_name === 'string' && row.province_name.length > 0,
        'national jurisdiction ' + row.province + ' is missing its name');
      requireTrue(Number.isFinite(row.volume_share_observed) && Number.isFinite(row.volume_share_119m),
        'national jurisdiction ' + row.province + ' is missing its volume shares');
      ['donor_flat', 'stumpage_scaled'].forEach(function (scenario) {
        var values = row[scenario];
        requireTrue(values && Number.isFinite(values.low_cad_m3) &&
          Number.isFinite(values.base_cad_m3) && Number.isFinite(values.high_cad_m3),
          'national jurisdiction ' + row.province + ' is missing ' + scenario);
        requireTrue(values.low_cad_m3 <= values.base_cad_m3 && values.base_cad_m3 <= values.high_cad_m3,
          'national jurisdiction ' + row.province + ' is unordered for ' + scenario);
        requireTrue(typeof values.price_tier === 'string' && typeof values.cost_tier === 'string',
          'national jurisdiction ' + row.province + ' is missing tier labels');
      });
      requireTrue(row.cost_tier === row.donor_flat.cost_tier,
        'national jurisdiction ' + row.province + ' cost tier diverges from the base margin');
      requireTrue(costTierCounts[row.cost_tier] !== undefined,
        'national jurisdiction ' + row.province + ' has an unknown cost tier');
      costTierCounts[row.cost_tier] += 1;
      var costSource = row.cost_source || {};
      requireTrue(typeof costSource.title === 'string' && costSource.title.length > 0 &&
        typeof costSource.year === 'string' && costSource.year.length > 0,
        'national jurisdiction ' + row.province + ' is missing its cost source/year');
      if (row.cost_tier === 'industry_aggregate_proxy') {
        requireTrue(row.status_label === 'provisional aggregate',
          'aggregate-proxy jurisdiction ' + row.province + ' must be labelled provisional aggregate');
        requireTrue(costSource.source_key === 'statcan_16100114' && costSource.year === '2024',
          'aggregate-proxy jurisdiction ' + row.province + ' is missing the StatCan source/year');
        requireTrue(costSource.includes_overhead === true &&
          costSource.not_logging_haul_breakdown === true && costSource.is_direct === false,
          'aggregate-proxy jurisdiction ' + row.province + ' must not claim direct logging/haul cost');
        requireTrue(typeof costSource.caveat === 'string' &&
          costSource.caveat.toLowerCase().indexOf('not a logging-only') !== -1,
          'aggregate-proxy caveat is missing for ' + row.province);
        requireTrue(row.total_cost_low_cad_m3 === row.total_cost_base_cad_m3 &&
          row.total_cost_base_cad_m3 === row.total_cost_high_cad_m3,
          'aggregate-proxy jurisdiction ' + row.province + ' must remain a point proxy');
      } else if (row.cost_tier === 'donor_fallback') {
        requireTrue(costSource.fallback_used === true &&
          costSource.source_key === 'national_economics_v2_2',
          'donor-fallback jurisdiction ' + row.province + ' is mislabelled');
        requireTrue(Array.isArray(row.cost_components) && row.cost_components.length === 1 &&
          row.cost_components[0].component === 'total_cost_fallback',
          'donor-fallback jurisdiction ' + row.province + ' must keep its explicit total fallback');
      } else {
        requireTrue(Array.isArray(row.cost_components) && row.cost_components.length >= 3,
          'component-stack jurisdiction ' + row.province + ' is missing cost components');
      }
      requireTrue(row.price_source && typeof row.price_source.is_direct === 'boolean' &&
        typeof row.price_source.title === 'string',
        'national jurisdiction ' + row.province + ' is missing its price source');
      requireTrue(row.price_source.is_direct === (row.price_tier === 'reported_average'),
        'national jurisdiction ' + row.province + ' price-source direct flag mismatch');
      requireTrue(typeof row.donor_only === 'boolean' && row.ranked === false,
        'national jurisdiction ' + row.province + ' must not be ranked');
      requireTrue(Number.isFinite(row.break_even_cad_m3) && row.break_even_cad_m3 > 0 &&
        Number.isFinite(row.donor_margin) && Number.isFinite(row.scaled_margin) &&
        Number.isFinite(row.donor_gap) && Number.isFinite(row.scaled_gap),
        'national jurisdiction ' + row.province + ' is missing its break-even values');
      requireTrue(Math.abs(row.break_even_cad_m3 - row.total_cost_base_cad_m3) < 1e-4,
        'national jurisdiction ' + row.province + ' break-even diverges from total cost');
      requireTrue(Math.abs(row.donor_margin - row.donor_flat.base_cad_m3) < 1e-4 &&
        Math.abs(row.scaled_margin - row.stumpage_scaled.base_cad_m3) < 1e-4,
        'national jurisdiction ' + row.province + ' break-even margin diverges from the ledger');
      requireTrue(Math.abs(row.donor_gap + row.donor_margin) < 1e-4 &&
        Math.abs(row.scaled_gap + row.scaled_margin) < 1e-4,
        'national jurisdiction ' + row.province + ' break-even gap is not the negated margin');
      requireTrue(['positive_margin', 'negative_margin', 'price_limited', 'cost_limited']
        .indexOf(row.classification) !== -1,
        'national jurisdiction ' + row.province + ' has an unknown break-even classification');
      requireTrue(Number.isInteger(row.price_sensitivity_rank) &&
        row.price_sensitivity_rank >= 1 && row.price_sensitivity_rank <= 13,
        'national jurisdiction ' + row.province + ' has an invalid price-sensitivity rank');
      breakEvenRanks.add(row.price_sensitivity_rank);
      var stumpage = row.stumpage_reference || {};
      requireTrue(typeof stumpage.has_rate === 'boolean' && stumpage.is_delivered_price === false,
        'national jurisdiction ' + row.province + ' stumpage reference is invalid');
      if (stumpage.has_rate) {
        rateCount += 1;
      } else {
        fallbackCount += 1;
        requireTrue(stumpage.fallback_donor === 'BC',
          'national jurisdiction ' + row.province + ' fallback donor must be BC');
      }
    });
    requireTrue(costTierCounts.component_stack === 2 &&
      costTierCounts.industry_aggregate_proxy === 10 && costTierCounts.donor_fallback === 1,
      'national cost tier counts must be 2/10/1');
    requireTrue(rateCount === 8 && fallbackCount === 5,
      'national stumpage reference counts must be 8 rates and 5 explicit fallbacks');
    requireTrue(breakEvenRanks.size === 13,
      'break-even price-sensitivity ranks must cover 13 provinces');

    requireTrue(manifest && manifest.schema_version === NATIONAL_MANIFEST_SCHEMA,
      'national manifest schema mismatch');
    requireTrue(manifest.validation && manifest.validation.ok === true &&
      manifest.validation.default_view === 'evidence_coverage' &&
      manifest.validation.not_decision_grade === true &&
      manifest.validation.ranking_performed === false,
      'national manifest validation labels mismatch');
    requireTrue(Math.abs(manifest.validation.direct_reported_price_share - 0.33601842) < 1e-8 &&
      Math.abs(manifest.validation.industry_aggregate_proxy_share - 0.45522715) < 1e-8,
      'national manifest coverage shares mismatch');
    requireTrue(Array.isArray(manifest.generated) && manifest.generated.length === 1 &&
      manifest.generated[0].path === 'economics/national.json' &&
      typeof manifest.generated[0].sha256 === 'string' &&
      manifest.generated[0].sha256.length === 64,
      'national manifest payload hash is missing');
    requireTrue(Array.isArray(manifest.sources) && manifest.sources.length >= 12,
      'national manifest source hashes are missing');
    manifest.sources.forEach(function (source) {
      requireTrue(source && typeof source.path === 'string' &&
        typeof source.sha256 === 'string' && source.sha256.length === 64 &&
        Number.isFinite(source.bytes), 'national manifest source hash is invalid');
    });
  }

  function nationalTierMeta(id) {
    return NATIONAL_TIER_BY_ID[id] || {
      id: id,
      label: String(id).replace(/_/g, ' '),
      color: '#9d8b6c'
    };
  }

  function nationalTierBadge(id, suffix) {
    var meta = nationalTierMeta(id);
    return '<span class="badge badge--national-tier badge--national-' +
      esc(String(id).replace(/_/g, '-')) + '">' + esc(meta.label) +
      (suffix ? ' · ' + esc(suffix) : '') + '</span>';
  }

  function nationalSigned(value, digits) {
    var text = fmt(value, digits);
    return value > 0 ? '+' + text : text;
  }

  function nationalBreakevenBadge(classification) {
    var id = String(classification || 'unclassified');
    return '<span class="national-breakeven-badge national-breakeven-badge--' +
      esc(id.replace(/_/g, '-')) + '">' + esc(id.replace(/_/g, ' ')) + '</span>';
  }

  function nationalBreakevenRow(row) {
    return '<div class="national-breakeven" aria-label="' + esc(row.province) + ' break-even diagnostic">' +
      '<div class="national-breakeven-head">' +
        '<span class="national-breakeven-title">Break-even</span>' +
        '<span class="national-breakeven-value">' + fmt(row.break_even_cad_m3, 2) +
          ' <span>CAD/m³</span></span>' +
        nationalBreakevenBadge(row.classification) +
      '</div>' +
      '<dl class="national-breakeven-pairs">' +
        '<div><dt>Donor gap / margin</dt><dd title="gap = break-even − price; margin = price − break-even">' +
          nationalSigned(row.donor_gap, 2) + ' / ' + nationalSigned(row.donor_margin, 2) +
          ' <span>CAD/m³</span></dd></div>' +
        '<div><dt>Scaled gap / margin</dt><dd title="gap = break-even − price; margin = price − break-even">' +
          nationalSigned(row.scaled_gap, 2) + ' / ' + nationalSigned(row.scaled_margin, 2) +
          ' <span>CAD/m³</span></dd></div>' +
      '</dl>' +
      '<p class="national-breakeven-caveat">Modeled cost, not observed; donor price is a donor/flat proxy, not an observed provincial price.</p>' +
    '</div>';
  }

  function nationalRange(values) {
    return fmt(values.low_cad_m3, 2) + ' – ' + fmt(values.high_cad_m3, 2);
  }

  function nationalSourceName(source) {
    var title = source && (source.title || source.source_key);
    return title ? esc(title) : 'source not asserted';
  }

  function nationalSourceLink(source) {
    var title = nationalSourceName(source);
    if (source && source.source_url && /^https?:\/\//i.test(source.source_url)) {
      return '<a class="national-source-link" href="' + esc(source.source_url) +
        '" target="_blank" rel="noopener noreferrer">' + title + '</a>';
    }
    return title;
  }

  function nationalCostTierBadge(row) {
    if (row.cost_tier !== 'industry_aggregate_proxy') {
      return nationalTierBadge(row.cost_tier);
    }
    return '<span class="badge badge--national-tier badge--national-industry-aggregate-proxy">' +
      'industry aggregate proxy</span>';
  }

  function nationalStatusLabel(row) {
    if (row.cost_tier === 'donor_fallback') return 'donor';
    return row.status_label;
  }

  function nationalStatusBadge(row) {
    var kind = row.cost_tier === 'industry_aggregate_proxy'
      ? 'aggregate'
      : (row.cost_tier === 'donor_fallback' ? 'donor' : 'partial');
    return '<span class="national-status-badge national-status-badge--' + kind + '">' +
      esc(nationalStatusLabel(row)) + '</span>' +
      (row.total_margin_119m.donor_flat.zero_volume
        ? '<span class="national-cell-note">zero volume</span>'
        : '');
  }

  function nationalHeadlineCard(label, totals, role, note) {
    return '<article class="national-headline-card national-headline-card--' + role + '">' +
      '<span class="national-headline-label">' + esc(label) + '</span>' +
      '<span class="national-headline-number"><strong>' +
        nationalSigned(totals.national_total_base_m_cad, 2) + '</strong><span>M CAD</span></span>' +
      '<span class="national-headline-range mono">low ' +
        nationalSigned(totals.national_total_low_m_cad, 2) + ' · high ' +
        nationalSigned(totals.national_total_high_m_cad, 2) + '</span>' +
      '<span class="national-headline-note">' + esc(note) + '</span>' +
    '</article>';
  }

  function renderNationalHeadline() {
    var totals = state.national.national_margin_totals.scenarios;
    $('national-headline').innerHTML =
      nationalHeadlineCard('Base · donor_flat', totals.donor_flat, 'base',
        'Primary modeled case · 119 Mm³ allocation') +
      nationalHeadlineCard('Sensitivity · stumpage_scaled', totals.stumpage_scaled, 'sensitivity',
        'Method sensitivity · not observed');
  }

  function nationalEvidenceLine(label, segments, tailNote) {
    var bar = segments.map(function (segment) {
      return '<span class="national-evidence-segment" style="width:' + (segment.share * 100) +
        '%;background:' + segment.color + '" title="' +
        esc(segment.label + ' ' + fmtPct(segment.share, 1)) + '"></span>';
    }).join('');
    var values = segments.map(function (segment) {
      return esc(segment.label) + ' ' + fmtPct(segment.share, 1);
    }).join(' · ');
    return '<div class="national-evidence-line">' +
      '<span class="national-evidence-label">' + esc(label) + '</span>' +
      '<span class="national-evidence-meter" role="img" aria-label="' +
        esc(label + ' evidence shares') + '">' + bar + '</span>' +
      '<span class="national-evidence-values">' + values +
        (tailNote ? ' · ' + esc(tailNote) : '') + '</span>' +
    '</div>';
  }

  function renderNationalEvidenceStrip() {
    var coverage = state.national.evidence_coverage;
    var price = coverage.volume_weighted;
    var cost = coverage.cost_evidence.volume_weighted;
    $('national-evidence-strip').innerHTML =
      '<div class="national-evidence-strip-head">' +
        '<span>Volume-weighted evidence</span>' +
        '<span>' + fmt(coverage.cell_count, 0) + ' price cells · ' +
          fmt(coverage.jurisdiction_count, 0) + ' cost-basis cells</span>' +
      '</div>' +
      nationalEvidenceLine('Price', [
        { label: 'direct', share: price.direct_reported.share, color: '#2c5746' },
        { label: 'donor', share: price.donor.share, color: '#a94f31' }
      ], '') +
      nationalEvidenceLine('Cost', [
        { label: 'component', share: cost.component_stack.share, color: '#2c5746' },
        { label: 'aggregate', share: cost.industry_aggregate_proxy.share, color: '#b46f2b' }
      ], 'donor fallback · NU only');
  }

  function renderNationalTable() {
    var national = state.national;
    var header =
      '<caption>13 jurisdictions · model_estimate · observed=false · policy_grade=false · no margin ranking · ' +
        'aggregate-proxy rows are provisional aggregate, not direct cost evidence</caption>' +
      '<thead><tr>' +
        '<th>Province</th>' +
        '<th class="num">Base total<br><span class="national-th-sub">M CAD · donor_flat</span></th>' +
        '<th class="num">Sensitivity total<br><span class="national-th-sub">M CAD · stumpage_scaled</span></th>' +
        '<th>Price tier</th>' +
        '<th>Cost tier</th>' +
        '<th>Status</th>' +
      '</tr></thead>';
    var rows = national.jurisdictions.map(function (row) {
      var baseTotal = row.total_margin_119m.donor_flat;
      var sensitivityTotal = row.total_margin_119m.stumpage_scaled;
      return '<tr class="national-province-row' +
        (row.cost_tier === 'industry_aggregate_proxy' ? ' national-province-row--aggregate' : '') + '">' +
        '<td class="national-jurisdiction-cell"><strong>' + esc(row.province) + '</strong>' +
          '<span>' + esc(row.province_name) + '</span></td>' +
        '<td class="num national-total-margin-cell national-base-total-cell' +
          (baseTotal.total_base_m_cad < 0 ? ' is-negative-value' : '') + '" data-label="Base total · M CAD">' +
          nationalSigned(baseTotal.total_base_m_cad, 2) + '</td>' +
        '<td class="num national-total-margin-cell national-sensitivity-total-cell' +
          (sensitivityTotal.total_base_m_cad < 0 ? ' is-negative-value' : '') + '" data-label="Sensitivity total · M CAD">' +
          nationalSigned(sensitivityTotal.total_base_m_cad, 2) + '</td>' +
        '<td class="national-price-tier-cell">' + nationalTierBadge(row.price_tier) + '</td>' +
        '<td class="national-cost-tier-cell">' + nationalCostTierBadge(row) + '</td>' +
        '<td class="national-status-cell" data-label="Status">' + nationalStatusBadge(row) + '</td>' +
      '</tr>';
    }).join('');
    $('national-table').innerHTML = header + '<tbody>' + rows + '</tbody>';
  }

  function nationalCostDetail(row) {
    var source = row.cost_source;
    if (row.cost_tier === 'industry_aggregate_proxy') {
      return '<p><strong>Provisional aggregate cost:</strong> ' + fmt(row.total_cost_base_cad_m3, 2) +
        ' CAD/m³ · point estimate, no published range.</p>' +
        '<p class="national-detail-line">Source: ' + nationalSourceLink(source) +
          ' <span class="mono">(' + esc(source.source_key) + ' · ' + esc(source.year) + ')</span></p>' +
        '<p class="national-detail-line">StatCan status: <span class="mono">' +
          esc(source.statcan_status || 'not asserted') + '</span></p>' +
        '<p class="method-note">' + esc(source.caveat) + '</p>';
    }
    if (row.cost_tier === 'donor_fallback') {
      return '<p><strong>Donor total fallback:</strong> ' + fmt(row.total_cost_base_cad_m3, 2) +
        ' CAD/m³ from ' + esc(source.title) + '.</p>' +
        '<p class="method-note">' + esc(source.caveat) + '</p>';
    }
    var components = row.cost_components.map(function (component) {
      return '<li class="national-component-row">' +
        '<span class="national-component-name">' + esc(component.component) + '</span>' +
        nationalTierBadge(component.tier) +
        '<span class="national-component-source">' + fmt(component.base_cad_m3, 2) + ' CAD/m³ · ' +
          esc(component.source_year) + ' · ' + esc(component.source) + '</span>' +
      '</li>';
    }).join('');
    return '<p><strong>Component stack:</strong> ' + fmt(row.total_cost_low_cad_m3, 2) + ' – ' +
      fmt(row.total_cost_high_cad_m3, 2) + ' CAD/m³ · base ' + fmt(row.total_cost_base_cad_m3, 2) + '.</p>' +
      '<ul class="national-component-list">' + components + '</ul>' +
      '<p class="method-note">' + esc(source.caveat) + '</p>';
  }

  function nationalStumpageDetail(row) {
    var stumpage = row.stumpage_reference;
    if (!stumpage.has_rate) {
      return '<p><strong>No provincial stumpage/dues series materialised.</strong> ' +
        'The ' + esc(stumpage.fallback_donor) + ' fallback donor applies; no numeric rate is asserted.</p>' +
        '<p class="method-note">' + esc(stumpage.notes) + '</p>';
    }
    return '<p><strong>' + fmt(stumpage.rate_base_cad_m3, 2) + ' CAD/m³</strong> base · ' +
      esc(stumpage.year) + ' · ' + esc(stumpage.rate_type.replace(/_/g, ' ')) + '</p>' +
      '<p class="national-detail-line">Source: ' + nationalSourceLink(stumpage) +
        ' <span class="mono">(' + esc(stumpage.source_key) + ')</span></p>' +
      '<p class="method-note">Stumpage/dues are charges on standing timber, not delivered log prices. ' +
        esc(stumpage.notes) + '</p>';
  }

  function renderNationalDrilldown() {
    var national = state.national;
    var cards = national.jurisdictions.map(function (row) {
      return '<details class="national-province-card' +
        (row.cost_tier === 'industry_aggregate_proxy' ? ' national-province-card--donor' : '') +
        '" name="national-province-detail" data-province="' + esc(row.province) + '">' +
        '<summary>' +
          '<span class="national-province-code">' + esc(row.province) + '</span>' +
          '<span class="national-province-name">' + esc(row.province_name) + '</span>' +
          '<span class="national-province-flags">' +
            nationalTierBadge(row.price_tier) +
            nationalTierBadge(row.cost_tier) +
          '</span>' +
          nationalStatusBadge(row) +
        '</summary>' +
        '<div class="national-detail-grid">' +
          '<section class="national-detail-section" aria-label="' + esc(row.province) + ' evidence tiers and sources">' +
            '<h4>Source and cost tier</h4>' +
            '<p class="national-detail-line">Price source: ' + nationalSourceLink(row.price_source) +
              ' <span class="mono">(' + esc(row.price_source.publication_date || 'date not asserted') + ')</span></p>' +
            '<p class="national-detail-line">Price tier: ' + nationalTierBadge(row.price_tier) +
              ' · Cost tier: ' + nationalTierBadge(row.cost_tier) + '</p>' +
            '<p class="national-detail-line">Public StatCan source: ' +
              (row.cost_tier === 'industry_aggregate_proxy'
                ? nationalSourceLink(row.cost_source) + ' <span class="mono">(' + esc(row.cost_source.year) + ')</span>'
                : '<span class="mono">not applicable</span>') + '</p>' +
          '</section>' +
          '<section class="national-detail-section" aria-label="' + esc(row.province) + ' cost basis">' +
            '<h4>Cost basis</h4>' + nationalCostDetail(row) +
          '</section>' +
          '<section class="national-detail-section" aria-label="' + esc(row.province) + ' stumpage or dues reference">' +
            '<h4>Provincial stumpage / dues reference</h4>' + nationalStumpageDetail(row) +
          '</section>' +
          '<section class="national-detail-section" aria-label="' + esc(row.province) + ' margins">' +
            '<h4>Margins</h4>' +
            '<dl class="national-margin-list">' +
              '<div><dt>Base · donor_flat</dt><dd>' + fmt(row.donor_flat.base_cad_m3, 2) + ' <span>CAD/m³</span></dd><dd class="mono">' + nationalRange(row.donor_flat) + '</dd></div>' +
              '<div><dt>Sensitivity · stumpage_scaled</dt><dd>' + fmt(row.stumpage_scaled.base_cad_m3, 2) + ' <span>CAD/m³</span></dd><dd class="mono">' + nationalRange(row.stumpage_scaled) + '</dd></div>' +
              '<div><dt>Total · donor_flat</dt><dd>' + nationalSigned(row.total_margin_119m.donor_flat.total_base_m_cad, 2) + ' <span>M CAD</span></dd><dd class="mono">low ' + nationalSigned(row.total_margin_119m.donor_flat.total_low_m_cad, 2) + ' · high ' + nationalSigned(row.total_margin_119m.donor_flat.total_high_m_cad, 2) + '</dd></div>' +
              '<div><dt>Total · stumpage_scaled</dt><dd>' + nationalSigned(row.total_margin_119m.stumpage_scaled.total_base_m_cad, 2) + ' <span>M CAD</span></dd><dd class="mono">low ' + nationalSigned(row.total_margin_119m.stumpage_scaled.total_low_m_cad, 2) + ' · high ' + nationalSigned(row.total_margin_119m.stumpage_scaled.total_high_m_cad, 2) + '</dd></div>' +
            '</dl>' +
            nationalBreakevenRow(row) +
            '<p class="method-note">No margin ranking. Aggregate-proxy rows are provisional aggregate evidence, not comparable provincial results.</p>' +
          '</section>' +
        '</div>' +
      '</details>';
    }).join('');
    $('national-drilldown').innerHTML = cards;
  }

  function nationalNetValueCell(row, value) {
    if (!row.feasible) {
      return '<span class="national-net-value-blank">blank</span>';
    }
    return '<span class="' + (value < 0 ? 'is-negative-value' : '') + '">' +
      nationalSigned(value, 2) + '</span>';
  }

  function renderNationalNetValueTable() {
    var netValue = state.national.forest_lp_net_value_sensitivity;
    var documented = netValue.rows.filter(function (row) {
      return row.cap_case === 'documented_ceiling';
    });
    var header =
      '<caption>Forest LP v1 allocation joined to national margin totals · model_estimate_not_policy · ' +
        'observed=false · policy_grade=false · lp_objective=not_used · no LP/OSeCAN input · ' +
        '100/119/150 Mm³ are alternative screening cases, not additive</caption>' +
      '<thead><tr>' +
        '<th>Allocation</th>' +
        '<th class="num">Base low<br><span class="national-th-sub">M CAD</span></th>' +
        '<th class="num">Base<br><span class="national-th-sub">M CAD</span></th>' +
        '<th class="num">Base high<br><span class="national-th-sub">M CAD</span></th>' +
        '<th class="num">Sensitivity low<br><span class="national-th-sub">M CAD</span></th>' +
        '<th class="num">Sensitivity<br><span class="national-th-sub">M CAD</span></th>' +
        '<th class="num">Sensitivity high<br><span class="national-th-sub">M CAD</span></th>' +
        '<th>Status / note</th>' +
      '</tr></thead>';
    var rows = ['100m', '119m', '150m'].map(function (allocationCase) {
      var base = documented.filter(function (row) {
        return row.allocation_case === allocationCase && row.scenario === 'donor_flat';
      })[0];
      var sensitivity = documented.filter(function (row) {
        return row.allocation_case === allocationCase && row.scenario === 'stumpage_scaled';
      })[0];
      if (!base || !sensitivity) {
        throw new Error('documented-ceiling net-value row is missing for ' + allocationCase);
      }
      return '<tr class="national-net-value-row" data-allocation-case="' + esc(allocationCase) + '">' +
        '<td class="national-net-value-allocation-cell"><strong>' + esc(base.allocation_label) + '</strong>' +
          '<span class="national-cell-note">' + fmt(base.allocation_target_m3 / 1e6, 0) + ' Mm³ target</span></td>' +
        '<td class="num national-net-value-num-cell' + (base.net_value_low_m_cad < 0 ? ' is-negative-value' : '') + '" data-label="Base low">' + nationalNetValueCell(base, base.net_value_low_m_cad) + '</td>' +
        '<td class="num national-net-value-num-cell' + (base.net_value_base_m_cad < 0 ? ' is-negative-value' : '') + '" data-label="Base">' + nationalNetValueCell(base, base.net_value_base_m_cad) + '</td>' +
        '<td class="num national-net-value-num-cell' + (base.net_value_high_m_cad < 0 ? ' is-negative-value' : '') + '" data-label="Base high">' + nationalNetValueCell(base, base.net_value_high_m_cad) + '</td>' +
        '<td class="num national-net-value-num-cell' + (sensitivity.net_value_low_m_cad < 0 ? ' is-negative-value' : '') + '" data-label="Sensitivity low">' + nationalNetValueCell(sensitivity, sensitivity.net_value_low_m_cad) + '</td>' +
        '<td class="num national-net-value-num-cell' + (sensitivity.net_value_base_m_cad < 0 ? ' is-negative-value' : '') + '" data-label="Sensitivity">' + nationalNetValueCell(sensitivity, sensitivity.net_value_base_m_cad) + '</td>' +
        '<td class="num national-net-value-num-cell' + (sensitivity.net_value_high_m_cad < 0 ? ' is-negative-value' : '') + '" data-label="Sensitivity high">' + nationalNetValueCell(sensitivity, sensitivity.net_value_high_m_cad) + '</td>' +
        '<td class="national-net-value-status" data-label="Status / note">' +
          '<span class="badge badge--national-reported-average">' + esc(base.case_status) + '</span>' +
          '<span class="national-cell-note">' + fmt(base.negative_province_count, 0) + ' negative base · ' +
            fmt(sensitivity.negative_province_count, 0) + ' sensitivity</span>' +
          (allocationCase === '150m'
            ? '<span class="national-cell-note national-net-value-case-note">documented ceiling</span>'
            : '<span class="national-cell-note national-net-value-case-note">screening case</span>') +
        '</td>' +
      '</tr>';
    }).join('');
    $('national-net-value-table').innerHTML = header + '<tbody>' + rows + '</tbody>';
  }

  function renderNationalAllocationSensitivity() {
    var allocation = state.national.forest_lp_net_value_sensitivity.economic_allocation_sensitivity;
    var rows = allocation.rows.map(function (row) {
      return '<tr class="national-allocation-row" data-level="' + esc(row.level) +
          '" data-scenario="' + esc(row.scenario) + '">' +
        '<td class="national-allocation-case"><strong>' + esc(row.level_label) + '</strong>' +
          '<span class="national-cell-note">documented ceiling</span></td>' +
        '<td class="national-allocation-scenario"><span class="badge badge--national-tier badge--national-' +
          (row.scenario === 'donor_flat' ? 'donor-proxy' : 'stumpage-scaled-proxy') + '">' +
          esc(row.scenario_label) + '</span></td>' +
        '<td class="num national-allocation-num" data-label="Baseline M CAD">' +
          '<span class="' + (row.baseline_m_cad < 0 ? 'is-negative-value' : '') + '">' +
          nationalSigned(row.baseline_m_cad, 2) + '</span></td>' +
        '<td class="num national-allocation-num" data-label="Optimized M CAD">' +
          '<span class="' + (row.optimized_m_cad < 0 ? 'is-negative-value' : '') + '">' +
          nationalSigned(row.optimized_m_cad, 2) + '</span></td>' +
        '<td class="num national-allocation-num" data-label="Delta M CAD">' +
          '<span class="' + (row.delta_m_cad < 0 ? 'is-negative-value' : '') + '">' +
          nationalSigned(row.delta_m_cad, 2) + '</span></td>' +
      '</tr>';
    }).join('');
    $('national-allocation-table').innerHTML =
      '<caption>Economic allocation LP sensitivity · documented ceilings · model_estimate · ' +
        'lp_objective=net_value_sensitivity · canonical_changed=false · ' +
        'delta = optimized − canonical least-deviation baseline · no LP/OSeCAN input</caption>' +
      '<thead><tr>' +
        '<th>Case</th>' +
        '<th>Scenario</th>' +
        '<th class="num">Baseline<br><span class="national-th-sub">M CAD</span></th>' +
        '<th class="num">Optimized<br><span class="national-th-sub">M CAD</span></th>' +
        '<th class="num">Delta<br><span class="national-th-sub">M CAD</span></th>' +
      '</tr></thead><tbody>' + rows + '</tbody>';

    $('national-allocation-footnote').innerHTML =
      '<strong>Model estimate only.</strong> Delta = optimized − canonical baseline. ' +
      esc(allocation.donor_price_caveat) +
      ' <span class="mono">lp_objective=net_value_sensitivity · canonical_changed=false · ' +
      'no LP/OSeCAN input</span>';

    var shiftRows = allocation.province_shifts.map(function (row) {
      var donor = row.scenarios.donor_flat;
      var scaled = row.scenarios.stumpage_scaled;
      return '<tr class="national-allocation-shift-row">' +
        '<td class="national-shift-province"><strong>' + esc(row.province) + '</strong>' +
          '<span>' + esc(row.province_name) + '</span></td>' +
        '<td class="num" data-label="Baseline Mm³">' + fmt(row.baseline_m3 / 1e6, 3) + '</td>' +
        '<td class="num" data-label="donor_flat optimized Mm³">' + fmt(donor.optimized_m3 / 1e6, 3) + '</td>' +
        '<td class="num" data-label="donor_flat delta Mm³">' +
          '<span class="' + (donor.delta_m3 < 0 ? 'is-negative-value' : '') + '">' +
          nationalSigned(donor.delta_m3 / 1e6, 3) + '</span></td>' +
        '<td class="num" data-label="stumpage_scaled optimized Mm³">' + fmt(scaled.optimized_m3 / 1e6, 3) + '</td>' +
        '<td class="num" data-label="stumpage_scaled delta Mm³">' +
          '<span class="' + (scaled.delta_m3 < 0 ? 'is-negative-value' : '') + '">' +
          nationalSigned(scaled.delta_m3 / 1e6, 3) + '</span></td>' +
      '</tr>';
    }).join('');
    $('national-allocation-shift-table').innerHTML =
      '<caption>Province allocation shifts · 119 Mm³ documented ceiling · ' +
        'baseline = canonical least-deviation allocation · optimized = net-value LP · Mm³</caption>' +
      '<thead><tr>' +
        '<th>Province</th>' +
        '<th class="num">Baseline<br><span class="national-th-sub">Mm³</span></th>' +
        '<th class="num">donor_flat opt.<br><span class="national-th-sub">Mm³</span></th>' +
        '<th class="num">donor Δ<br><span class="national-th-sub">Mm³</span></th>' +
        '<th class="num">stumpage_scaled opt.<br><span class="national-th-sub">Mm³</span></th>' +
        '<th class="num">scaled Δ<br><span class="national-th-sub">Mm³</span></th>' +
      '</tr></thead><tbody>' + shiftRows + '</tbody>';
  }

  function renderNationalCaveat() {
    var coverage = state.national.evidence_coverage;
    $('national-caveat').innerHTML =
      '<strong>Not decision-grade.</strong> ' +
      fmt(coverage.aggregate_proxy_count, 0) + ' of ' + fmt(coverage.jurisdiction_count, 0) +
      ' jurisdictions use a provisional StatCan industry aggregate cost; BC is the only direct/reported price. ' +
      'Totals use the 119 Mm³ allocation and remain model estimates, not observed and not policy grade. ' +
      'No province is ranked and nothing here is a combined national net value.' +
      '<span class="national-caveat-labels mono">observed=false · policy_grade=false · no margin ranking</span>';
  }

  function renderNationalDownloads() {
    var national = state.national;
    var manifest = state.nationalManifest;
    var payload = manifest.generated[0];
    var json = national.download.json;
    var manifestRef = national.download.manifest;
    $('national-downloads').innerHTML =
      '<a class="economics-download" href="' + esc(DATA_ROOT + json.path) + '" download>' +
        '<span class="economics-download-label">' + esc(json.label) + '</span>' +
        '<span class="economics-download-meta">' + fmt(payload.bytes, 0) + ' bytes · static JSON · ' +
          fmt(national.coverage.jurisdiction_rows, 0) + ' jurisdictions</span>' +
        '<span class="economics-download-hash mono">sha256 ' + esc(String(payload.sha256).slice(0, 16)) + '…</span>' +
      '</a>' +
      '<a class="economics-download" href="' + esc(DATA_ROOT + manifestRef.path) + '" download>' +
        '<span class="economics-download-label">' + esc(manifestRef.label) + '</span>' +
        '<span class="economics-download-meta">payload hash · ' + fmt(manifest.sources.length, 0) + ' source hashes · validation</span>' +
        '<span class="economics-download-hash mono">' + esc(manifest.schema_version) + '</span>' +
      '</a>';
  }

  function renderNationalMethods() {
    var national = state.national;
    var sources = national.source_files || [];
    var summarySource = '';
    var costSource = '';
    var statcanSource = '';
    var stumpageSource = '';
    var totalSource = '';
    sources.forEach(function (source) {
      if (/national_margin_summary\.csv$/.test(source.path)) summarySource = source.path;
      if (/national_cost_inputs\.csv$/.test(source.path)) costSource = source.path;
      if (/provincial_logging_cost_proxy\.csv$/.test(source.path)) statcanSource = source.path;
      if (/provincial_stumpage_references\.csv$/.test(source.path)) stumpageSource = source.path;
      if (/province_margin_totals\.csv$/.test(source.path)) totalSource = source.path;
    });
    $('national-source-note').innerHTML = 'Margins: <span class="mono">' +
      esc(summarySource || 'national_margin_summary.csv') + '</span> · cost: <span class="mono">' +
      esc(costSource || 'national_cost_inputs.csv') + '</span> · StatCan proxy: <span class="mono">' +
      esc(statcanSource || 'provincial_logging_cost_proxy.csv') + '</span> · stumpage: <span class="mono">' +
      esc(stumpageSource || 'provincial_stumpage_references.csv') + '</span> · totals: <span class="mono">' +
      esc(totalSource || 'national_margin_totals/province_margin_totals.csv') + '</span>.';
    $('national-generated').textContent = 'National v' + (national.artifact_version || '2.3.0') +
      ' · 13 jurisdictions · 65 price cells · 13 cost-basis cells · base donor_flat · sensitivity stumpage_scaled · ' +
      'not Forest LP/OSeCAN input · generated ' +
      fmtDate(national.generated_utc) + ' · schema ' + national.schema_version;
    renderNationalDownloads();
  }

  function renderNational() {
    if (!state.national) return;
    renderNationalHeadline();
    renderNationalEvidenceStrip();
    renderNationalTable();
    renderNationalDrilldown();
    renderNationalNetValueTable();
    renderNationalAllocationSensitivity();
    renderNationalCaveat();
    renderNationalMethods();
    $('national-loading').hidden = true;
    $('national-content').hidden = false;
  }

  /* ---------------- Inputs ---------------- */

  function renderInputsStatic() {
    if (!state.core) return;
    var core = state.core;
    var supply = core.supply;
    var harvest = core.harvest;
    var landbase = core.landbase;

    $('inputs-summary').innerHTML =
      metricCard('Scenarios / outputs', core.scenarios.scenarios.length + ' / ' + core.manifest.output_count, 'records', core.scenarios.scenarios.length + ' scenario contracts · ' + core.manifest.output_count + ' columnar outputs', true) +
      metricCard('Harvest template', fmt(harvest.template.rows, 0), 'rows', harvest.template.provinces.length + ' provinces · 50 years', false) +
      metricCard('Supply tier sum', fmt(supply.tier_sum_pj, 2), 'PJ fuel', 'terminal upper bound · reconciles', false) +
      metricCard('Operable proxy', fmt(core.operable.national.operable_proxy_ha / 1e6, 1), 'Mha', 'screening landbase — not legal THLB', false);

    var caveats = harvest.caveats || [];
    $('harvest-caveats').innerHTML = caveats.length
      ? '<ul>' + caveats.map(function (c) { return '<li>' + esc(c) + '</li>'; }).join('') + '</ul>'
      : '';

    var tierSum = Number(supply.tier_sum_pj);
    $('input-tier-bar').innerHTML = supply.tiers.map(function (tier) {
      var width = (Number(tier.incremental_cap_pj) / tierSum) * 100;
      return '<div class="tier-seg" style="width:' + width + '%;background:' + TIER_COLORS[tier.tier] + '"><span>' +
        tier.tier + ' · ' + fmt(tier.incremental_cap_pj, 1) + ' PJ</span></div>';
    }).join('');

    $('input-tier-table').innerHTML = '<div class="table-wrap"><table class="data-table">' +
      '<caption>Tier definitions · ' + esc(supply.reconciliation.path) + '</caption>' +
      '<thead><tr><th>Tier</th><th>Technology</th><th class="num">Lower (PJ)</th><th class="num">Upper (PJ)</th><th class="num">Increment (PJ)</th><th class="num">Cost ($/GJ)</th><th>Flag</th></tr></thead><tbody>' +
      supply.tiers.map(function (tier) {
        return '<tr><td>' + tier.tier + '</td><td>' + esc(tier.technology) + '</td>' +
          '<td class="num">' + fmt(tier.lower_pj, 3) + '</td><td class="num">' + fmt(tier.upper_pj, 3) + '</td>' +
          '<td class="num">' + fmt(tier.incremental_cap_pj, 3) + '</td><td class="num">$' + fmt(tier.variable_cost_usd_per_gj, 3) + '</td>' +
          '<td>' + esc(tier.scenario_flag) + '</td></tr>';
      }).join('') +
      '</tbody><tfoot><tr><th colspan="4">Tier sum</th><th class="num">' + fmt(tierSum, 3) + '</th><th colspan="2">terminal upper ' + fmt(supply.tier_terminal_upper_pj, 3) + ' PJ</th></tr></tfoot></table></div>';

    var operable = core.operable;
    $('landbase-status').textContent = operable.status + ' · base thresholds: h ≥ ' + fmt(operable.thresholds.cases.base.height_m, 0) +
      ' m, biomass ≥ ' + fmt(operable.thresholds.cases.base.biomass_mg_ha, 0) + ' Mg/ha, closure ≥ ' +
      fmt(operable.thresholds.cases.base.closure_pct, 0) + '% · ' + operable.by_province.length +
      ' provinces · missing ' + operable.missing_provinces.join(', ');
    $('landbase-caveats').innerHTML = operable.caveats.map(function (c) { return '<li>' + esc(c) + '</li>'; }).join('');

    var maxOperable = Math.max.apply(null, operable.by_province.map(function (row) { return row.operable_proxy_ha || 0; }));
    $('managed-table').innerHTML = '<div class="table-wrap"><table class="data-table">' +
      '<caption>Operable-proxy screening landbase by province · base case · not a legal THLB</caption>' +
      '<thead><tr><th>Province</th><th class="num">Treed (Mha)</th><th class="num">Merchantable (Mha)</th><th class="num">Managed comparison (Mha)</th><th class="num">Operable proxy (Mha)</th><th class="num">Operable share</th><th>Relative operable</th></tr></thead><tbody>' +
      operable.by_province.map(function (row) {
        var share = row.operable_proxy_ha == null || !row.scanfi_forest_ha ? 'missing' : fmtPct(row.operable_proxy_ha / row.scanfi_forest_ha, 1);
        var width = maxOperable > 0 && row.operable_proxy_ha ? (row.operable_proxy_ha / maxOperable) * 100 : 0;
        var operableText = row.operable_proxy_ha == null ? '<span class="badge badge--ink">missing</span>' : fmt(row.operable_proxy_ha / 1e6, 2);
        return '<tr><td>' + esc(row.province) + '</td>' +
          '<td class="num">' + fmt(row.scanfi_forest_ha / 1e6, 2) + '</td>' +
          '<td class="num">' + fmt(row.merchantable_ha / 1e6, 2) + '</td>' +
          '<td class="num">' + (row.managed_proxy_ha == null ? '—' : fmt(row.managed_proxy_ha / 1e6, 2)) + '</td>' +
          '<td class="num">' + operableText + '</td>' +
          '<td class="num">' + share + '</td>' +
          '<td><span class="bar-track"><span class="bar-fill" style="width:' + width + '%"></span></span></td></tr>';
      }).join('') +
      '</tbody></table></div>';

    var basis = supply.supply_basis;
    $('managed-supply-note').textContent = 'Committed physical supply basis: ' + esc(basis.path) + ' · ' +
      'BC zonal total ' + fmt(basis.bc_zonal_total_pj, 3) + ' PJ · log share ' + fmtPct(basis.log_share, 1) +
      ' · gross ' + fmt(basis.gross_odt_per_year, 0) + ' ODT/yr. Note: ' + basis.note;
  }

  function renderInputsCharts() {
    if (!state.core) return;
    renderHarvestChart();
  }

  function renderHarvestChart() {
    var container = $('harvest-chart');
    if (!window.echarts) {
      container.innerHTML = '<div class="empty-state" style="display:grid">ECharts failed to load. Check vendor/echarts.min.js.</div>';
      return;
    }
    var seriesRaw = state.core.harvest.reference_paths.series;
    var definitions = [
      { key: 'observed_2021_2024_m3', label: 'Observed 2021–2024', color: '#d98a2b', dash: 'solid', width: 2.2, dots: true },
      { key: 'base_hold_2024_m3', label: 'Base hold 2024 (119 Mm³)', color: '#17382c', dash: 'solid', width: 2, dots: false },
      { key: 'low_100m_m3', label: 'Low 100 Mm³ (scenario bound)', color: '#4f7d80', dash: 'dashed', width: 1.4, dots: false },
      { key: 'high_150m_m3', label: 'High 150 Mm³ (scenario bound)', color: '#a94f31', dash: 'dashed', width: 1.4, dots: false }
    ];
    if (!state.harvestChart) state.harvestChart = window.echarts.init(container, null, { renderer: 'canvas' });
    state.harvestChart.setOption({
      animationDuration: 450,
      textStyle: { fontFamily: 'IBM Plex Sans, Segoe UI, sans-serif', color: '#435347' },
      grid: { left: 64, right: 24, top: 48, bottom: 38, containLabel: true },
      legend: {
        top: 4,
        textStyle: { fontFamily: 'IBM Plex Mono, monospace', fontSize: 10, color: '#435347' },
        itemWidth: 14,
        itemHeight: 8
      },
      tooltip: {
        trigger: 'axis',
        confine: true,
        backgroundColor: '#0c1f19',
        borderColor: '#d98a2b',
        borderWidth: 1,
        textStyle: { color: '#f3ead7', fontFamily: 'IBM Plex Sans, sans-serif', fontSize: 12 },
        valueFormatter: function (value) { return value == null ? '—' : fmt(value, 0) + ' m³/yr'; }
      },
      xAxis: {
        type: 'category',
        data: state.core.harvest.reference_paths.years,
        boundaryGap: false,
        axisTick: { show: false },
        axisLine: { lineStyle: { color: '#b8a57e' } },
        axisLabel: { fontFamily: 'IBM Plex Mono, monospace', fontSize: 10, color: '#6c786c', interval: 9 }
      },
      yAxis: {
        type: 'value',
        name: 'm³ / year',
        nameTextStyle: { fontFamily: 'IBM Plex Mono, monospace', fontSize: 10, color: '#6c786c' },
        axisLabel: { fontFamily: 'IBM Plex Mono, monospace', fontSize: 10, color: '#6c786c', formatter: function (value) { return fmt(value / 1e6, 0) + 'M'; } },
        splitLine: { lineStyle: { color: 'rgba(184,165,126,0.35)', type: 'dashed' } },
        axisLine: { show: false }
      },
      series: definitions.map(function (definition) {
        return {
          name: definition.label,
          type: 'line',
          data: seriesRaw[definition.key],
          symbol: definition.dots ? 'circle' : 'none',
          symbolSize: definition.dots ? 5 : 0,
          connectNulls: false,
          lineStyle: { color: definition.color, width: definition.width, type: definition.dash },
          itemStyle: { color: definition.color },
          emphasis: { focus: 'series' }
        };
      })
    }, true);
  }

  /* ---------------- Facilities ---------------- */

  function facilityClassMeta(classId) {
    var data = state.facilities.data;
    if (!data) return null;
    return data.classes.filter(function (item) { return item.id === classId; })[0] || null;
  }

  function facilityProvinceMeta(provinceId) {
    var data = state.facilities.data;
    if (!data) return null;
    return data.provinces.filter(function (item) { return item.id === provinceId; })[0] || null;
  }

  function facilityProvinceIso(provinceId) {
    return PROVINCE_ALIAS[provinceId] || 'CA-' + provinceId;
  }

  function facilityScenario() {
    var data = state.facilities.data;
    if (!data) return null;
    return data.scenarios.filter(function (item) { return item.id === state.facilities.filters.scenario; })[0] ||
      data.scenarios.filter(function (item) { return item.id === data.default_scenario; })[0] ||
      data.scenarios[0] || null;
  }

  function facilityById() {
    if (!state.facilities.data) return new Map();
    if (!state.facilities.byId) {
      state.facilities.byId = new Map();
      state.facilities.data.facilities.forEach(function (facility) {
        state.facilities.byId.set(facility.id, facility);
      });
    }
    return state.facilities.byId;
  }

  function facilityScenariosById() {
    var data = state.facilities.data;
    if (!data) return new Map();
    if (!state.facilities.scenariosById) {
      state.facilities.scenariosById = new Map();
      data.scenarios.forEach(function (scenario) { state.facilities.scenariosById.set(scenario.id, scenario); });
    }
    return state.facilities.scenariosById;
  }

  function validateNationalChain(chain) {
    requireTrue(chain && typeof chain === 'object', 'national chain summary is missing');
    requireTrue(chain.artifact === 'national_facility_chain_scenarios_v9',
      'unexpected national chain artifact ' + chain.artifact);
    requireTrue(chain.artifact_version === '9.0.0',
      'unexpected national chain version ' + chain.artifact_version);
    requireTrue(chain.labels && chain.labels.model_estimate === true &&
      chain.labels.observed === false && chain.labels.policy_grade === false &&
      chain.labels.national_claim === false && chain.labels.official_osecan_changed === false &&
      chain.labels.transport_cost_in_osecan === false,
      'national chain labels must stay model-only, unclaimed, and outside official OSeCAN');
    requireTrue(chain.assignment && chain.assignment.artifact === 'national_facility_assignment_v10' &&
      chain.assignment.scenario === 'node_transport_aware' &&
      chain.assignment.transport_cost_in_osecan === false,
      'national chain must bind assignment v10');
    var rows = chain.rows;
    requireTrue(Array.isArray(rows) && rows.length === 3, 'expected three national chain rows');
    requireTrue(rows.map(function (row) { return row.id; }).join(',') === '100m,119m,150m',
      'national chain rows are not 100m/119m/150m');
    var numericFields = [
      'harvest_m3', 'solid_m3', 'pulp_odt', 'process_pj',
      'harvest_gross_pj', 'harvest_recoverable_pj', 'total_gross_pj',
      'transport_cost_cad', 'mean_road_distance_km'
    ];
    rows.forEach(function (row) {
      numericFields.forEach(function (field) {
        requireTrue(Number.isFinite(row[field]) && row[field] >= 0,
          'national chain ' + row.id + ' has an invalid ' + field);
      });
      requireTrue(row.transport_cost_cad > 0 && row.mean_road_distance_km > 0,
        'national chain ' + row.id + ' transport values are missing');
      requireTrue(Math.abs(row.total_gross_pj - (row.process_pj + row.harvest_gross_pj)) <= 1e-6,
        'national chain total gross does not conserve for ' + row.id);
      requireTrue(row.share_ge_150_km >= 0 && row.share_ge_150_km <= 1 &&
        row.share_ge_300_km >= 0 && row.share_ge_300_km <= 1,
        'national chain distance shares are invalid for ' + row.id);
    });
    var provenance = chain.coefficient_provenance;
    requireTrue(provenance && provenance.e1 && provenance.e1.count === 4 &&
      provenance.e1.provinces.length === 4 && provenance.e2c && provenance.e2c.count === 9 &&
      provenance.e2c.provinces.length === 9 && provenance.donor_product_coefficients === 0,
      'national chain E1/E2c provenance counts changed');
    requireTrue(Array.isArray(chain.columns) && chain.columns.length === 8,
      'national chain must carry eight summary columns');
    chain.columns.forEach(function (column) {
      requireTrue(column.field && typeof column.label === 'string' &&
        Number.isFinite(column.scale) && column.scale > 0 &&
        Number.isInteger(column.decimals) && column.decimals >= 0,
        'national chain column is invalid: ' + column.id);
    });
    var reference = chain.reference;
    requireTrue(reference && reference.scenario === '119m' &&
      Number.isFinite(reference.process_availability_fraction) &&
      Number.isFinite(reference.harvest_recovery_fraction) &&
      Number.isFinite(reference.transport_cost_cad) &&
      Number.isFinite(reference.mean_road_distance_km),
      'national chain reference fractions or transport values are missing');
    requireTrue(Array.isArray(reference.tiers) && reference.tiers.length === 2,
      'expected two OSeCAN tier badges');
    var tierStreams = reference.tiers.map(function (tier) { return tier.stream; }).sort().join(',');
    requireTrue(tierStreams === 'harvest,process', 'OSeCAN tier badges must cover harvest and process');
    reference.tiers.forEach(function (tier) {
      requireTrue(typeof tier.tier === 'string' && tier.tier.length > 0 &&
        Number.isFinite(tier.fraction) && tier.fraction > 0 && tier.fraction <= 1,
        'national chain tier badge is invalid for ' + tier.stream);
    });
  }

  function validateFacilities(data, manifest) {
    requireTrue(data && typeof data === 'object', 'facilities.json is missing');
    requireTrue(data.schema_version === 'facilities/2', 'unexpected facilities schema_version ' + data.schema_version);
    requireTrue(data.artifact === 'ui_facilities_v2', 'unexpected facilities artifact ' + data.artifact);
    requireTrue(data.labels && data.labels.evidence === 'model_estimate' &&
      data.labels.observed === false && data.labels.policy_grade === false &&
      data.labels.ranking === 'none' && data.labels.read_only === true,
      'facility labels must stay model-only, unranked, and read-only');
    requireTrue(data.caveats && typeof data.caveats.proxy === 'string' && data.caveats.proxy.length > 0,
      'proxy capacity caveat is missing');
    requireTrue(data.caveats && typeof data.caveats.assignment === 'string' && data.caveats.assignment.length > 0,
      'assignment caveat is missing');
    requireTrue(data.caveats && typeof data.caveats.national_chain === 'string' &&
      data.caveats.national_chain.length > 0, 'national chain caveat is missing');
    validateNationalChain(data.national_chain);
    requireTrue(Array.isArray(data.facilities), 'facility rows are missing');
    requireTrue(data.coverage && data.coverage.record_count === 689, 'expected 689 facility records');
    requireTrue(data.facilities.length === data.coverage.record_count,
      'facility row count does not match coverage');
    requireTrue(data.coverage.mapped_count + data.coverage.unlocated_count === data.coverage.record_count,
      'mapped/unlocated counts do not conserve');
    requireTrue(Array.isArray(data.classes) && data.classes.length === 6, 'expected six facility classes');
    requireTrue(Array.isArray(data.provinces) && data.provinces.length > 0, 'province coverage is missing');
    var seen = new Set();
    var mapped = 0;
    data.facilities.forEach(function (facility) {
      requireTrue(facility.id && !seen.has(facility.id), 'duplicate or missing facility id');
      seen.add(facility.id);
      requireTrue(FACILITY_CLASS_ORDER.indexOf(facility.facility_class) !== -1,
        'unknown facility class ' + facility.facility_class);
      requireTrue(facility.mapped === (facility.lat !== null && facility.lon !== null),
        'facility mapped flag does not match coordinates for ' + facility.id);
      requireTrue(facility.mapped || (facility.lat === null && facility.lon === null),
        'unmapped facility carries invented coordinates for ' + facility.id);
      if (facility.mapped) mapped += 1;
    });
    requireTrue(mapped === data.coverage.mapped_count, 'mapped count mismatch');
    var classRecords = data.classes.reduce(function (sum, item) { return sum + item.record_count; }, 0);
    requireTrue(classRecords === data.coverage.record_count, 'class counts do not conserve');
    var provinceRecords = data.provinces.reduce(function (sum, item) { return sum + item.record_count; }, 0);
    requireTrue(provinceRecords === data.coverage.record_count, 'province counts do not conserve');
    requireTrue(Array.isArray(data.scenarios) && data.scenarios.length === 3,
      'expected 100/119/150 facility scenarios');
    requireTrue(data.scenarios.map(function (item) { return item.id; }).join(',') === '100m,119m,150m',
      'facility scenario ids are not 100m/119m/150m');
    requireTrue(data.default_scenario === '119m' && data.scenarios.some(function (item) { return item.id === '119m'; }),
      'the default 119m scenario is missing');
    data.scenarios.forEach(function (scenario) {
      requireTrue(Array.isArray(scenario.rows) && scenario.rows.length > 0, 'scenario rows missing for ' + scenario.id);
      requireTrue(scenario.source_artifact === 'national_facility_assignment_v10',
        'scenario ' + scenario.id + ' is not sourced from assignment v10');
      requireTrue(scenario.rows.reduce(function (sum, row) { return sum + row.record_count; }, 0) === data.coverage.record_count,
        'scenario table rows do not conserve records for ' + scenario.id);
      var assigned = scenario.rows.reduce(function (sum, row) { return sum + row.assigned_m3_y; }, 0);
      requireTrue(Math.abs(assigned - scenario.assigned_m3) <= 0.01,
        'scenario table assigned volume does not conserve for ' + scenario.id);
      requireTrue(scenario.facility_assignments && typeof scenario.facility_assignments === 'object',
        'facility assignments missing for ' + scenario.id);
      requireTrue(Number.isFinite(scenario.transport_cost_cad) && scenario.transport_cost_cad > 0,
        'scenario transport cost missing for ' + scenario.id);
      requireTrue(Number.isFinite(scenario.mean_road_distance_km) && scenario.mean_road_distance_km > 0,
        'scenario mean distance missing for ' + scenario.id);
      requireTrue(scenario.share_ge_150_km >= 0 && scenario.share_ge_150_km <= 1 &&
        scenario.share_ge_300_km >= 0 && scenario.share_ge_300_km <= 1,
        'scenario distance shares invalid for ' + scenario.id);
      requireTrue(scenario.transport && Number.isFinite(scenario.transport.transport_cost_cad),
        'scenario transport block missing for ' + scenario.id);
      requireTrue(scenario.capacity_utilization >= 0 && scenario.capacity_utilization <= 1,
        'scenario utilization outside [0, 1] for ' + scenario.id);
    });
    requireTrue(data.base_assignment && data.base_assignment.artifact === 'national_facility_assignment_v10',
      'base assignment must be assignment v10');
    requireTrue(manifest && manifest.schema_version === 'facilities/2', 'facility manifest schema mismatch');
    requireTrue(manifest.validation && manifest.validation.ok === true, 'facility manifest validation is not ok');
    requireTrue(Array.isArray(manifest.generated) && manifest.generated.length === 1 &&
      manifest.generated[0].path === 'facilities/facilities.json' &&
      typeof manifest.generated[0].sha256 === 'string' && manifest.generated[0].sha256.length === 64,
      'facility manifest payload hash is missing');
    requireTrue(Array.isArray(manifest.sources) && manifest.sources.length >= 4, 'facility source hashes are missing');
  }

  async function loadFacilityProvinces() {
    if (!state.facilities.provincePromise) {
      state.facilities.provincePromise = loadJSON('spatial/provinces.geojson');
    }
    return state.facilities.provincePromise;
  }

  async function initFacilities() {
    if (state.facilities.initialized) {
      renderFacilityStats();
      renderFacilityChain();
      renderFacilityTable();
      if (state.facilities.map) state.facilities.map.resize();
      return;
    }
    if (state.facilities.loading || state.facilities.error) return;
    state.facilities.loading = true;
    var stateEl = $('facility-map-state');
    stateEl.hidden = false;
    stateEl.classList.remove('is-error');
    stateEl.textContent = 'Loading facility ledger and province geometry…';
    try {
      var bundle = await Promise.all([
        loadJSON(FACILITY_DATA_PATH),
        loadJSON(FACILITY_MANIFEST_PATH),
        loadFacilityProvinces()
      ]);
      var data = bundle[0];
      var manifest = bundle[1];
      var provinces = bundle[2];
      validateFacilities(data, manifest);
      requireTrue(provinces.features && provinces.features.length === 13, 'expected 13 province polygons');
      state.facilities.data = data;
      state.facilities.manifest = manifest;
      state.facilities.provinceFeatures = provinces.features.map(function (feature) {
        feature._bbox = geometryBBox(feature.geometry);
        return feature;
      });
      state.facilities.provinceByIso = new Map();
      state.facilities.provinceFeatures.forEach(function (feature) {
        state.facilities.provinceByIso.set(feature.properties.iso, feature);
      });
      state.facilities.filters.scenario = data.default_scenario;
      state.facilities.filters.province = 'all';
      state.facilities.filters.facilityClass = 'all';
      populateFacilityControls();
      bindFacilityControls();
      initFacilityMap();
      renderFacilities();
      state.facilities.loading = false;
      state.facilities.initialized = true;
    } catch (error) {
      state.facilities.loading = false;
      state.facilities.error = true;
      stateEl.hidden = false;
      stateEl.classList.add('is-error');
      stateEl.textContent = 'Facility ledger failed its guard: ' + error.message;
      $('facility-table-status').textContent = 'Facility export failed closed: ' + error.message;
      $('facility-export-note').textContent = 'No facility table or map was rendered from mismatched data.';
    }
  }

  function populateFacilityControls() {
    var data = state.facilities.data;
    var scenarioSelect = $('facility-scenario');
    scenarioSelect.innerHTML = data.scenarios.map(function (scenario) {
      return '<option value="' + esc(scenario.id) + '">' + esc(scenario.label) + '</option>';
    }).join('');
    scenarioSelect.value = state.facilities.filters.scenario;
    var provinceSelect = $('facility-province');
    provinceSelect.innerHTML = '<option value="all">All provinces</option>' + data.provinces.map(function (province) {
      return '<option value="' + esc(province.id) + '">' + esc(province.label) + ' (' + esc(province.id) + ')</option>';
    }).join('');
    provinceSelect.value = 'all';
    var classSelect = $('facility-class');
    classSelect.innerHTML = '<option value="all">All classes</option>' + data.classes.map(function (facilityClass) {
      return '<option value="' + esc(facilityClass.id) + '">' + esc(facilityClass.label) + ' (' + esc(facilityClass.id) + ')</option>';
    }).join('');
    classSelect.value = 'all';
  }

  function bindFacilityControls() {
    if (state.facilities.controlsBound) return;
    state.facilities.controlsBound = true;
    $('facility-scenario').addEventListener('change', function (event) {
      state.facilities.filters.scenario = event.target.value;
      renderFacilityStats();
      renderFacilityTable();
      applyFacilityMapFilter();
    });
    $('facility-province').addEventListener('change', function (event) {
      state.facilities.filters.province = event.target.value;
      renderFacilityStats();
      renderFacilityTable();
      applyFacilityMapFilter();
      fitFacilityMap();
    });
    $('facility-class').addEventListener('change', function (event) {
      state.facilities.filters.facilityClass = event.target.value;
      renderFacilityStats();
      renderFacilityTable();
      applyFacilityMapFilter();
      updateFacilityMapCount();
    });
    $('facility-reset').addEventListener('click', function () {
      state.facilities.filters.scenario = state.facilities.data.default_scenario;
      state.facilities.filters.province = 'all';
      state.facilities.filters.facilityClass = 'all';
      $('facility-scenario').value = state.facilities.filters.scenario;
      $('facility-province').value = 'all';
      $('facility-class').value = 'all';
      renderFacilityStats();
      renderFacilityTable();
      applyFacilityMapFilter();
      fitFacilityMap();
    });
  }

  function facilityFilteredRows() {
    var scenario = facilityScenario();
    if (!scenario) return [];
    var province = state.facilities.filters.province;
    var facilityClass = state.facilities.filters.facilityClass;
    return scenario.rows.filter(function (row) {
      if (province !== 'all' && row.province !== province) return false;
      if (facilityClass !== 'all' && row.facility_class !== facilityClass) return false;
      return true;
    });
  }

  function facilityFilteredFeatures() {
    var province = state.facilities.filters.province;
    var facilityClass = state.facilities.filters.facilityClass;
    return state.facilities.features.filter(function (feature) {
      var properties = feature.properties;
      if (province !== 'all' && properties.province !== province) return false;
      if (facilityClass !== 'all' && properties.class !== facilityClass) return false;
      return true;
    });
  }

  function renderFacilities() {
    renderFacilityStats();
    renderFacilityChain();
    renderFacilityLegend();
    renderFacilityTable();
    updateFacilityMapCount();
  }

  function renderFacilityStats() {
    var data = state.facilities.data;
    var manifest = state.facilities.manifest;
    if (!data) return;
    var scenario = facilityScenario();
    var coverage = data.coverage;
    $('facility-stat-records').textContent = fmt(coverage.record_count, 0);
    $('facility-stat-records-note').textContent = coverage.class_count + ' classes · ' + coverage.province_count + ' provinces';
    $('facility-stat-mapped').textContent = fmt(coverage.mapped_count, 0);
    $('facility-stat-mapped-note').textContent = fmt(coverage.unlocated_count, 0) + ' unlocated · not invented';
    $('facility-stat-evidence').textContent = fmt(coverage.published_count, 0) + ' / ' + fmt(coverage.proxy_count, 0);
    $('facility-stat-evidence-note').textContent = coverage.not_published_count + ' no-capacity records';
    $('facility-stat-capacity').textContent = fmt(coverage.published_capacity_m3_y / 1e6, 2);
    $('facility-stat-capacity-note').textContent = 'published Mm³/yr · ' + fmt(coverage.proxy_capacity_m3_y / 1e6, 2) + ' proxy';
    if (scenario) {
      $('facility-stat-scenario').textContent = fmt(scenario.assigned_m3 / 1e6, 3);
      $('facility-stat-scenario-note').textContent = 'Mm³ assigned · ' +
        fmtPct(scenario.capacity_utilization, 1) + ' eligible · ' +
        fmt(scenario.transport_cost_cad / 1e9, 3) + ' B CAD transport';
    }
    $('facility-side-stats').innerHTML =
      '<div><dt>Records</dt><dd>' + fmt(coverage.record_count, 0) + '</dd></div>' +
      '<div><dt>Mapped / unlocated</dt><dd>' + fmt(coverage.mapped_count, 0) + ' / ' + fmt(coverage.unlocated_count, 0) + '</dd></div>' +
      '<div><dt>Provinces</dt><dd>' + coverage.province_count + '</dd></div>' +
      '<div><dt>Published count</dt><dd>' + fmt(coverage.published_count, 0) + '</dd></div>' +
      '<div><dt>Proxy count</dt><dd>' + fmt(coverage.proxy_count, 0) + '</dd></div>' +
      '<div><dt>Published capacity</dt><dd>' + fmt(coverage.published_capacity_m3_y / 1e6, 2) + ' Mm³</dd></div>' +
      '<div><dt>Proxy capacity</dt><dd>' + fmt(coverage.proxy_capacity_m3_y / 1e6, 2) + ' Mm³</dd></div>' +
      '<div><dt>Assignment scenario</dt><dd>' + esc(scenario ? scenario.id : '—') + ' · v10</dd></div>' +
      '<div><dt>Assigned</dt><dd>' + fmt(scenario ? scenario.assigned_m3 / 1e6 : null, 3) + ' Mm³</dd></div>' +
      '<div><dt>Facilities used</dt><dd>' + fmt(scenario ? scenario.facilities_used : null, 0) + '</dd></div>' +
      (scenario ?
        '<div><dt>Transport cost</dt><dd>' + fmt(scenario.transport_cost_cad / 1e9, 3) + ' B CAD/yr</dd></div>' +
        '<div><dt>Mean road distance</dt><dd>' + fmt(scenario.mean_road_distance_km, 1) + ' km</dd></div>' +
        '<div><dt>Share ≥150 km</dt><dd>' + fmtPct(scenario.share_ge_150_km, 1) + '</dd></div>' +
        '<div><dt>Share ≥300 km</dt><dd>' + fmtPct(scenario.share_ge_300_km, 1) + '</dd></div>'
        : '');
    var unlocatedNote = $('facility-unlocated-note');
    if (coverage.unlocated_count > 0) {
      unlocatedNote.hidden = false;
      unlocatedNote.innerHTML = '<strong>' + fmt(coverage.unlocated_count, 0) + ' records lack coordinates</strong>' +
        '<p>They remain in the province × class table but are not plotted. Provinces: ' +
        esc((coverage.unlocated_provinces || []).join(', ')) + '. No province centroid or jittered point is substituted.</p>';
    } else {
      unlocatedNote.hidden = true;
      unlocatedNote.innerHTML = '';
    }
    if (manifest) {
      var generated = manifest.generated[0];
      $('facility-evidence-note').innerHTML =
        'Static export <span class="mono">' + esc(generated.path) + '</span> · ' + esc(fmtBytes(generated.bytes)) +
        ' · sha256 <span class="mono" title="' + esc(generated.sha256) + '">' + esc(generated.sha256.slice(0, 16)) + '…</span>' +
        ' · ' + manifest.sources.length + ' source hashes · labels model_estimate / observed=false / policy_grade=false. ' +
        esc(data.caveats.transport || '');
      $('facility-export-note').innerHTML =
        'Read-only static JSON from committed CSVs. Manifest <a href="' + esc(DATA_ROOT + FACILITY_MANIFEST_PATH) + '" download>facilities/manifest.json</a>' +
        ' · payload <a href="' + esc(DATA_ROOT + FACILITY_DATA_PATH) + '" download>facilities/facilities.json</a>' +
        ' · generated ' + esc(fmtDate(data.generated_utc)) + '. No LP, OSeCAN, or run control is present in this view.';
    }
  }

  function renderFacilityChain() {
    var data = state.facilities.data;
    if (!data || !data.national_chain) return;
    var chain = data.national_chain;
    var table = $('facility-chain-table');
    var badges = $('facility-chain-badges');
    var tiersEl = $('facility-chain-tiers');
    var foot = $('facility-chain-foot');
    if (!table || !badges || !tiersEl || !foot) return;
    var referenceRow = chain.rows.filter(function (row) {
      return row.id === chain.reference.scenario;
    })[0];
    var referenceLabel = referenceRow ? referenceRow.label : chain.reference.scenario;
    var tierByStream = {};
    chain.reference.tiers.forEach(function (tier) { tierByStream[tier.stream] = tier; });
    function tierCaseLabel(tier) {
      return tier.stream === 'process'
        ? fmtPct(tier.fraction, 0) + ' process'
        : fmt(tier.fraction, 2) + ' harvest';
    }
    function columnHeader(column) {
      var tier = column.tier_stream ? tierByStream[column.tier_stream] : null;
      var note = tier
        ? '<small class="facility-chain-ref">' +
          esc(tierCaseLabel(tier) + ' · ' + referenceLabel) + '</small>'
        : '';
      return '<th class="num" scope="col"><span class="facility-chain-th-label">' + esc(column.label) + '</span>' +
        '<small class="facility-chain-th-unit">' + esc(column.unit) + '</small>' + note + '</th>';
    }
    var header = '<thead><tr><th class="facility-chain-case-head" scope="col">Harvest case</th>' +
      chain.columns.map(columnHeader).join('') + '</tr></thead>';
    var body = chain.rows.map(function (row) {
      var cells = chain.columns.map(function (column) {
        var value = Number(row[column.field]);
        var text = Number.isFinite(value) ? fmt(value / column.scale, column.decimals) : '—';
        return '<td class="num" data-label="' + esc(column.label + ' · ' + column.unit) + '">' + text + '</td>';
      }).join('');
      return '<tr data-scenario="' + esc(row.id) + '"><th scope="row" class="facility-chain-case">' +
        esc(row.label) + '</th>' + cells + '</tr>';
    }).join('');
    table.innerHTML = '<caption>Frozen v5.1 national chain · ' + esc(chain.artifact) +
      ' · assignment v10 node transport-aware at 100/119/150 Mm³ · values from committed CSVs. ' +
      'Products and residue are invariant to assignment; transport cost and mean distance are not. ' +
      'Tier badges mark the ' + esc(referenceLabel) + ' reference case only.</caption>' + header + '<tbody>' + body + '</tbody>';
    tiersEl.innerHTML = '<span class="facility-chain-tiers-label">OSeCAN tier · ' +
      esc(referenceLabel) + '</span>' + chain.reference.tiers.map(function (tier) {
        return '<span class="facility-tier-badge" data-tier="' + esc(tier.tier) + '">' +
          esc(tierCaseLabel(tier)) + ' · ' + esc(tier.label) + '</span>';
      }).join('') + '<small class="facility-chain-tiers-note">model estimate · not official OSeCAN</small>';
    var provenance = chain.coefficient_provenance;
    badges.innerHTML =
      '<span class="badge badge--facility-model">' + esc(provenance.e1.label) + ' · ' +
        fmt(provenance.e1.count, 0) + '</span>' +
      '<span class="badge badge--facility-e2c">' + esc(provenance.e2c.label) + ' · ' +
        fmt(provenance.e2c.count, 0) + '</span>' +
      '<span class="badge badge--ink">donor product coefficients ' +
        fmt(provenance.donor_product_coefficients, 0) + '</span>' +
      '<span class="badge badge--ink">assignment v10</span>' +
      '<span class="badge badge--ink">model_estimate</span>' +
      '<span class="badge badge--ink">observed=false</span>' +
      '<span class="badge badge--ink">policy_grade=false</span>';
    foot.textContent = data.caveats.national_chain;
  }

  function renderFacilityLegend() {
    var data = state.facilities.data;
    if (!data) return;
    $('facility-legend-items').innerHTML = data.classes.map(function (facilityClass) {
      return '<div class="legend-class facility-legend-row">' +
        '<i style="background:' + esc(facilityClass.color) + '"></i>' +
        '<span>' + esc(facilityClass.label) + '</span>' +
        '<b class="mono">' + fmt(facilityClass.record_count, 0) + '</b></div>';
    }).join('');
    $('facility-legend').hidden = false;
  }

  function facilityClassColor(classId) {
    var meta = facilityClassMeta(classId);
    return meta ? meta.color : '#b9b09b';
  }

  function renderFacilityTable() {
    var data = state.facilities.data;
    if (!data) return;
    var scenario = facilityScenario();
    var rows = facilityFilteredRows();
    var table = $('facilities-table');
    var province = state.facilities.filters.province;
    var facilityClass = state.facilities.filters.facilityClass;
    var totalRecords = rows.reduce(function (sum, row) { return sum + row.record_count; }, 0);
    var totalPublished = rows.reduce(function (sum, row) { return sum + row.published_capacity_m3_y; }, 0);
    var totalProxy = rows.reduce(function (sum, row) { return sum + row.proxy_capacity_m3_y; }, 0);
    var totalAssigned = rows.reduce(function (sum, row) { return sum + row.assigned_m3_y; }, 0);
    var totalEligibleCapacity = rows.reduce(function (sum, row) { return sum + row.eligible_capacity_m3_y; }, 0);
    var totalPublishedRecords = rows.reduce(function (sum, row) { return sum + row.published_count; }, 0);
    var totalProxyRecords = rows.reduce(function (sum, row) { return sum + row.proxy_count; }, 0);
    var totalNoneRecords = rows.reduce(function (sum, row) { return sum + row.not_published_count; }, 0);
    var utilization = totalEligibleCapacity > 0 ? totalAssigned / totalEligibleCapacity : null;
    $('facility-table-status').textContent =
      'Showing ' + rows.length + ' province × class rows · ' + fmt(totalRecords, 0) + ' records · ' +
      esc(scenario ? scenario.id : '—') + ' assignment · province ' +
      (province === 'all' ? 'all' : province) + ' · class ' + (facilityClass === 'all' ? 'all' : facilityClass) + '.';

    var bodyRows = rows.map(function (row) {
      var color = facilityClassColor(row.facility_class);
      var crossBorder = '<small class="facility-subnote">' + fmt(row.assigned_facility_count, 0) + ' used' +
        (row.cross_border_m3_y > 0
          ? ' · cross-border ' + fmt(row.cross_border_m3_y / 1e6, 3)
          : '') + '</small>';
      return '<tr data-province="' + esc(row.province) + '" data-class="' + esc(row.facility_class) + '">' +
        '<td class="facility-province-cell" data-label="Province">' + esc(row.province_label) +
          ' <span class="mono muted">' + esc(row.province) + '</span></td>' +
        '<td class="facility-class-cell" data-label="Class"><span class="facility-class-dot" style="background:' + esc(color) + '"></span>' +
          esc(row.class_label) + ' <span class="mono muted">' + esc(row.facility_class) + '</span></td>' +
        '<td class="num facility-records-cell" data-label="Records">' + fmt(row.record_count, 0) + '</td>' +
        '<td class="num facility-published-cell" data-label="Published capacity · Mm³/yr">' +
          fmt(row.published_capacity_m3_y / 1e6, 3) + '</td>' +
        '<td class="num facility-proxy-cell" data-label="Proxy capacity · Mm³/yr">' +
          fmt(row.proxy_capacity_m3_y / 1e6, 3) + '</td>' +
        '<td class="num facility-assigned-cell" data-label="Assigned · Mm³/yr">' +
          fmt(row.assigned_m3_y / 1e6, 3) + crossBorder + '</td>' +
        '<td class="num facility-utilization-cell" data-label="Utilization">' +
          (row.utilization === null ? '—' : fmtPct(row.utilization, 1)) + '</td>' +
        '<td class="facility-evidence-cell" data-label="Evidence">' +
          '<span class="evidence-pill evidence-pill--pub" title="Published capacity records">PUB ' + fmt(row.published_count, 0) + '</span>' +
          '<span class="evidence-pill evidence-pill--proxy" title="Class-median proxy capacity records">PRX ' + fmt(row.proxy_count, 0) + '</span>' +
          '<span class="evidence-pill evidence-pill--none" title="No accepted capacity evidence">N/A ' + fmt(row.not_published_count, 0) + '</span>' +
          '<small class="facility-subnote">model_estimate</small></td>' +
        '</tr>';
    }).join('');
    if (!rows.length) {
      bodyRows = '<tr><td colspan="8" class="facility-empty">No province × class rows match the selected filters.</td></tr>';
    }
    table.innerHTML =
      '<caption>Capacity v3 base joined to assignment v10 node transport-aware (chain v5.1). Capacity in Mm³/yr and unchanged across scenarios; assigned volume is transport-aware. Utilization = assigned ÷ eligible v10 capacity (located, operating records after the unchanged 1.2x proxy floor).</caption>' +
      '<thead><tr><th>Province</th><th>Class</th><th class="num">Records</th>' +
      '<th class="num">Published<br>Mm³/yr</th><th class="num">Proxy<br>Mm³/yr</th>' +
      '<th class="num">Assigned<br>Mm³/yr</th><th class="num">Utilization</th><th>Evidence</th></tr></thead>' +
      '<tbody>' + bodyRows + '</tbody>' +
      '<tfoot><tr><th colspan="2">Visible total</th>' +
      '<td class="num facility-records-cell" data-label="Records">' + fmt(totalRecords, 0) + '</td>' +
      '<td class="num facility-published-cell" data-label="Published capacity · Mm³/yr">' + fmt(totalPublished / 1e6, 3) + '</td>' +
      '<td class="num facility-proxy-cell" data-label="Proxy capacity · Mm³/yr">' + fmt(totalProxy / 1e6, 3) + '</td>' +
      '<td class="num facility-assigned-cell" data-label="Assigned · Mm³/yr">' + fmt(totalAssigned / 1e6, 3) + '</td>' +
      '<td class="num facility-utilization-cell" data-label="Utilization">' + (utilization === null ? '—' : fmtPct(utilization, 1)) + '</td>' +
      '<td class="facility-evidence-cell" data-label="Evidence"><span class="evidence-pill evidence-pill--pub">PUB ' + fmt(totalPublishedRecords, 0) + '</span>' +
      '<span class="evidence-pill evidence-pill--proxy">PRX ' + fmt(totalProxyRecords, 0) + '</span>' +
      '<span class="evidence-pill evidence-pill--none">N/A ' + fmt(totalNoneRecords, 0) + '</span></td>' +
      '</tr></tfoot>';
  }

  function facilityPopupHtml(facility) {
    var scenario = facilityScenario();
    var assignment = scenario && scenario.facility_assignments ? scenario.facility_assignments[facility.id] : null;
    var capacity = facility.capacity_m3_y === null
      ? '—'
      : fmt(facility.capacity_m3_y, 0) + ' m³/yr';
    var assigned = assignment && assignment.assigned_m3_y !== null
      ? fmt(assignment.assigned_m3_y, 0) + ' m³/yr'
      : 'not assigned';
    var utilization = assignment && assignment.utilization !== null
      ? fmtPct(assignment.utilization, 1)
      : '—';
    var sourceUrl = facility.source_url || facility.capacity_source_url;
    var source = facility.source_id || facility.capacity_source_id || '—';
    var sourceHtml = sourceUrl
      ? '<a href="' + esc(sourceUrl) + '" target="_blank" rel="noopener">' + esc(source) + '</a>'
      : esc(source);
    return '<h4>' + esc(facility.name) + '</h4>' +
      '<p class="facility-popup-sub"><span class="facility-class-dot" style="background:' + esc(facilityClassColor(facility.facility_class)) + '"></span>' +
      esc(facilityClassMeta(facility.facility_class) ? facilityClassMeta(facility.facility_class).label : facility.facility_class) +
      ' · ' + esc(facility.province) + ' · tier ' + esc(facility.evidence_tier || '—') + '</p>' +
      '<div class="popup-grid">' +
      '<span>Capacity</span><b>' + esc(capacity) + '</b>' +
      '<span>Capacity status</span><b>' + esc(facility.capacity_status) + '</b>' +
      '<span>Operating status</span><b>' + esc(facility.status || 'unknown') + '</b>' +
      '<span>' + esc(scenario ? scenario.id : 'Scenario') + ' assigned</span><b>' + esc(assigned) + '</b>' +
      '<span>Utilization</span><b>' + esc(utilization) + '</b>' +
      '<span>Source</span><b>' + sourceHtml + '</b>' +
      '</div>' +
      '<p class="facility-popup-note">model_estimate · observed=false · policy_grade=false. Capacity basis: ' +
      esc(facility.capacity_basis || facility.capacity_evidence || 'not stated') + '.</p>' +
      (facility.mapped ? '' : '<p class="facility-popup-note">Location unknown; this record is not mapped.</p>');
  }

  function initFacilityMap() {
    var data = state.facilities.data;
    var mapState = $('facility-map-state');
    if (typeof window.maplibregl === 'undefined') {
      mapState.classList.add('is-error');
      mapState.textContent = 'MapLibre GL failed to load. Check vendor/maplibregl.js.';
      return;
    }
    state.facilities.features = data.facilities.filter(function (facility) {
      return facility.mapped;
    }).map(function (facility) {
      return {
        type: 'Feature',
        id: facility.id,
        properties: {
          id: facility.id,
          name: facility.name,
          class: facility.facility_class,
          province: facility.province,
          capacity_m3_y: facility.capacity_m3_y,
          capacity_status: facility.capacity_status,
          status: facility.status || 'unknown',
          evidence_tier: facility.evidence_tier,
          source_id: facility.source_id,
          source_url: facility.source_url,
          capacity_source_id: facility.capacity_source_id,
          capacity_source_url: facility.capacity_source_url,
          capacity_basis: facility.capacity_basis,
          capacity_evidence: facility.capacity_evidence
        },
        geometry: { type: 'Point', coordinates: [facility.lon, facility.lat] }
      };
    });
    var map = new window.maplibregl.Map({
      container: 'facility-map',
      style: {
        version: 8,
        sources: {},
        layers: [{ id: 'background', type: 'background', paint: { 'background-color': '#0c1f19' } }]
      },
      center: [-101, 58],
      zoom: 2.6,
      minZoom: 1.6,
      maxZoom: 9,
      attributionControl: false,
      dragRotate: false
    });
    state.facilities.map = map;
    map.addControl(new window.maplibregl.NavigationControl({ showCompass: false }), 'top-right');
    map.addControl(new window.maplibregl.ScaleControl({ maxWidth: 110, unit: 'metric' }), 'bottom-right');
    map.on('load', function () {
      map.addSource('facility-provinces', {
        type: 'geojson',
        data: { type: 'FeatureCollection', features: state.facilities.provinceFeatures }
      });
      map.addLayer({
        id: 'facility-province-fill',
        type: 'fill',
        source: 'facility-provinces',
        paint: { 'fill-color': '#17382c', 'fill-opacity': 0.94 }
      });
      map.addLayer({
        id: 'facility-province-line',
        type: 'line',
        source: 'facility-provinces',
        paint: { 'line-color': '#cfc09c', 'line-width': 1.1, 'line-opacity': 0.84 }
      });
      map.addSource('facility-points', {
        type: 'geojson',
        data: { type: 'FeatureCollection', features: state.facilities.features }
      });
      var colorExpression = ['match', ['get', 'class']];
      data.classes.forEach(function (facilityClass) {
        colorExpression.push(facilityClass.id, facilityClass.color);
      });
      colorExpression.push('#b9b09b');
      map.addLayer({
        id: 'facility-points-halo',
        type: 'circle',
        source: 'facility-points',
        paint: {
          'circle-radius': 7.2,
          'circle-color': colorExpression,
          'circle-opacity': 0.16,
          'circle-blur': 0.4
        }
      });
      map.addLayer({
        id: 'facility-points',
        type: 'circle',
        source: 'facility-points',
        paint: {
          'circle-radius': ['interpolate', ['linear'], ['zoom'], 2, 3.1, 4, 4.6, 7, 6.2],
          'circle-color': colorExpression,
          'circle-opacity': 0.92,
          'circle-stroke-color': '#0c1f19',
          'circle-stroke-width': 0.85
        }
      });
      map.on('click', 'facility-points', function (event) {
        var feature = event.features && event.features[0];
        if (!feature) return;
        var facility = facilityById().get(feature.properties.id);
        if (!facility) return;
        new window.maplibregl.Popup({ closeButton: true, offset: 12, maxWidth: '330px' })
          .setLngLat(facility.lon !== null && facility.lat !== null ? [facility.lon, facility.lat] : event.lngLat)
          .setHTML(facilityPopupHtml(facility))
          .addTo(map);
      });
      map.on('mouseenter', 'facility-points', function () { map.getCanvas().style.cursor = 'pointer'; });
      map.on('mouseleave', 'facility-points', function () { map.getCanvas().style.cursor = ''; });
      mapState.hidden = true;
      state.facilities.mapLoaded = true;
      applyFacilityMapFilter();
      map.fitBounds(CANADA_BOUNDS, { padding: CANADA_FIT_OPTIONS.padding, duration: 0 });
      updateFacilityMapCount();
      map.resize();
    });
  }

  function applyFacilityMapFilter() {
    var map = state.facilities.map;
    if (!map || !state.facilities.mapLoaded) {
      updateFacilityMapCount();
      return;
    }
    var province = state.facilities.filters.province;
    var facilityClass = state.facilities.filters.facilityClass;
    var filters = [];
    if (province !== 'all') filters.push(['==', ['get', 'province'], province]);
    if (facilityClass !== 'all') filters.push(['==', ['get', 'class'], facilityClass]);
    var expression = filters.length ? ['all'].concat(filters) : null;
    map.setFilter('facility-points', expression);
    if (map.getLayer('facility-points-halo')) map.setFilter('facility-points-halo', expression);
    updateFacilityMapCount();
  }

  function updateFacilityMapCount() {
    var el = $('facility-map-count');
    if (!el || !state.facilities.data) return;
    var features = facilityFilteredFeatures();
    var rows = facilityFilteredRows();
    var records = rows.reduce(function (sum, row) { return sum + row.record_count; }, 0);
    var unlocated = rows.reduce(function (sum, row) { return sum + row.unlocated_count; }, 0);
    el.textContent = fmt(features.length, 0) + ' mapped · ' + fmt(records, 0) +
      ' records · ' + fmt(unlocated, 0) + ' unlocated';
  }

  function fitFacilityMap() {
    var map = state.facilities.map;
    if (!map) return;
    var province = state.facilities.filters.province;
    if (province === 'all') {
      map.fitBounds(CANADA_BOUNDS, { padding: CANADA_FIT_OPTIONS.padding, duration: 650 });
      return;
    }
    var feature = state.facilities.provinceByIso && state.facilities.provinceByIso.get(facilityProvinceIso(province));
    if (!feature || !feature._bbox) return;
    map.fitBounds(
      [[feature._bbox[0], feature._bbox[1]], [feature._bbox[2], feature._bbox[3]]],
      { padding: 40, duration: 650, maxZoom: 6 }
    );
  }

  /* ---------------- Yield curves ---------------- */

  function yieldOverlaySummaries(kind) {
    var yc = state.yieldCurves;
    if (!yc.index) return [];
    var listed = yc.index.overlays && yc.index.overlays[kind];
    if (Array.isArray(listed)) return listed;
    var legacy = yc.index[kind];
    return legacy ? [legacy] : [];
  }

  function yieldOverlaySummary(kind, code) {
    var summaries = yieldOverlaySummaries(kind);
    for (var i = 0; i < summaries.length; i += 1) {
      if (summaries[i] && summaries[i].province === code) return summaries[i];
    }
    return null;
  }

  function yieldOverlayProvinces(kind) {
    return yieldOverlaySummaries(kind).map(function (summary) { return summary.province; });
  }

  function validateYieldQcSummary(summary, kind, label) {
    if (!summary) return;
    requireTrue(summary && typeof summary === 'object', 'yield-curve ' + label + ' summary is malformed');
    requireTrue(summary.province === 'QC', 'yield-curve ' + label + ' summary must be QC');
    requireTrue(typeof summary.artifact === 'string' && summary.artifact.length > 0, 'yield-curve ' + label + ' artifact is missing');
    requireTrue(
      typeof summary.path === 'string' && summary.path.indexOf('yield_curves/') === 0 && /\.json$/.test(summary.path),
      'yield-curve ' + label + ' path is invalid'
    );
    requireTrue(Number.isInteger(summary.count) && summary.count > 0, 'yield-curve ' + label + ' count is invalid');
    requireTrue(
      Number.isInteger(summary.tile_count) && summary.tile_count > 0 && summary.tile_count <= summary.count,
      'yield-curve ' + label + ' tile count is invalid'
    );
    requireTrue(typeof summary.basis_note === 'string' && summary.basis_note.length > 0, 'yield-curve ' + label + ' basis note is missing');
    requireTrue(/^[0-9a-f]{64}$/.test(String(summary.sha256)), 'yield-curve ' + label + ' hash is invalid');
    if (kind !== 'psp_qc') {
      requireTrue(summary.vintage === 2011 || summary.vintage === 2025, 'yield-curve ' + label + ' vintage is invalid');
    }
  }

  function validateYieldIndex(index) {
    requireTrue(index && typeof index === 'object', 'yield-curve index is missing');
    requireTrue(index.schema_version === 'yield-curves/1', 'unexpected yield-curve schema');
    requireTrue(index.artifact === 'ui_yield_curves_v1', 'unexpected yield-curve artifact');
    requireTrue(Array.isArray(index.ages) && index.ages.length === 2, 'yield-curve age span is missing');
    requireTrue(Number.isInteger(index.ages[0]) && Number.isInteger(index.ages[1]), 'yield-curve age span is not integral');
    requireTrue(index.ages[0] >= 0 && index.ages[1] > index.ages[0], 'yield-curve age span is invalid');
    requireTrue(Array.isArray(index.curves) && Number.isInteger(index.count) && index.count === index.curves.length, 'yield-curve count does not match the curve array');
    requireTrue(Array.isArray(index.provinces) && index.provinces.length > 0, 'yield-curve province summary is missing');
    requireTrue(index.provinces.reduce(function (sum, province) { return sum + province.curve_count; }, 0) === index.count, 'yield-curve province counts do not conserve');
    requireTrue(index.labels && index.labels.natural_5param_only === true, 'yield-curve natural-only label is missing');
    requireTrue(index.labels.managed_basis_quarantined === true, 'yield-curve managed quarantine label is missing');
    requireTrue(index.source_hashes && typeof index.source_hashes === 'object', 'yield-curve source hashes are missing');
    requireTrue(index.psp && typeof index.psp === 'object', 'yield-curve PSP summary is missing');
    requireTrue(index.psp.observed === true && index.psp.province, 'yield-curve PSP provenance is incomplete');
    requireTrue(
      typeof index.psp.path === 'string' &&
      index.psp.path.indexOf('yield_curves/') === 0 &&
      /\.json$/.test(index.psp.path),
      'yield-curve PSP payload path is invalid'
    );
    requireTrue(Number.isInteger(index.psp.count) && index.psp.count > 0, 'yield-curve PSP count is invalid');
    requireTrue(Number.isInteger(index.psp.tile_count) && index.psp.tile_count > 0, 'yield-curve PSP tile count is invalid');
    requireTrue(
      Number.isInteger(index.psp.mature_tile_count) &&
      index.psp.mature_tile_count >= 0 &&
      index.psp.mature_tile_count <= index.psp.tile_count,
      'yield-curve PSP mature tile count is invalid'
    );
    requireTrue(typeof index.psp.basis === 'string' && index.psp.basis.length > 0, 'yield-curve PSP basis is missing');
    requireTrue(typeof index.psp.basis_note === 'string' && index.psp.basis_note.length > 0, 'yield-curve PSP basis note is missing');
    requireTrue(typeof index.psp.source === 'string' && index.psp.source.length > 0, 'yield-curve PSP source is missing');
    requireTrue(typeof index.psp.source_csv === 'string' && index.psp.source_csv.length > 0, 'yield-curve PSP source CSV is missing');
    requireTrue(
      Array.isArray(index.psp.ages) && index.psp.ages.length === 2 &&
      Number.isInteger(index.psp.ages[0]) && Number.isInteger(index.psp.ages[1]) &&
      index.psp.ages[0] >= 0 && index.psp.ages[1] > index.psp.ages[0],
      'yield-curve PSP age span is invalid'
    );
    requireTrue(
      Array.isArray(index.psp.mature_ages) && index.psp.mature_ages.length === 2 &&
      Number.isInteger(index.psp.mature_ages[0]) && Number.isInteger(index.psp.mature_ages[1]) &&
      index.psp.mature_ages[0] >= index.psp.ages[0] &&
      index.psp.mature_ages[1] <= index.psp.ages[1] &&
      index.psp.mature_ages[1] > index.psp.mature_ages[0],
      'yield-curve PSP mature age span is invalid'
    );
    requireTrue(Number.isInteger(index.psp.fallback_min_points) && index.psp.fallback_min_points >= 1, 'yield-curve PSP fallback threshold is invalid');
    requireTrue(Number.isFinite(Number(index.psp.envelope_ratio)) && Number(index.psp.envelope_ratio) > 1, 'yield-curve PSP envelope ratio is invalid');
    requireTrue(/^[0-9a-f]{64}$/.test(String(index.psp.sha256)), 'yield-curve PSP payload hash is invalid');
    requireTrue(/^[0-9a-f]{64}$/.test(String(index.psp.source_sha256)), 'yield-curve PSP source hash is invalid');
    requireTrue(index.nfi_knn && typeof index.nfi_knn === 'object', 'yield-curve NFI kNN summary is missing');
    requireTrue(index.nfi_knn.province === 'BC', 'yield-curve NFI kNN summary must be BC-only');
    requireTrue(
      typeof index.nfi_knn.path === 'string' &&
      index.nfi_knn.path.indexOf('yield_curves/') === 0 &&
      /\.json$/.test(index.nfi_knn.path),
      'yield-curve NFI kNN payload path is invalid'
    );
    requireTrue(Number.isInteger(index.nfi_knn.count) && index.nfi_knn.count > 0, 'yield-curve NFI kNN count is invalid');
    requireTrue(Number.isInteger(index.nfi_knn.tile_count) && index.nfi_knn.tile_count > 0, 'yield-curve NFI kNN tile count is invalid');
    requireTrue(Number.isInteger(index.nfi_knn.bc_tile_count) && index.nfi_knn.bc_tile_count >= index.nfi_knn.tile_count, 'yield-curve NFI kNN BC tile count is invalid');
    requireTrue(Number.isInteger(index.nfi_knn.valid_pixel_count) && index.nfi_knn.valid_pixel_count >= index.nfi_knn.count, 'yield-curve NFI kNN valid pixel count is invalid');
    requireTrue(Number.isInteger(index.nfi_knn.unmasked_valid_pixel_count) && index.nfi_knn.unmasked_valid_pixel_count >= index.nfi_knn.valid_pixel_count, 'yield-curve NFI kNN unmasked pixel count is invalid');
    requireTrue(Number.isInteger(index.nfi_knn.excluded_nonforest_pixel_count) && index.nfi_knn.excluded_nonforest_pixel_count >= 0, 'yield-curve NFI kNN non-forest exclusion count is invalid');
    requireTrue(index.nfi_knn.landcover && index.nfi_knn.landcover.threshold_pct === 25, 'yield-curve NFI kNN forest mask is missing');
    requireTrue(typeof index.nfi_knn.landcover.mask === 'string' && index.nfi_knn.landcover.mask.length > 0, 'yield-curve NFI kNN forest mask description is missing');
    requireTrue(index.nfi_knn.landcover.forest_valid_pixel_count === index.nfi_knn.valid_pixel_count, 'yield-curve NFI kNN forest pixel count mismatch');
    requireTrue(
      Array.isArray(index.nfi_knn.ages) && index.nfi_knn.ages.length === 2 &&
      Number.isFinite(index.nfi_knn.ages[0]) && Number.isFinite(index.nfi_knn.ages[1]) &&
      index.nfi_knn.ages[0] >= 1 && index.nfi_knn.ages[1] <= 250 && index.nfi_knn.ages[1] > index.nfi_knn.ages[0],
      'yield-curve NFI kNN age span is invalid'
    );
    requireTrue(index.nfi_knn.basis && index.nfi_knn.basis.plotted === 'total', 'yield-curve NFI kNN plotted basis must be total');
    requireTrue(typeof index.nfi_knn.basis_note === 'string' && index.nfi_knn.basis_note.length > 0, 'yield-curve NFI kNN basis note is missing');
    requireTrue(index.nfi_knn.vintage === 2011, 'yield-curve NFI kNN vintage must be 2011');
    requireTrue(index.nfi_knn.resolution_m === 250, 'yield-curve NFI kNN resolution must be 250 m');
    requireTrue(Number.isInteger(index.nfi_knn.sample && index.nfi_knn.sample.seed), 'yield-curve NFI kNN sample seed is missing');
    requireTrue(index.nfi_knn.sample.per_stratum > 0, 'yield-curve NFI kNN sample cap is missing');
    requireTrue(/^[0-9a-f]{64}$/.test(String(index.nfi_knn.sha256)), 'yield-curve NFI kNN payload hash is invalid');
    requireTrue(index.scanfi_2025 && typeof index.scanfi_2025 === 'object', 'yield-curve SCANFI 2025 summary is missing');
    requireTrue(index.scanfi_2025.province === 'BC', 'yield-curve SCANFI 2025 summary must be BC-only');
    requireTrue(
      typeof index.scanfi_2025.path === 'string' &&
      index.scanfi_2025.path.indexOf('yield_curves/') === 0 &&
      /\.json$/.test(index.scanfi_2025.path),
      'yield-curve SCANFI 2025 payload path is invalid'
    );
    requireTrue(Number.isInteger(index.scanfi_2025.count) && index.scanfi_2025.count > 0, 'yield-curve SCANFI 2025 count is invalid');
    requireTrue(Number.isInteger(index.scanfi_2025.tile_count) && index.scanfi_2025.tile_count > 0, 'yield-curve SCANFI 2025 tile count is invalid');
    requireTrue(
      Array.isArray(index.scanfi_2025.ages) && index.scanfi_2025.ages.length === 2 &&
      Number.isFinite(index.scanfi_2025.ages[0]) && Number.isFinite(index.scanfi_2025.ages[1]) &&
      index.scanfi_2025.ages[0] >= 1 && index.scanfi_2025.ages[1] <= 250 &&
      index.scanfi_2025.ages[1] > index.scanfi_2025.ages[0],
      'yield-curve SCANFI 2025 age span is invalid'
    );
    requireTrue(index.scanfi_2025.vintage === 2025, 'yield-curve SCANFI 2025 vintage must be 2025');
    requireTrue(index.scanfi_2025.resolution_m === 30, 'yield-curve SCANFI 2025 resolution must be 30 m');
    requireTrue(index.scanfi_2025.caps === true, 'yield-curve SCANFI 2025 must use caps=True');
    requireTrue(typeof index.scanfi_2025.basis_note === 'string' && index.scanfi_2025.basis_note.length > 0, 'yield-curve SCANFI 2025 basis note is missing');
    requireTrue(index.scanfi_2025.validation && index.scanfi_2025.validation.primary_basis === 'merchantable', 'yield-curve SCANFI 2025 validation basis is invalid');
    requireTrue(index.scanfi_2025.validation.primary_comparison === 'age_shifted', 'yield-curve SCANFI 2025 validation comparison is invalid');
    requireTrue(Number.isInteger(index.scanfi_2025.validation.age_shifted.n_cells) && index.scanfi_2025.validation.age_shifted.n_cells > 0, 'yield-curve SCANFI 2025 age-shifted validation is missing');
    requireTrue(Number.isFinite(index.scanfi_2025.validation.age_shifted.median_ratio), 'yield-curve SCANFI 2025 validation ratio is invalid');
    requireTrue(index.scanfi_2025.validation.reference_frame && Number.isFinite(index.scanfi_2025.validation.reference_frame.previous_age_shifted_median_ratio), 'yield-curve SCANFI 2025 previous-frame comparison is missing');
    requireTrue(index.scanfi_2025.validation.psp_vs_knn_same_age && Number.isFinite(index.scanfi_2025.validation.psp_vs_knn_same_age.median_ratio), 'yield-curve SCANFI 2025 PSP vs kNN same-age comparison is missing');
    requireTrue(index.scanfi_2025.validation.psp_vs_knn_age_shifted && Number.isFinite(index.scanfi_2025.validation.psp_vs_knn_age_shifted.median_ratio), 'yield-curve SCANFI 2025 PSP vs kNN age-shifted comparison is missing');
    requireTrue(/^[0-9a-f]{64}$/.test(String(index.scanfi_2025.sha256)), 'yield-curve SCANFI 2025 payload hash is invalid');
    validateYieldQcSummary(index.psp_qc, 'psp_qc', 'QC PEP');
    validateYieldQcSummary(index.nfi_knn_qc, 'nfi_knn_qc', 'NFI kNN QC');
    validateYieldQcSummary(index.scanfi_2025_qc, 'scanfi_2025_qc', 'SCANFI 2025 QC');
    if (index.psp_qc) {
      requireTrue(/core height/i.test(String(index.psp_qc.age_definition || '')), 'QC PEP age definition must say core height');
    }
    if (index.scanfi_2025_qc) {
      requireTrue(index.scanfi_2025_qc.caps === true, 'QC SCANFI 2025 must use caps=True');
      requireTrue(/invert/i.test(String(index.scanfi_2025_qc.basis_note || '')), 'QC SCANFI 2025 basis note must label the inversion');
    }
    if (index.nfi_knn_qc) {
      requireTrue(/leading-species age/i.test(String(index.nfi_knn_qc.basis_note || '')), 'QC NFI kNN basis note must label leading-species age');
    }
    var overlayKinds = ['psp', 'scanfi_2025', 'nfi_knn'];
    overlayKinds.forEach(function (kind) {
      var summaries = yieldOverlaySummaries(kind);
      var provinces = summaries.map(function (summary) { return summary.province; });
      requireTrue(new Set(provinces).size === provinces.length, 'duplicate ' + kind + ' overlay province');
      summaries.forEach(function (summary) {
        requireTrue(
          typeof summary.path === 'string' && summary.path.indexOf('yield_curves/') === 0 && /\.json$/.test(summary.path),
          kind + ' overlay path is invalid'
        );
        requireTrue(Number.isInteger(summary.count) && summary.count > 0, kind + ' overlay count is invalid');
        requireTrue(/^[0-9a-f]{64}$/.test(String(summary.sha256)), kind + ' overlay hash is invalid');
      });
    });
    validateYieldV2Summary(index);
    validateYieldSaneSummary(index);
    validateYieldCloudFitSummary(index);

    var uids = new Set();
    var provinces = new Set(index.provinces.map(function (province) { return province.code; }));
    index.curves.forEach(function (curve) {
      requireTrue(curve && Number.isInteger(curve.curve_uid), 'yield curve has no integral curve_uid');
      requireTrue(!uids.has(curve.curve_uid), 'duplicate yield curve_uid ' + curve.curve_uid);
      uids.add(curve.curve_uid);
      requireTrue(curve.province && provinces.has(curve.province), 'yield curve has an unknown province');
      requireTrue(curve.tile_id && curve.species && curve.model_id, 'yield curve identity is incomplete');
      requireTrue(curve.transform_style === 'natural_5param', 'yield curve is not natural_5param');
      requireTrue(curve.qc_status === 'pass' || curve.qc_status === 'flag', 'yield curve has an unknown QC status');
      requireTrue(typeof curve.usable === 'boolean', 'yield curve usable flag is not boolean');
      requireTrue(typeof curve.basis_mismatch === 'boolean', 'yield curve basis_mismatch flag is not boolean');
      requireTrue(typeof curve.source_managed_rebuilt === 'boolean', 'yield curve managed-source flag is not boolean');
      requireTrue(typeof curve.source_basis_mismatch === 'boolean', 'yield curve source basis_mismatch flag is not boolean');
      ['raw_cmai', 'raw_cmai_age', 'transformed_cmai', 'transformed_cmai_age', 'peak_age', 'v100', 'donor_distance', 'b1', 'b2', 'b3', 'b4'].forEach(function (field) {
        requireTrue(Number.isFinite(Number(curve[field])), 'yield curve ' + curve.curve_uid + ' has a non-finite ' + field);
      });
      requireTrue(curve.raw_cmai_age >= index.ages[0] && curve.raw_cmai_age <= index.ages[1], 'raw CMAI age is outside the age span');
      requireTrue(curve.transformed_cmai_age >= index.ages[0] && curve.transformed_cmai_age <= index.ages[1], 'transformed CMAI age is outside the age span');
      requireTrue(curve.peak_age >= index.ages[0] && curve.peak_age <= index.ages[1], 'peak age is outside the age span');
      requireTrue(curve.b1 > 0 && curve.b2 > 0 && curve.b3 > 0, 'yield curve has non-positive RSYC coefficients');
    });
  }

  function validateYieldV2Summary(index) {
    var v2 = index.v2;
    requireTrue(v2 && typeof v2 === 'object', 'yield-curve v2 summary is missing');
    requireTrue(v2.schema_version === YIELD_V2_SCHEMA, 'yield-curve v2 schema mismatch');
    requireTrue(v2.artifact === YIELD_V2_ARTIFACT, 'yield-curve v2 artifact mismatch');
    requireTrue(v2.provisional === true, 'yield-curve v2 summary must be provisional');
    requireTrue(
      /^[0-9a-f]{7,40}$/.test(String(v2.core_commit)) && String(v2.core_commit).indexOf('f7a1540') === 0,
      'yield-curve v2 core commit is not the reviewed BC/QC core'
    );
    requireTrue(typeof v2.note === 'string' && /v2 provisional/i.test(v2.note), 'yield-curve v2 provisional note is missing');
    requireTrue(/Not a national yield/i.test(v2.note), 'yield-curve v2 note must disclaim a national yield');
    requireTrue(v2.counts && Number.isInteger(v2.counts.curves) && v2.counts.curves > 0, 'yield-curve v2 total count is invalid');
    ['with_operational_payload', 'without_operational_payload', 'with_ratio_model', 'without_ratio_model'].forEach(function (field) {
      requireTrue(Number.isInteger(v2.counts[field]) && v2.counts[field] >= 0, 'yield-curve v2 ' + field + ' count is invalid');
    });
    requireTrue(
      v2.counts.with_operational_payload + v2.counts.without_operational_payload === v2.counts.curves,
      'yield-curve v2 operational-payload counts do not conserve'
    );
    requireTrue(
      v2.counts.with_ratio_model + v2.counts.without_ratio_model === v2.counts.curves,
      'yield-curve v2 ratio-model counts do not conserve'
    );
    requireTrue(v2.domains && v2.domains.pass && v2.domains.fail && v2.domains.no_model, 'yield-curve v2 domain lists are missing');
    [v2.domains.pass, v2.domains.fail, v2.domains.no_model].forEach(function (list) {
      requireTrue(Array.isArray(list) && list.length > 0, 'yield-curve v2 domain list is empty');
      list.forEach(function (domain) {
        requireTrue(typeof domain === 'string' && domain.length > 0, 'yield-curve v2 domain is malformed');
      });
    });

    var codes = Object.keys(v2.provinces || {});
    requireTrue(codes.length === 2 && codes.indexOf('BC') !== -1 && codes.indexOf('QC') !== -1, 'yield-curve v2 must be BC/QC-only');
    var curves = 0;
    var withPayload = 0;
    var withoutPayload = 0;
    var withRatio = 0;
    var withoutRatio = 0;
    codes.forEach(function (code) {
      var province = v2.provinces[code];
      requireTrue(province && province.province === code, 'yield-curve v2 province identity mismatch for ' + code);
      requireTrue(
        typeof province.path === 'string' &&
        province.path.indexOf('yield_curves/') === 0 &&
        /\.json$/.test(province.path),
        'yield-curve v2 payload path is invalid for ' + code
      );
      requireTrue(Number.isInteger(province.count) && province.count > 0, 'yield-curve v2 count is invalid for ' + code);
      ['with_operational_payload_count', 'without_operational_payload_count', 'with_ratio_model_count', 'without_ratio_model_count'].forEach(function (field) {
        requireTrue(Number.isInteger(province[field]) && province[field] >= 0, 'yield-curve v2 ' + field + ' is invalid for ' + code);
      });
      requireTrue(province.with_operational_payload_count + province.without_operational_payload_count === province.count, 'yield-curve v2 province payload counts do not conserve for ' + code);
      requireTrue(province.with_ratio_model_count + province.without_ratio_model_count === province.count, 'yield-curve v2 province ratio counts do not conserve for ' + code);
      requireTrue(/^[0-9a-f]{64}$/.test(String(province.sha256)), 'yield-curve v2 payload hash is invalid for ' + code);
      curves += province.count;
      withPayload += province.with_operational_payload_count;
      withoutPayload += province.without_operational_payload_count;
      withRatio += province.with_ratio_model_count;
      withoutRatio += province.without_ratio_model_count;
    });
    requireTrue(curves === v2.counts.curves, 'yield-curve v2 province counts do not sum to the total');
    requireTrue(withPayload === v2.counts.with_operational_payload, 'yield-curve v2 operational-payload counts do not sum to the total');
    requireTrue(withoutPayload === v2.counts.without_operational_payload, 'yield-curve v2 non-payload counts do not sum to the total');
    requireTrue(withRatio === v2.counts.with_ratio_model, 'yield-curve v2 ratio-model counts do not sum to the total');
    requireTrue(withoutRatio === v2.counts.without_ratio_model, 'yield-curve v2 no-ratio-model counts do not sum to the total');
  }

  function validateYieldV2StatusPayload(data) {
    requireTrue(data && typeof data === 'object', 'v2 status payload is missing');
    requireTrue(data.schema_version === YIELD_V2_STATUS_SCHEMA, 'v2 status schema mismatch');
    requireTrue(data.artifact === YIELD_V2_STATUS_ARTIFACT, 'v2 status artifact mismatch');
    requireTrue(data.provisional === true, 'v2 status must be provisional');
    requireTrue(data.labels && data.labels.national_yield === false, 'v2 status must reject a national yield');
    var totals = data.counts && data.counts.totals;
    requireTrue(totals && Number.isInteger(totals.curves) && totals.curves > 0, 'v2 status total count is invalid');
    ['modelled', 'operational', 'review_required', 'excluded', 'no_model', 'casebook_pending'].forEach(function (field) {
      requireTrue(Number.isInteger(totals[field]) && totals[field] >= 0, 'v2 status ' + field + ' count is invalid');
    });
    requireTrue(totals.curves === totals.modelled + totals.no_model + totals.casebook_pending, 'v2 status curve counts do not conserve');
    requireTrue(totals.modelled === totals.operational + totals.review_required + totals.excluded, 'v2 status modelled counts do not conserve');
    requireTrue(totals.operational > 0 && totals.review_required > 0, 'v2 status must carry operational and review curves');
    var byProvince = data.counts.by_province;
    requireTrue(byProvince && byProvince.BC && byProvince.QC, 'v2 status province counts are missing');
    ['BC', 'QC'].forEach(function (code) {
      var bucket = byProvince[code];
      requireTrue(bucket.curves === bucket.modelled + bucket.no_model + bucket.casebook_pending, 'v2 status ' + code + ' curve counts do not conserve');
      requireTrue(bucket.modelled === bucket.operational + bucket.review_required + bucket.excluded, 'v2 status ' + code + ' modelled counts do not conserve');
    });
    requireTrue(byProvince.BC.operational === 485 && byProvince.BC.review_required === 0 && byProvince.BC.no_model === 0,
      'BC default must be 485 operational with 0 review and 0 no-model');
    requireTrue(byProvince.QC.operational === 156 && byProvince.QC.review_required === 362 && byProvince.QC.no_model === 156,
      'QC must remain the frozen v4.16 156/362/156 surface');
    var ws4 = data.ws4_119m;
    requireTrue(ws4 && ws4.status === 'not_rerun_for_casebook', 'v2 status WS4 casebook marker is missing');
    requireTrue(ws4.rerun_required === true, 'v2 status WS4 must require a casebook rerun');
    requireTrue(ws4.prior_status === 'stale_not_reused', 'prior WS4 result must be marked stale');
    requireTrue(ws4.references && ws4.references.casebook, 'WS4 casebook reference is missing');
    var casebook = data.casebook;
    requireTrue(casebook && casebook.after_tiers, 'casebook summary is missing');
    var bcCounts = (data.counts.by_province && data.counts.by_province.BC) || {};
    requireTrue(bcCounts.operational === 485, 'default BC operational count must be all 485 evidence-supported curves');
    requireTrue(bcCounts.review_required === 0, 'BC review count must be 0 for the 485 default');
    requireTrue(bcCounts.no_model === 0, 'BC no-model count must be 0 because every BC curve carries a payload');
    requireTrue(casebook.qc_status === 'casebook_pending' || casebook.qc_status === 'qc_casebook_graded', 'QC casebook status is missing');
    requireTrue(data.provinces && data.provinces.BC && data.provinces.QC, 'v2 status province records are missing');
    var recordCount = 0;
    ['BC', 'QC'].forEach(function (code) {
      var records = data.provinces[code].curves;
      requireTrue(records && typeof records === 'object', 'v2 status ' + code + ' records are missing');
      Object.keys(records).forEach(function (uid) {
        var record = records[uid];
        var modelled = record.coverage === 'modelled';
        var missing = record.coverage === 'no_model';
        var pending = record.coverage === 'casebook_pending';
        requireTrue(modelled || missing || pending, 'v2 status ' + code + ' curve ' + uid + ' has an unknown coverage');
        requireTrue(record.disposition === 'operational' || record.disposition === 'review_required' || record.disposition === 'excluded' || record.disposition === 'no_model' || record.disposition === 'casebook_pending', 'v2 status ' + code + ' curve ' + uid + ' has an unknown disposition');
        requireTrue(!missing || record.disposition === 'no_model', 'v2 status ' + code + ' curve ' + uid + ' coverage/disposition mismatch');
        requireTrue(!pending || record.disposition === 'casebook_pending', 'v2 status ' + code + ' curve ' + uid + ' coverage/disposition mismatch');
        requireTrue(!modelled || record.disposition === 'operational' || record.disposition === 'review_required' || record.disposition === 'excluded', 'v2 status ' + code + ' curve ' + uid + ' coverage/disposition mismatch');
        requireTrue(typeof record.reason === 'string' && record.reason.length > 0, 'v2 status ' + code + ' curve ' + uid + ' has no reason');
        recordCount += 1;
      });
    });
    requireTrue(recordCount === totals.curves, 'v2 status record count does not match its total');
    var bcRecords = data.provinces.BC.curves;
    var gradeCounts = { SANE_PSP: 0, LOCAL: 0, VDYP_TSA: 0, TAIL: 0 };
    Object.keys(bcRecords).forEach(function (uid) {
      var record = bcRecords[uid];
      var grade = statusGrade(record);
      requireTrue(Object.prototype.hasOwnProperty.call(gradeCounts, grade), 'BC curve ' + uid + ' carries a non-485 evidence grade: ' + grade);
      requireTrue(record.disposition === 'operational' && record.payload_available === true, 'BC curve ' + uid + ' is not an operational payload curve');
      requireTrue(typeof record.evidence === 'string' && record.evidence.trim() !== '', 'BC curve ' + uid + ' has no evidence');
      requireTrue(typeof record.limit_reason === 'string' && record.limit_reason.trim() !== '', 'BC curve ' + uid + ' has no limit reason');
      gradeCounts[grade] += 1;
    });
    requireTrue(gradeCounts.SANE_PSP === 301 && gradeCounts.LOCAL === 94 &&
      gradeCounts.VDYP_TSA === 90 && gradeCounts.TAIL === 0,
      'BC 485 sane-fixed evidence-grade counts do not match the v4.21 contract');
  }

  function statusGrade(record) {
    return String((record && (record.evidence_grade || record.grade)) || '').toUpperCase();
  }

  function validateYieldSaneSummary(index) {
    var sane = index.sane;
    requireTrue(sane && typeof sane === 'object', 'yield-curve V_sane summary is missing');
    requireTrue(sane.schema_version === YIELD_SANE_SCHEMA, 'yield-curve V_sane schema mismatch');
    requireTrue(sane.artifact === YIELD_SANE_ARTIFACT, 'yield-curve V_sane artifact mismatch');
    requireTrue(sane.default_visible === false, 'yield-curve V_sane must default OFF');
    requireTrue(typeof sane.note === 'string' && /not a production curve/i.test(sane.note), 'yield-curve V_sane production caveat is missing');
    requireTrue(typeof sane.caveat === 'string' && /not production/i.test(sane.caveat), 'yield-curve V_sane caveat is missing');
    var codes = Object.keys(sane.provinces || {});
    requireTrue(codes.length === 2 && codes.indexOf('BC') !== -1 && codes.indexOf('QC') !== -1, 'yield-curve V_sane must be BC/QC-only');
    var anchors = 0;
    var mapped = 0;
    codes.forEach(function (code) {
      var province = sane.provinces[code];
      requireTrue(province && province.province === code, 'yield-curve V_sane province identity mismatch for ' + code);
      requireTrue(
        typeof province.path === 'string' &&
        province.path.indexOf('yield_curves/') === 0 &&
        /\.json$/.test(province.path),
        'yield-curve V_sane payload path is invalid for ' + code
      );
      requireTrue(Number.isInteger(province.count) && province.count > 0, 'yield-curve V_sane count is invalid for ' + code);
      requireTrue(Number.isInteger(province.anchor_count) && province.anchor_count === province.count, 'yield-curve V_sane anchor count mismatch for ' + code);
      requireTrue(Number.isInteger(province.mapped_curve_count) && province.mapped_curve_count >= 1, 'yield-curve V_sane mapped count is invalid for ' + code);
      requireTrue(province.volume_basis === 'total', 'yield-curve V_sane basis must be total for ' + code);
      requireTrue(typeof province.age_definition === 'string' && province.age_definition.length > 0, 'yield-curve V_sane age definition is missing for ' + code);
      requireTrue(/^[0-9a-f]{64}$/.test(String(province.sha256)), 'yield-curve V_sane payload hash is invalid for ' + code);
      anchors += province.anchor_count;
      mapped += province.mapped_curve_count;
    });
    requireTrue(sane.counts && sane.counts.anchors === anchors, 'yield-curve V_sane anchor totals do not conserve');
    requireTrue(sane.counts.mapped_curves === mapped, 'yield-curve V_sane mapped totals do not conserve');
  }

  function validateYieldCloudFitSummary(index) {
    var cloud = index.cloud_fit;
    requireTrue(cloud && typeof cloud === 'object', 'yield-curve cloud-fit summary is missing');
    requireTrue(cloud.schema_version === 'yield-curves/cloud-fit/1', 'yield-curve cloud-fit schema mismatch');
    requireTrue(cloud.artifact === 'ui_yield_curves_cloud_fit_bc_v1', 'yield-curve cloud-fit artifact mismatch');
    requireTrue(cloud.province === 'BC', 'yield-curve cloud-fit summary must be BC-only');
    requireTrue(
      typeof cloud.path === 'string' && cloud.path.indexOf('yield_curves/') === 0 && /\.json$/.test(cloud.path),
      'yield-curve cloud-fit payload path is invalid'
    );
    requireTrue(Number.isInteger(cloud.count) && cloud.count === 116, 'yield-curve cloud-fit count is invalid');
    requireTrue(Number.isInteger(cloud.assessed) && cloud.assessed > 0, 'yield-curve cloud-fit assessed count is invalid');
    requireTrue(cloud.group_mismatch === 38, 'yield-curve cloud-fit group-mismatch count is invalid');
    requireTrue(cloud.tile_fit && Number.isInteger(cloud.tile_fit.good) && Number.isInteger(cloud.tile_fit.poor), 'yield-curve tile-fit counts are missing');
    requireTrue(cloud.species_match && Number.isInteger(cloud.species_match.exact) && Number.isInteger(cloud.species_match.group), 'yield-curve species-match counts are missing');
    requireTrue(cloud.bec_match && Number.isInteger(cloud.bec_match.high), 'yield-curve BEC-match counts are missing');
    requireTrue(/^[0-9a-f]{64}$/.test(String(cloud.sha256)), 'yield-curve cloud-fit payload hash is invalid');
  }

  function validateYieldCloudFitPayload(data, summary) {
    requireTrue(data && typeof data === 'object', 'cloud-fit payload is missing');
    requireTrue(data.schema_version === 'yield-curves/cloud-fit/1', 'cloud-fit payload schema mismatch');
    requireTrue(data.artifact === 'ui_yield_curves_cloud_fit_bc_v1', 'cloud-fit payload artifact mismatch');
    requireTrue(data.province === 'BC', 'cloud-fit payload province mismatch');
    requireTrue(data.count === summary.count, 'cloud-fit payload count mismatch');
    requireTrue(data.metadata && data.metadata.not_a_model_change === true, 'cloud-fit not-a-model-change label is missing');
    requireTrue(data.curves && typeof data.curves === 'object', 'cloud-fit curves are missing');
    var uids = Object.keys(data.curves);
    requireTrue(uids.length === data.count, 'cloud-fit curve count does not match its payload');
    var mismatch = 0;
    uids.forEach(function (uid) {
      var record = data.curves[uid];
      var context = 'cloud-fit curve ' + uid;
      requireTrue(record && Number.isInteger(record.curve_uid) && String(record.curve_uid) === String(uid), context + ' identity mismatch');
      requireTrue(record.psp_groups && Array.isArray(record.psp_groups), context + ' PSP groups are missing');
      requireTrue(record.tile_fit === 'good' || record.tile_fit === 'mixed' || record.tile_fit === 'poor' || record.tile_fit === 'not_assessed', context + ' tile fit is invalid');
      requireTrue(record.bec_match === 'high' || record.bec_match === 'mixed' || record.bec_match === 'low' || record.bec_match === 'not_assessed', context + ' BEC match is invalid');
      requireTrue(record.species_match === 'exact' || record.species_match === 'group', context + ' species match is invalid');
      requireTrue(typeof record.group_mismatch === 'boolean', context + ' mismatch flag is missing');
      if (record.group_mismatch) mismatch += 1;
      if (record.tile_fit !== 'not_assessed') {
        requireTrue(Number.isFinite(Number(record.tile_fit_detail.median_abs_log_bias)), context + ' tile-fit bias is missing');
        requireTrue(Number.isFinite(Number(record.tile_fit_detail.in_iqr_share)), context + ' tile-fit IQR is missing');
      }
    });
    requireTrue(mismatch === 38, 'cloud-fit payload does not carry 38 group-mismatch curves');
  }

  function validateYieldSanePayload(data, summary) {
    var yc = state.yieldCurves;
    requireTrue(data && typeof data === 'object', 'V_sane payload is missing');
    requireTrue(data.schema_version === YIELD_SANE_SCHEMA, 'V_sane payload schema mismatch');
    requireTrue(data.artifact === YIELD_SANE_ARTIFACT, 'V_sane payload artifact mismatch');
    requireTrue(data.province === summary.province, 'V_sane payload province mismatch');
    requireTrue(data.volume_basis === 'total', 'V_sane payload basis must be total');
    requireTrue(data.age_definition === summary.age_definition, 'V_sane payload age definition mismatch');
    requireTrue(Array.isArray(data.ages) && data.ages[0] === 1 && data.ages[1] === 200, 'V_sane payload age span mismatch');
    requireTrue(Number.isInteger(data.count) && data.count === summary.count, 'V_sane payload count mismatch');
    requireTrue(data.metadata && data.metadata.not_production === true, 'V_sane payload production caveat is missing');
    requireTrue(Array.isArray(data.metadata.caveats) && data.metadata.caveats.length > 0, 'V_sane payload caveats are missing');
    requireTrue(Array.isArray(data.anchors) && data.anchors.length === data.count, 'V_sane anchor count does not match its payload');
    var ids = new Set();
    data.anchors.forEach(function (anchor) {
      var context = 'V_sane anchor ' + (anchor && anchor.anchor_id);
      requireTrue(anchor && typeof anchor === 'object', 'V_sane anchor is malformed');
      requireTrue(typeof anchor.anchor_id === 'string' && anchor.anchor_id.length > 0, 'V_sane anchor has no id');
      requireTrue(!ids.has(anchor.anchor_id), 'duplicate V_sane anchor ' + anchor.anchor_id);
      ids.add(anchor.anchor_id);
      requireTrue(typeof anchor.level === 'string' && anchor.level.length > 0, context + ' has no level');
      requireTrue(typeof anchor.domain === 'string' && anchor.domain.length > 0, context + ' has no domain');
      requireTrue(typeof anchor.group === 'string' && anchor.group.length > 0, context + ' has no group');
      requireTrue(anchor.domain_level === true, context + ' must be domain-level');
      requireTrue(anchor.volume_basis === 'total', context + ' must use the total basis');
      requireTrue(anchor.coefficients && typeof anchor.coefficients === 'object', context + ' has no coefficients');
      requireTrue(Array.isArray(anchor.ages) && anchor.ages.length === 200 && anchor.ages[0] === 1 && anchor.ages[199] === 200, context + ' age span is invalid');
      requireTrue(Array.isArray(anchor.v_sane) && anchor.v_sane.length === 200, context + ' v_sane is not 200 ages');
      anchor.v_sane.forEach(function (value) {
        requireTrue(Number.isFinite(value) && value >= 0, context + ' v_sane volume is invalid');
      });
      requireTrue(Array.isArray(anchor.observed), context + ' observed bins are missing');
      anchor.observed.forEach(function (bin) {
        requireTrue(Number.isFinite(bin.age) && bin.age > 0, context + ' observed age is invalid');
        requireTrue(Number.isFinite(bin.median) && bin.median >= 0, context + ' observed median is invalid');
        requireTrue(Number.isFinite(bin.p25) && Number.isFinite(bin.p75) && bin.p25 <= bin.median && bin.median <= bin.p75, context + ' observed IQR is invalid');
        requireTrue(Number.isInteger(bin.n) && bin.n >= 1, context + ' observed n is invalid');
      });
      ['v100', 'peak', 'peak_age', 'cmai', 'cmai_age', 'r2', 'n_obs', 'n_bins'].forEach(function (field) {
        requireTrue(Number.isFinite(Number(anchor[field])), context + ' has a non-finite ' + field);
      });
      requireTrue(anchor.peak_age >= 1 && anchor.peak_age <= 200, context + ' peak age is outside 1-200');
      requireTrue(anchor.cmai_age >= 1 && anchor.cmai_age <= 200, context + ' CMAI age is outside 1-200');
      requireTrue(['ok', 'monotone', 'thin', 'unstable', 'flagged'].indexOf(anchor.quality) !== -1, context + ' has an unknown quality');
      requireTrue(typeof anchor.thin === 'boolean' && typeof anchor.failed === 'boolean', context + ' flags are not boolean');
      requireTrue(anchor.line_style === 'solid' || anchor.line_style === 'dashed', context + ' line style is invalid');
      requireTrue(typeof anchor.source === 'string' && anchor.source.length > 0, context + ' has no source');
      requireTrue(typeof anchor.age_definition === 'string' && anchor.age_definition.length > 0, context + ' has no age definition');
      requireTrue(anchor.portal && Array.isArray(anchor.portal.matched_curve_uids), context + ' portal mapping is missing');
      requireTrue(Array.isArray(anchor.portal.matched_tiles), context + ' matched tiles are missing');
      anchor.portal.matched_curve_uids.forEach(function (uid) {
        requireTrue(Number.isInteger(uid), context + ' matched curve_uid is not integral');
      });
    });
  }

  function validateYieldV2Payload(data, code) {
    var yc = state.yieldCurves;
    var summary = yc.index.v2.provinces[code];
    requireTrue(data && typeof data === 'object', 'v2 payload for ' + code + ' is missing');
    requireTrue(data.schema_version === YIELD_V2_SCHEMA, 'v2 payload schema mismatch for ' + code);
    requireTrue(data.artifact === YIELD_V2_ARTIFACT, 'v2 payload artifact mismatch for ' + code);
    requireTrue(data.province === code, 'v2 payload province mismatch for ' + code);
    requireTrue(data.provisional === true, 'v2 payload must be provisional for ' + code);
    requireTrue(data.metadata && data.metadata.core_commit === yc.index.v2.core_commit, 'v2 payload core commit mismatch for ' + code);
    requireTrue(data.metadata.note === yc.index.v2.note, 'v2 payload note mismatch for ' + code);
    requireTrue(Array.isArray(data.ages) && data.ages[0] === 1 && data.ages[1] === 200, 'v2 payload age span mismatch for ' + code);
    requireTrue(Number.isInteger(data.count) && data.count === summary.count, 'v2 payload count mismatch for ' + code);
    requireTrue(data.counts && data.counts.with_operational_payload === summary.with_operational_payload_count, 'v2 payload operational-payload count mismatch for ' + code);
    requireTrue(data.counts.without_operational_payload === summary.without_operational_payload_count, 'v2 payload non-operational count mismatch for ' + code);
    requireTrue(data.counts.with_ratio_model === summary.with_ratio_model_count, 'v2 payload ratio-model count mismatch for ' + code);
    requireTrue(data.counts.without_ratio_model === summary.without_ratio_model_count, 'v2 payload no-ratio-model count mismatch for ' + code);
    requireTrue(data.curves && typeof data.curves === 'object', 'v2 payload curves are missing for ' + code);
    var uids = Object.keys(data.curves);
    requireTrue(uids.length === data.count, 'v2 payload curve object does not match its count for ' + code);

    var withRatioModel = 0;
    var withOperationalPayload = 0;
    uids.forEach(function (uid) {
      var curve = data.curves[uid];
      var context = 'v2 curve ' + uid + ' (' + code + ')';
      requireTrue(curve && Number.isInteger(curve.curve_uid) && String(curve.curve_uid) === String(uid), context + ' has a malformed curve_uid');
      requireTrue(typeof curve.domain === 'string' && curve.domain.length > 0, context + ' has no domain');
      requireTrue(typeof curve.group === 'string' && curve.group.length > 0, context + ' has no group');
      requireTrue(typeof curve.tile_id === 'string' && curve.tile_id.length > 0, context + ' has no tile');
      requireTrue(typeof curve.species === 'string' && curve.species.length > 0, context + ' has no species');
      requireTrue(typeof curve.model_id === 'string' && curve.model_id.length > 0, context + ' has no model id');
      requireTrue(
        ['ok', 'thin', 'fail', 'no_ratio_model'].indexOf(curve.quality) !== -1,
        context + ' has an unknown quality'
      );
      requireTrue(Array.isArray(curve.raw) && curve.raw.length === 200, context + ' raw array is not 200 ages');
      curve.raw.forEach(function (value) {
        requireTrue(Number.isFinite(value) && value >= 0, context + ' raw volume is invalid');
      });
      requireTrue(Array.isArray(curve.modes), context + ' mode availability is missing');
      requireTrue(Array.isArray(curve.age_range) && curve.age_range[0] === 1 && curve.age_range[1] === 200, context + ' age range is invalid');
      if (curve.quality !== 'no_ratio_model') {
        withRatioModel += 1;
      }
      if (curve.quality === 'no_ratio_model' || curve.modes.length === 0) {
        requireTrue(curve.modes.length === 0, context + ' no-payload curve claims a mode');
        requireTrue(curve.v2_potential === null && curve.v2_landscape === null, context + ' no-payload curve carries v2 volume');
        requireTrue(curve.r100 === null, context + ' no-payload curve carries an R100');
        return;
      }
      withOperationalPayload += 1;
      requireTrue(curve.modes.indexOf('potential') !== -1 && curve.modes.indexOf('landscape') !== -1, context + ' modes are incomplete');
      requireTrue(Number.isFinite(curve.r100) && curve.r100 > 0, context + ' R100 is invalid');
      requireTrue(Number.isInteger(curve.anchor_age) && curve.anchor_age === 100, context + ' anchor age is invalid');
      ['v2_potential', 'v2_landscape'].forEach(function (field) {
        requireTrue(Array.isArray(curve[field]) && curve[field].length === 200, context + ' ' + field + ' is not 200 ages');
        curve[field].forEach(function (value) {
          requireTrue(Number.isFinite(value) && value >= 0, context + ' ' + field + ' volume is invalid');
        });
      });
    });
    requireTrue(withOperationalPayload === data.counts.with_operational_payload, 'v2 payload operational arrays do not conserve for ' + code);
    requireTrue(withRatioModel === data.counts.with_ratio_model, 'v2 payload ratio-model arrays do not conserve for ' + code);
  }

  function validateYieldProvince(data, code) {
    var yc = state.yieldCurves;
    var province = yc.index.provinces.filter(function (item) { return item.code === code; })[0];
    requireTrue(province, 'yield-curve province ' + code + ' is not in the index');
    requireTrue(data && data.schema_version === 'yield-curves/1', 'yield province schema mismatch');
    requireTrue(data.artifact === 'ui_yield_curves_v1', 'yield province artifact mismatch');
    requireTrue(data.province === code, 'yield province code mismatch');
    requireTrue(Number.isInteger(data.count) && data.count === province.curve_count, 'yield province count mismatch');
    requireTrue(data.curves && typeof data.curves === 'object', 'yield province curves are missing');
    var keys = Object.keys(data.curves);
    requireTrue(keys.length === data.count, 'yield province curve object does not match its count');
    var expectedAges = yc.ageMax - yc.ageMin + 1;
    keys.forEach(function (uid) {
      var meta = yc.byUid.get(uid);
      requireTrue(meta && meta.province === code, 'yield province carries an unknown curve ' + uid);
      var curve = data.curves[uid];
      requireTrue(curve && Array.isArray(curve.raw) && Array.isArray(curve.transformed), 'yield curve ' + uid + ' is missing a basis');
      ['raw', 'transformed'].forEach(function (basis) {
        var points = curve[basis];
        requireTrue(points.length === expectedAges, 'yield curve ' + uid + ' ' + basis + ' does not cover the age span');
        for (var i = 0; i < points.length; i += 1) {
          var point = points[i];
          requireTrue(Array.isArray(point) && point.length === 2, 'yield curve ' + uid + ' has a malformed point');
          requireTrue(point[0] === yc.ageMin + i, 'yield curve ' + uid + ' has a non-sequential age');
          requireTrue(Number.isFinite(point[1]) && point[1] >= 0, 'yield curve ' + uid + ' has an invalid volume');
          requireTrue(Math.abs(point[1] * 10 - Math.round(point[1] * 10)) < 1e-6, 'yield curve ' + uid + ' is not rounded to 0.1');
        }
      });
    });
  }

  function validateYieldPsp(data, summary) {
    var yc = state.yieldCurves;
    requireTrue(data && typeof data === 'object', 'PSP payload is missing');
    requireTrue(data.schema_version === yc.index.schema_version, 'PSP payload schema mismatch');
    requireTrue(data.artifact === summary.artifact, 'PSP payload artifact mismatch');
    requireTrue(data.province === summary.province, 'PSP payload province mismatch');
    requireTrue(data.labels && data.labels.observed === true, 'PSP observed label is missing');
    requireTrue(data.basis === summary.basis, 'PSP basis mismatch');
    requireTrue(data.basis_note === summary.basis_note, 'PSP basis note mismatch');
    requireTrue(data.source === summary.source, 'PSP source mismatch');
    requireTrue(data.source_csv === summary.source_csv, 'PSP source CSV mismatch');
    requireTrue(data.source_sha256 === summary.source_sha256, 'PSP source hash mismatch');
    requireTrue(Number.isInteger(data.count) && data.count === summary.count, 'PSP count mismatch');
    requireTrue(Number.isInteger(data.tile_count) && data.tile_count === summary.tile_count, 'PSP tile count mismatch');
    requireTrue(Number.isInteger(data.eligible_rows) && data.eligible_rows >= data.count, 'PSP eligible count mismatch');
    requireTrue(Number.isInteger(data.source_rows) && data.source_rows >= data.eligible_rows, 'PSP source row count is invalid');
    requireTrue(Number.isInteger(data.excluded_rows) && data.excluded_rows >= 0, 'PSP exclusion count is invalid');
    if (data.province !== 'QC') {
      requireTrue(data.eligible_rows === data.count, 'PSP eligible count mismatch');
      requireTrue(data.excluded_rows === data.source_rows - data.count, 'PSP exclusion count mismatch');
    }
    requireTrue(
      Array.isArray(data.ages) && data.ages[0] === summary.ages[0] && data.ages[1] === summary.ages[1],
      'PSP age span mismatch'
    );
    requireTrue(
      Array.isArray(data.mature_ages) &&
      data.mature_ages[0] === summary.mature_ages[0] &&
      data.mature_ages[1] === summary.mature_ages[1],
      'PSP mature age span mismatch'
    );
    requireTrue(data.fallback_min_points === summary.fallback_min_points, 'PSP fallback threshold mismatch');
    requireTrue(Number(data.envelope_ratio) === Number(summary.envelope_ratio), 'PSP envelope ratio mismatch');
    requireTrue(Array.isArray(data.tiles) && data.tiles.length === summary.tile_count, 'PSP tile payload is incomplete');
    requireTrue(Array.isArray(data.points) && data.points.length === data.count, 'PSP point count does not match its payload');

    var tileById = new Map();
    data.tiles.forEach(function (tile) {
      requireTrue(tile && typeof tile === 'object', 'PSP tile row is malformed');
      requireTrue(typeof tile.tile_id === 'string' && tile.tile_id.length > 0, 'PSP tile row has no tile_id');
      requireTrue(!tileById.has(tile.tile_id), 'duplicate PSP tile ' + tile.tile_id);
      requireTrue(Number.isInteger(tile.count) && tile.count >= 0, 'PSP tile ' + tile.tile_id + ' count is invalid');
      requireTrue(
        Number.isInteger(tile.mature_count) && tile.mature_count >= 0 && tile.mature_count <= tile.count,
        'PSP tile ' + tile.tile_id + ' mature count is invalid'
      );
      requireTrue(
        tile.mature_median_m3ha === null ||
        (Number.isFinite(tile.mature_median_m3ha) && tile.mature_median_m3ha >= 0),
        'PSP tile ' + tile.tile_id + ' mature median is invalid'
      );
      requireTrue(
        (tile.mature_count === 0) === (tile.mature_median_m3ha === null),
        'PSP tile ' + tile.tile_id + ' mature median does not match its count'
      );
      requireTrue(tile.groups && typeof tile.groups === 'object', 'PSP tile ' + tile.tile_id + ' groups are missing');
      tileById.set(tile.tile_id, { meta: tile, count: 0, groups: {} });
    });

    var seenVisits = new Set();
    data.points.forEach(function (point, index) {
      var context = 'PSP point ' + index;
      requireTrue(point && typeof point === 'object', context + ' is malformed');
      requireTrue(typeof point.plot_id === 'string' && point.plot_id.length > 0, context + ' has no plot_id');
      requireTrue(Number.isInteger(point.visit) && point.visit >= 1, context + ' has an invalid visit');
      var visitKey = point.plot_id + '|' + point.visit;
      requireTrue(!seenVisits.has(visitKey), 'duplicate PSP visit ' + visitKey);
      seenVisits.add(visitKey);
      requireTrue(typeof point.tile_id === 'string' && tileById.has(point.tile_id), context + ' has an unknown tile');
      requireTrue(typeof point.bec === 'string' && point.bec.length > 0, context + ' has no BEC label');
      requireTrue(typeof point.species === 'string' && point.species.length > 0, context + ' has no species');
      requireTrue(typeof point.group === 'string' && point.group.length > 0, context + ' has no species group');
      requireTrue(
        Number.isFinite(point.age) && point.age >= data.ages[0] && point.age <= data.ages[1],
        context + ' has an age outside the payload span'
      );
      if (data.province === 'QC') {
        requireTrue(Number.isFinite(point.volume_total) && point.volume_total >= 0, context + ' has an invalid total volume');
        requireTrue(
          point.volume_merch === null || (Number.isFinite(point.volume_merch) && point.volume_merch >= 0),
          context + ' has an invalid merchantable volume'
        );
        requireTrue(typeof point.dom_bio === 'string' && point.dom_bio.length > 0, context + ' has no dom_bio label');
        requireTrue(
          point.n_trees === null || (Number.isInteger(point.n_trees) && point.n_trees >= 0),
          context + ' has an invalid tree count'
        );
      } else {
        requireTrue(typeof point.tsa === 'string' && point.tsa.length > 0, context + ' has no TSA');
        requireTrue(Number.isFinite(point.volume_wsV) && point.volume_wsV >= 0, context + ' has an invalid whole-stem volume');
        ['volume_mer', 'volume_dwb'].forEach(function (field) {
          requireTrue(
            point[field] === null || (Number.isFinite(point[field]) && point[field] >= 0),
            context + ' has an invalid ' + field
          );
        });
        requireTrue(Number.isInteger(point.n_trees) && point.n_trees >= 0, context + ' has an invalid tree count');
      }

      var bucket = tileById.get(point.tile_id);
      bucket.count += 1;
      bucket.groups[point.group] = (bucket.groups[point.group] || 0) + 1;
    });

    var total = 0;
    tileById.forEach(function (bucket) {
      var meta = bucket.meta;
      requireTrue(bucket.count === meta.count, 'PSP tile ' + meta.tile_id + ' point count does not conserve');
      var summed = 0;
      Object.keys(meta.groups).forEach(function (group) {
        requireTrue(Number.isInteger(meta.groups[group]) && meta.groups[group] >= 0, 'PSP tile ' + meta.tile_id + ' group count is invalid');
        requireTrue((bucket.groups[group] || 0) === meta.groups[group], 'PSP tile ' + meta.tile_id + ' group count does not conserve');
        summed += meta.groups[group];
      });
      requireTrue(summed === meta.count, 'PSP tile ' + meta.tile_id + ' group counts do not sum to its total');
      total += bucket.count;
    });
    requireTrue(total === data.count, 'PSP tile totals do not sum to the payload count');
  }

  function validateYieldNfi(data, summary) {
    var yc = state.yieldCurves;
    requireTrue(data && typeof data === 'object', 'NFI kNN payload is missing');
    requireTrue(data.schema_version === yc.index.schema_version, 'NFI kNN payload schema mismatch');
    requireTrue(data.artifact === summary.artifact, 'NFI kNN payload artifact mismatch');
    requireTrue(data.province === summary.province, 'NFI kNN payload province mismatch');
    requireTrue(data.species === 'all species', 'NFI kNN payload must be all species');
    requireTrue(data.basis && data.basis.plotted === 'total', 'NFI kNN plotted basis must be total');
    requireTrue(data.basis_note === summary.basis_note, 'NFI kNN basis note mismatch');
    requireTrue(data.vintage === summary.vintage, 'NFI kNN vintage mismatch');
    requireTrue(data.resolution_m === summary.resolution_m, 'NFI kNN resolution mismatch');
    requireTrue(Number.isInteger(data.count) && data.count === summary.count, 'NFI kNN count mismatch');
    requireTrue(Number.isInteger(data.tile_count) && data.tile_count === summary.tile_count, 'NFI kNN tile count mismatch');
    var dataProvinceTiles = Number.isInteger(data.province_tile_count) ? data.province_tile_count : data.bc_tile_count;
    var summaryProvinceTiles = Number.isInteger(summary.province_tile_count) ? summary.province_tile_count : summary.bc_tile_count;
    requireTrue(
      Number.isInteger(dataProvinceTiles) && dataProvinceTiles >= data.tile_count && dataProvinceTiles === summaryProvinceTiles,
      'NFI kNN province tile count mismatch'
    );
    requireTrue(Number.isInteger(data.valid_pixel_count) && data.valid_pixel_count === summary.valid_pixel_count, 'NFI kNN valid pixel count mismatch');
    requireTrue(
      Array.isArray(data.ages) && data.ages[0] === summary.ages[0] && data.ages[1] === summary.ages[1],
      'NFI kNN age span mismatch'
    );
    requireTrue(data.sample && data.sample.seed === summary.sample.seed, 'NFI kNN sample seed mismatch');
    requireTrue(data.sample.per_stratum === summary.sample.per_stratum, 'NFI kNN sample cap mismatch');
    requireTrue(Array.isArray(data.tiles) && data.tiles.length === data.tile_count, 'NFI kNN tile payload is incomplete');
    requireTrue(Array.isArray(data.strata) && data.strata.length > 0, 'NFI kNN stratum payload is missing');
    requireTrue(Array.isArray(data.points) && data.points.length === data.count, 'NFI kNN point count does not match its payload');
    requireTrue(data.landcover && data.landcover.threshold_pct === 25 && typeof data.landcover.mask === 'string', 'NFI kNN forest-mask metadata is missing');
    requireTrue(Number.isInteger(data.unmasked_valid_pixel_count) && data.unmasked_valid_pixel_count >= data.valid_pixel_count, 'NFI kNN unmasked pixel count is invalid');
    requireTrue(Number.isInteger(data.excluded_nonforest_pixel_count) && data.excluded_nonforest_pixel_count >= 0, 'NFI kNN non-forest exclusion count is invalid');

    var tileById = new Map();
    data.tiles.forEach(function (tile) {
      requireTrue(tile && typeof tile.tile_id === 'string' && tile.tile_id.length > 0, 'NFI kNN tile row has no tile_id');
      requireTrue(!tileById.has(tile.tile_id), 'duplicate NFI kNN tile ' + tile.tile_id);
      requireTrue(Number.isInteger(tile.count) && tile.count >= 0, 'NFI kNN tile ' + tile.tile_id + ' count is invalid');
      requireTrue(Number.isInteger(tile.valid_pixels) && tile.valid_pixels >= tile.count, 'NFI kNN tile ' + tile.tile_id + ' valid pixel count is invalid');
      tileById.set(tile.tile_id, { meta: tile, count: 0 });
    });

    data.points.forEach(function (point, index) {
      var context = 'NFI kNN point ' + index;
      requireTrue(point && typeof point === 'object', context + ' is malformed');
      requireTrue(typeof point.tile_id === 'string' && tileById.has(point.tile_id), context + ' has an unknown tile');
      requireTrue(Number.isFinite(point.age) && point.age >= 1 && point.age <= 250, context + ' has an age outside 1-250');
      requireTrue(Number.isFinite(point.vol_total) && point.vol_total >= 0, context + ' has an invalid total volume');
      requireTrue(Number.isFinite(point.vol_merch) && point.vol_merch >= 0, context + ' has an invalid merchantable volume');
      requireTrue(typeof point.vol_total === 'number' && typeof point.vol_merch === 'number', context + ' does not keep total and merchantable volume separate');
      requireTrue(point.forest === true, context + ' is not flagged as forest');
      requireTrue(Number.isFinite(point.treed_pct) && point.treed_pct >= 25 && point.treed_pct <= 100, context + ' has an invalid treed percentage');
      requireTrue(Number.isFinite(point.x) && Number.isFinite(point.y), context + ' has invalid coordinates');
      requireTrue(Number.isInteger(point.row) && point.row >= 0, context + ' has an invalid source row');
      requireTrue(Number.isInteger(point.col) && point.col >= 0, context + ' has an invalid source column');
      tileById.get(point.tile_id).count += 1;
    });

    var total = 0;
    tileById.forEach(function (bucket) {
      requireTrue(bucket.count === bucket.meta.count, 'NFI kNN tile ' + bucket.meta.tile_id + ' point count does not conserve');
      total += bucket.count;
    });
    requireTrue(total === data.count, 'NFI kNN tile totals do not sum to the payload count');

    var strataTotal = 0;
    data.strata.forEach(function (stratum) {
      requireTrue(typeof stratum.tile_id === 'string' && tileById.has(stratum.tile_id), 'NFI kNN stratum has an unknown tile');
      requireTrue(Number.isInteger(stratum.sampled_points) && stratum.sampled_points >= 0, 'NFI kNN stratum sample count is invalid');
      requireTrue(stratum.sampled_points <= data.sample.per_stratum, 'NFI kNN stratum exceeds the sample cap');
      requireTrue(stratum.sampled_points <= stratum.available_pixels, 'NFI kNN stratum sample exceeds available pixels');
      strataTotal += stratum.sampled_points;
    });
    requireTrue(strataTotal === data.count, 'NFI kNN stratum counts do not sum to the payload count');
  }

  function validateYieldScanfi(data, summary) {
    var yc = state.yieldCurves;
    requireTrue(data && typeof data === 'object', 'SCANFI 2025 payload is missing');
    requireTrue(data.schema_version === yc.index.schema_version, 'SCANFI 2025 payload schema mismatch');
    requireTrue(data.artifact === summary.artifact, 'SCANFI 2025 payload artifact mismatch');
    requireTrue(data.province === summary.province, 'SCANFI 2025 payload province mismatch');
    requireTrue(data.model && data.model.caps === true, 'SCANFI 2025 payload must use caps=True');
    requireTrue(data.model.bounds_m3ha && data.model.bounds_m3ha.length === 2, 'SCANFI 2025 inversion bounds are missing');
    requireTrue(data.resolution_m === summary.resolution_m, 'SCANFI 2025 resolution mismatch');
    requireTrue(data.vintage === summary.vintage, 'SCANFI 2025 vintage mismatch');
    requireTrue(data.basis && data.basis.plotted === 'total', 'SCANFI 2025 plotted basis must be total');
    requireTrue(data.basis_note === summary.basis_note, 'SCANFI 2025 basis note mismatch');
    requireTrue(typeof data.knn_caveat === 'string' && data.knn_caveat.length > 0, 'SCANFI 2025 kNN caveat is missing');
    requireTrue(Number.isInteger(data.count) && data.count === summary.count, 'SCANFI 2025 count mismatch');
    requireTrue(Number.isInteger(data.tile_count) && data.tile_count === summary.tile_count, 'SCANFI 2025 tile count mismatch');
    requireTrue(
      Array.isArray(data.ages) && data.ages[0] === summary.ages[0] && data.ages[1] === summary.ages[1],
      'SCANFI 2025 age span mismatch'
    );
    requireTrue(Array.isArray(data.tiles) && data.tiles.length === data.tile_count, 'SCANFI 2025 tile payload is incomplete');
    requireTrue(Array.isArray(data.points) && data.points.length === data.count, 'SCANFI 2025 point count does not match its payload');
    requireTrue(data.counts && Number.isInteger(data.counts.input_rows), 'SCANFI 2025 input-row count is missing');
    requireTrue(Number.isInteger(data.counts.unknown_ecozone) && data.counts.unknown_ecozone >= 0, 'SCANFI 2025 unknown-ecozone count is invalid');
    requireTrue(data.counts.converged === data.count, 'SCANFI 2025 converged count does not match the payload');
    requireTrue(Number.isInteger(data.counts.non_converged) && data.counts.non_converged >= 0, 'SCANFI 2025 non-converged count is invalid');
    requireTrue(data.counts.payload_rows === data.count, 'SCANFI 2025 payload-row count does not match');
    requireTrue(data.round_trip_agb && Number.isFinite(data.round_trip_agb.max_abs_rel_error), 'SCANFI 2025 round-trip diagnostics are missing');
    requireTrue(data.round_trip_agb.max_abs_rel_error <= data.round_trip_agb.tolerance, 'SCANFI 2025 round-trip error exceeds tolerance');
    requireTrue(data.caps_sensitivity && data.caps_sensitivity.subset_size > 0, 'SCANFI 2025 caps sensitivity is missing');
    requireTrue(data.validation && data.validation.primary_basis === 'merchantable', 'SCANFI 2025 validation basis is invalid');
    requireTrue(data.validation.primary_comparison === 'age_shifted', 'SCANFI 2025 validation comparison is invalid');
    requireTrue(Number.isFinite(data.validation.age_shifted.median_ratio), 'SCANFI 2025 validation ratio is invalid');
    requireTrue(data.validation.reference_frame && typeof data.validation.reference_frame === 'object', 'SCANFI 2025 reference-frame metadata is missing');
    var previousShifted = data.validation.reference_frame.previous_age_shifted_median_ratio;
    requireTrue(
      previousShifted === null || previousShifted === undefined || Number.isFinite(previousShifted),
      'SCANFI 2025 previous-frame ratio is invalid'
    );
    [['psp_vs_knn_same_age', data.validation.psp_vs_knn_same_age],
      ['psp_vs_knn_age_shifted', data.validation.psp_vs_knn_age_shifted]].forEach(function (pair) {
      var value = pair[1] && pair[1].median_ratio;
      requireTrue(
        pair[1] && (value === null || value === undefined || Number.isFinite(value)),
        'SCANFI 2025 ' + pair[0] + ' comparison is invalid'
      );
    });
    requireTrue(data.species_mapping && data.species_mapping.broadleaf && data.species_mapping.otherConiferous, 'SCANFI 2025 generic species mappings are missing');
    requireTrue(data.ecozone_mapping && data.ecozone_mapping.by_name, 'SCANFI 2025 ecozone mapping is missing');
    requireTrue(data.source_hashes && data.source_hashes.sample_csv && /^[0-9a-f]{64}$/.test(String(data.source_hashes.sample_csv.sha256)), 'SCANFI 2025 sample hash is invalid');
    requireTrue(data.source_hashes.parameters && data.source_hashes.parameters.B3, 'SCANFI 2025 parameter hashes are missing');

    var tileById = new Map();
    data.tiles.forEach(function (tile) {
      requireTrue(tile && typeof tile.tile_id === 'string' && tile.tile_id.length > 0, 'SCANFI 2025 tile row has no tile_id');
      requireTrue(!tileById.has(tile.tile_id), 'duplicate SCANFI 2025 tile ' + tile.tile_id);
      requireTrue(Number.isInteger(tile.count) && tile.count >= 0, 'SCANFI 2025 tile ' + tile.tile_id + ' count is invalid');
      tileById.set(tile.tile_id, { meta: tile, count: 0 });
    });
    data.points.forEach(function (point, index) {
      var context = 'SCANFI 2025 point ' + index;
      requireTrue(point && typeof point === 'object', context + ' is malformed');
      requireTrue(typeof point.tile_id === 'string' && tileById.has(point.tile_id), context + ' has an unknown tile');
      requireTrue(Number.isInteger(point.age) && point.age >= 1 && point.age <= 250, context + ' has an age outside 1-250');
      requireTrue(Number.isFinite(point.biomass_t_ha) && point.biomass_t_ha >= 0, context + ' has an invalid biomass');
      requireTrue(Number.isFinite(point.vol_total) && point.vol_total >= 0, context + ' has an invalid total volume');
      requireTrue(Number.isFinite(point.vol_merch) && point.vol_merch >= 0, context + ' has an invalid merchantable volume');
      requireTrue(point.vol_total >= point.vol_merch, context + ' total volume is below merchantable volume');
      requireTrue(typeof point.species_top === 'string' && point.species_top.length > 0, context + ' has no top species');
      requireTrue(typeof point.species_code === 'string' && point.species_code.length > 0, context + ' has no NFI species code');
      requireTrue(Number.isFinite(point.species_share) && point.species_share >= 0 && point.species_share <= 100, context + ' has an invalid species share');
      requireTrue(typeof point.mixed === 'boolean', context + ' has no mixed flag');
      requireTrue(typeof point.ecozone === 'string' && point.ecozone.length > 0, context + ' has no ecozone');
      requireTrue(Number.isInteger(point.ecozone_code) && point.ecozone_code >= 1 && point.ecozone_code <= 15, context + ' has an invalid ecozone code');
      requireTrue(Number.isFinite(point.x) && Number.isFinite(point.y), context + ' has invalid coordinates');
      requireTrue(Number.isInteger(point.row) && point.row >= 0, context + ' has an invalid source row');
      requireTrue(Number.isInteger(point.col) && point.col >= 0, context + ' has an invalid source column');
      tileById.get(point.tile_id).count += 1;
    });
    var total = 0;
    tileById.forEach(function (bucket) {
      requireTrue(bucket.count === bucket.meta.count, 'SCANFI 2025 tile ' + bucket.meta.tile_id + ' point count does not conserve');
      total += bucket.count;
    });
    requireTrue(total === data.count, 'SCANFI 2025 tile totals do not sum to the payload count');
  }

  function yieldProvinceSummary(code) {
    if (!state.yieldCurves.index) return null;
    return state.yieldCurves.index.provinces.filter(function (item) { return item.code === code; })[0] || null;
  }

  function yieldV2ProvinceSummary(code) {
    var v2 = state.yieldCurves.index && state.yieldCurves.index.v2;
    if (!v2 || !v2.provinces) return null;
    return v2.provinces[code] || null;
  }

  function yieldSaneProvinceSummary(code) {
    var sane = state.yieldCurves.index && state.yieldCurves.index.sane;
    if (!sane || !sane.provinces) return null;
    return sane.provinces[code] || null;
  }

  function yieldCloudFitSummary(code) {
    var summary = state.yieldCurves.index && state.yieldCurves.index.cloud_fit;
    if (!summary || summary.province !== code) return null;
    return summary;
  }

  async function loadYieldV2(code) {
    var yc = state.yieldCurves;
    var summary = yieldV2ProvinceSummary(code);
    if (!summary) return null;
    if (yc.v2Data[code]) return yc.v2Data[code];
    if (yc.v2Promises[code]) return yc.v2Promises[code];
    yc.v2Promises[code] = (async function () {
      try {
        var data = await loadJSON(summary.path);
        validateYieldV2Payload(data, code);
        yc.v2Data[code] = data;
        yc.v2Error = null;
        return data;
      } catch (error) {
        yc.v2Error = error && error.message ? error.message : String(error);
        throw error;
      } finally {
        delete yc.v2Promises[code];
      }
    })();
    return yc.v2Promises[code];
  }

  async function loadYieldSane(code) {
    var yc = state.yieldCurves;
    var summary = yieldSaneProvinceSummary(code);
    if (!summary) return null;
    if (yc.saneData[code]) return yc.saneData[code];
    if (yc.sanePromises[code]) return yc.sanePromises[code];
    yc.sanePromises[code] = (async function () {
      try {
        var data = await loadJSON(summary.path);
        validateYieldSanePayload(data, summary);
        var byUid = new Map();
        data.anchors.forEach(function (anchor) {
          if (!anchor.portal || !anchor.portal.ui_mapping) return;
          anchor.portal.matched_curve_uids.forEach(function (uid) {
            var key = String(uid);
            var current = byUid.get(key);
            if (!current || Number(anchor.portal.priority) < Number(current.portal.priority)) {
              byUid.set(key, anchor);
            }
          });
        });
        yc.saneData[code] = data;
        yc.saneByUid[code] = byUid;
        yc.saneError = null;
        return data;
      } catch (error) {
        yc.saneError = error && error.message ? error.message : String(error);
        throw error;
      } finally {
        delete yc.sanePromises[code];
      }
    })();
    return yc.sanePromises[code];
  }

  async function loadYieldCloudFit(code) {
    var yc = state.yieldCurves;
    var summary = yieldCloudFitSummary(code);
    if (!summary) return null;
    if (yc.cloudFitData && yc.cloudFitProvince === code) return yc.cloudFitData;
    if (yc.cloudFitPromise) return yc.cloudFitPromise;
    yc.cloudFitPromise = (async function () {
      try {
        var data = await loadJSON(summary.path);
        validateYieldCloudFitPayload(data, summary);
        yc.cloudFitData = data;
        yc.cloudFitByUid = new Map();
        Object.keys(data.curves).forEach(function (uid) {
          yc.cloudFitByUid.set(String(uid), data.curves[uid]);
        });
        yc.cloudFitProvince = code;
        yc.cloudFitError = null;
        return data;
      } catch (error) {
        yc.cloudFitError = error && error.message ? error.message : String(error);
        throw error;
      } finally {
        yc.cloudFitPromise = null;
      }
    })();
    return yc.cloudFitPromise;
  }

  function yieldCloudFitRecord(meta) {
    var yc = state.yieldCurves;
    if (!meta || yc.cloudFitProvince !== meta.province || !yc.cloudFitByUid) return null;
    return yc.cloudFitByUid.get(String(meta.curve_uid)) || null;
  }

  async function loadYieldV2Status() {
    var yc = state.yieldCurves;
    if (yc.v2StatusData) return yc.v2StatusData;
    if (yc.v2StatusPromise) return yc.v2StatusPromise;
    yc.v2StatusPromise = (async function () {
      try {
        var data = await loadJSON(YIELD_V2_STATUS_PATH);
        validateYieldV2StatusPayload(data);
        yc.v2StatusByUid = {};
        ['BC', 'QC'].forEach(function (code) {
          yc.v2StatusByUid[code] = new Map();
          Object.keys(data.provinces[code].curves).forEach(function (uid) {
            yc.v2StatusByUid[code].set(String(uid), data.provinces[code].curves[uid]);
          });
        });
        yc.v2StatusData = data;
        yc.v2StatusError = null;
        return data;
      } catch (error) {
        yc.v2StatusError = error && error.message ? error.message : String(error);
        throw error;
      } finally {
        yc.v2StatusPromise = null;
      }
    })();
    return yc.v2StatusPromise;
  }

  function yieldV2StatusRecord(meta) {
    var yc = state.yieldCurves;
    if (!meta || !yc.v2StatusByUid[meta.province]) return null;
    return yc.v2StatusByUid[meta.province].get(String(meta.curve_uid)) || null;
  }

  var YIELD_TIER_LABELS = {
    SANE_PSP: 'SANE PSP',
    LOCAL: 'LOCAL',
    VDYP_TSA: 'VDYP TSA',
    TAIL: 'TAIL',
    VERIFIED: 'VERIFIED',
    LOCAL_EXACT: 'LOCAL EXACT',
    LOCAL_GROUP: 'LOCAL GROUP',
    DONOR: 'DONOR',
    VDYP_TSA_AU: 'VDYP TSA AU',
    TAIL_LIMIT: 'TAIL LIMIT',
    GROUP: 'OPERATIONAL — GROUP',
    PROVISIONAL: 'PROVISIONAL',
    BFEC_PRIOR: 'NO TOTAL MODEL — BFEC PRIOR',
    REVIEW: 'REVIEW REQUIRED'
  };
  var YIELD_PRIOR_GRADES = { VDYP_TSA: true, TAIL: true, VDYP_TSA_AU: true, TAIL_LIMIT: true };

  function yieldTierGrade(value) {
    return String(value || '').toUpperCase().replace(/\s+/g, '_');
  }

  function yieldTierLabel(status) {
    if (!status) return 'OPERATIONAL';
    var explicit = status.evidence_label;
    if (typeof explicit === 'string' && explicit.trim() !== '') return explicit;
    var grade = yieldTierGrade(status.evidence_grade || status.grade);
    if (YIELD_TIER_LABELS[grade]) return YIELD_TIER_LABELS[grade];
    var tier = yieldTierGrade(status.operational_tier);
    return YIELD_TIER_LABELS[tier] || String(status.operational_tier || status.grade || 'OPERATIONAL').replace(/_/g, ' ').toUpperCase();
  }

  function yieldTierClass(value) {
    return yieldTierGrade(value).toLowerCase().replace(/_/g, '_');
  }

  function yieldIsPriorTier(status) {
    if (!status) return false;
    var grade = yieldTierGrade(status.evidence_grade || status.grade);
    return !!YIELD_PRIOR_GRADES[grade];
  }

  function yieldIsPriorLimitText(text) {
    return /not a local rotation/i.test(String(text || ''));
  }

  function updateYieldSelectedStatus(status) {
    var yc = state.yieldCurves;
    var el = $('yield-selected-status');
    if (!el) return;
    el.className = 'yield-selected-status';
    if (!status) {
      el.textContent = yc.v2StatusData ? 'NO SELECTION' : 'V2 N/A';
      el.title = yc.v2StatusData
        ? 'No curve matches the current species and V2 status filter.'
        : 'V2 audit status is available for BC and QC only.';
      return;
    }
    if (status.disposition === 'operational') {
      var tierLabel = yieldTierLabel(status);
      var priorTier = yieldIsPriorTier(status);
      el.textContent = priorTier ? tierLabel + ' · NOT A LOCAL ROTATION' : tierLabel;
      el.classList.add('is-' + yieldTierClass(status.evidence_grade || status.grade || status.operational_tier || 'operational'));
      if (priorTier) el.classList.add('is-prior-limit');
    } else if (String(status.grade || '').toLowerCase() === 'bfec_prior') {
      el.textContent = 'BFEC MERCHANTABLE PRIOR';
      el.classList.add('is-no_model');
    } else {
      el.textContent = status.disposition === 'review_required' ? 'REVIEW REQUIRED'
        : status.disposition === 'casebook_pending' ? 'CASEBOOK PENDING'
        : status.disposition === 'excluded' ? 'EXCLUDED' : 'NO MODEL';
      el.classList.add('is-' + status.disposition);
    }
    el.title = [status.reason, status.evidence ? 'Evidence: ' + status.evidence : '',
      status.limit_reason ? 'Limit: ' + status.limit_reason : ''].filter(Boolean).join(' · ');
  }

  function updateYieldV2Warning(status, v2) {
    var warning = $('yield-v2-warning');
    var yc = state.yieldCurves;
    if (!warning) return;
    var visible = false;
    var message = '';
    var isError = false;
    var isEvidenceLimit = false;
    if (status && yc.showV2) {
      if (String(status.grade || '').toLowerCase() === 'bfec_prior') {
        visible = true;
        message = 'No total-volume model — BFEC merchantable prior only; not total-volume truth. Showing raw RSYC only.';
      } else if (status.disposition === 'no_model') {
        visible = true;
        message = 'No v2 model for this curve — showing raw RSYC only.';
      } else if (status.disposition === 'casebook_pending') {
        visible = true;
        message = 'QC casebook not graded — v2 is not validated; showing raw RSYC only.';
      } else if (status.disposition === 'excluded') {
        visible = true;
        message = 'This curve is excluded from operational v2 — ' + status.reason + '. Raw RSYC remains visible.';
      } else if (status.disposition === 'review_required') {
        visible = true;
        message = 'This curve requires review before operational v2 use — ' + status.reason + '.';
      } else if (status.disposition === 'operational' && status.payload_available === false) {
        visible = true;
        message = 'Operational curve has no published v2 payload — showing raw RSYC only.';
      } else if (yieldIsPriorTier(status)) {
        visible = true;
        isEvidenceLimit = true;
        message = 'Evidence limit — ' + yieldTierLabel(status) + ': ' + (status.limit_reason || status.reason) +
          '. The curve is published and selectable; it is not a local rotation.';
      } else if (v2 && !v2.loading && !v2.shown) {
        visible = true;
        isError = true;
        message = 'Operational v2 curve could not be rendered; showing raw RSYC only.';
      }
    }
    warning.hidden = !visible;
    warning.textContent = visible ? message : '';
    warning.classList.toggle('is-error', isError);
    warning.classList.toggle('is-evidence-limit', isEvidenceLimit);
  }

  function fmtSignedPct(value, digits) {
    if (!Number.isFinite(Number(value))) return '—';
    var number = Number(value);
    return (number >= 0 ? '+' : '') + fmt(number, digits) + '%';
  }

  function updateYieldCasebookPanel(data) {
    var panel = $('yield-casebook');
    if (!panel) return;
    var casebook = data && data.casebook;
    panel.hidden = !casebook;
    if (!casebook) return;
    var after = casebook.after_tiers || {};
    var breakdown = casebook.evidence_breakdown || {};
    var counts = $('yield-casebook-counts');
    if (counts) {
      counts.textContent = fmt(after.operational || 0, 0) + ' operational · ' +
        fmt(breakdown.sane_psp || 0, 0) + ' SANE PSP · ' +
        fmt(breakdown.local || 0, 0) + ' LOCAL · ' +
        fmt(breakdown.vdyp_tsa || 0, 0) + ' VDYP TSA · ' +
        fmt(breakdown.tail || 0, 0) + ' tail';
    }
    var body = $('yield-casebook-body');
    if (body) {
      var rows = [
        ['SANE PSP', breakdown.sane_psp || 0, 'domain-level FAIB PSP cross-section; every curve with an anchor tracks it'],
        ['LOCAL', breakdown.local || 0, 'local PSP curve that passes the sane check, or a local exact curve that out-fits the sane anchor on the same population'],
        ['VDYP TSA', breakdown.vdyp_tsa || 0, 'no V_sane PSP anchor; labelled TSA/AU VDYP prior; not a local rotation'],
        ['TAIL', breakdown.tail || 0, 'tail/asymptote curve without a sane anchor; none fabricated']
      ];
      body.innerHTML = '<p>BC 485 default: every curve is operational and carries a 200-point potential and landscape payload. ' +
        'The evidence label is part of the curve record, not a hidden caveat.</p>' +
        '<ul class="yield-evidence-list">' + rows.map(function (row) {
          return '<li><strong>' + esc(row[0]) + '</strong> ' + fmt(row[1], 0) + ' — ' + esc(row[2]) + '</li>';
        }).join('') + '</ul>' +
        '<p>VDYP TSA and TAIL curves are published but are not local rotations. ' +
        'SANE PSP is an observed PSP cross-section, not a production curve. ' +
        'QC remains the frozen v4.16 156 operational / 362 review / 156 BFEC prior surface.</p>' +
        '<p>Evidence: ' + esc(casebook.report || '') + ' · ' + esc(casebook.csv || '') + '</p>';
    }
  }

  function sourceRef(label, value) {
    if (typeof value !== 'string' || value.trim() === '') return null;
    return label + ': ' + value.trim();
  }

  function yieldBcTierCounts(data) {
    var counts = {
      operational: 0,
      sane_psp: 0,
      local: 0,
      vdyp_tsa: 0,
      tail: 0,
      verified: 0
    };
    var records = (data && data.provinces && data.provinces.BC && data.provinces.BC.curves) || {};
    Object.keys(records).forEach(function (uid) {
      var record = records[uid];
      if (!record || record.disposition !== 'operational') return;
      var grade = yieldTierGrade(record.evidence_grade || record.grade);
      counts.operational += 1;
      if (Object.prototype.hasOwnProperty.call(counts, grade.toLowerCase())) {
        counts[grade.toLowerCase()] += 1;
      }
      if (record.verified_benchmark === true) counts.verified += 1;
    });
    return counts;
  }

  function updateYieldV2StatusPanel(status) {
    var yc = state.yieldCurves;
    var panel = $('yield-v2-release');
    var data = yc.v2StatusData;
    var summary = yieldV2ProvinceSummary(yc.province);
    var visible = !!(panel && data && summary && data.provinces[yc.province]);
    if (panel) panel.hidden = !visible;
    if (!visible) return;
    var totals = data.counts.totals;
    var ws4 = data.ws4_119m;
    var casebook = data.casebook || {};
    var breakdown = casebook.evidence_breakdown || {};
    var bcTiers = yieldBcTierCounts(data);
    var qcCounts = (data.counts.by_province && data.counts.by_province.QC) || {};
    var qcGrades = data.qc_grades || {};
    var counts = $('yield-v2-release-counts');
    if (counts) {
      var bcCounts = (data.counts.by_province && data.counts.by_province.BC) || {};
      var bcReviewText = bcCounts.review_required === 0 && bcCounts.no_model === 0
        ? '0 review/no-model'
        : fmt(bcCounts.review_required, 0) + ' review/' + fmt(bcCounts.no_model, 0) + ' no-model';
      counts.textContent = 'BC ' + fmt(bcTiers.operational, 0) + ' curves: ' +
        fmt(bcTiers.sane_psp, 0) + ' SANE PSP · ' +
        fmt(bcTiers.local, 0) + ' LOCAL · ' +
        fmt(bcTiers.vdyp_tsa, 0) + ' VDYP TSA · ' +
        fmt(bcTiers.verified, 0) + ' verified · QC ' +
        fmt(qcCounts.operational, 0) + '/' + fmt(qcCounts.review_required, 0) + '/' +
        fmt(qcCounts.no_model, 0) + ' (v4.16 frozen); ' + bcReviewText;
    }
    var strip = $('yield-v2-release-ws4');
    if (strip) {
      strip.textContent = 'WS4 119 Mm3: not rerun for this BC 485 evidence-supported scope. ' +
        'The prior scope C 465-curve result is stale and is not reused.';
    }
    var note = $('yield-v2-release-note');
    if (note) {
      note.textContent = 'BC v4.21: 485/485 operational with 200-point potential and landscape payloads. ' +
        'Evidence: ' + fmt(bcTiers.sane_psp, 0) + ' SANE PSP · ' +
        fmt(bcTiers.local, 0) + ' LOCAL · ' +
        fmt(bcTiers.vdyp_tsa, 0) + ' VDYP TSA · ' + fmt(bcTiers.tail, 0) + ' tail. ' +
        'Every curve with a V_sane PSP anchor now tracks that anchor; the few local exact exceptions ' +
        'out-fit the sane anchor on the same PSP population. The remaining TSA/AU VDYP prior curves have ' +
        'no sane anchor and are not local rotations. ' +
        'QC remains v4.16 ' + fmt(qcCounts.operational, 0) + '/' +
        fmt(qcCounts.review_required, 0) + '/' + fmt(qcCounts.no_model, 0) + '.';
    }
    var localNote = $('yield-basis-local');
    if (localNote) {
      localNote.textContent = 'Evidence labels are explicit: SANE PSP is the domain-level FAIB PSP cross-section; ' +
        'LOCAL is a local PSP curve that passes the sane check or a local exact curve that out-fits the sane anchor ' +
        'on the same population; VDYP TSA is a TSA/AU VDYP prior with no sane anchor; TAIL is an asymptote prior ' +
        'with no sane anchor. No BC curve carries a VDYP polygon, rotation prior or raw prior label. ' +
        'VDYP TSA and TAIL say “not a local rotation” in the curve card and are never hidden.';
    }
    var scopeNote = $('yield-basis-scope');
    if (scopeNote) {
      scopeNote.textContent = 'Verified benchmarks 771/1117/2424 pass the sane check and remain LOCAL; 1125 did not ' +
        'pass and was corrected to SANE PSP. Curve 778 passes the sane check and is kept exactly once as LOCAL. ' +
        'QC remains the frozen v4.16 ' +
        fmt(qcCounts.operational, 0) + ' operational / ' + fmt(qcCounts.review_required, 0) + ' review / ' +
        fmt(qcCounts.no_model, 0) + ' BFEC merchantable prior; QC PEP is group-level and core-height aged. ' +
        'No WS4, OSeCAN, chain or data-submodule result is changed.';
    }
    updateYieldCasebookPanel(data);
    var sources = $('yield-v2-release-sources');
    if (sources) {
      var refs = (ws4 && ws4.references) || {};
      var sourceParts = [
        sourceRef('BC 485 evidence', casebook.report),
        sourceRef('BC 485 table', casebook.csv),
        sourceRef('BC 485 snapshot', casebook.snapshot),
        sourceRef('WS4 report', refs.report),
        sourceRef('QC casebook', (data.qc_casebook && data.qc_casebook.snapshot) || '')
      ].filter(Boolean);
      sources.textContent = sourceParts.join(' · ');
    }
  }

  function yieldFlagLabel(value) {
    return String(value || '').replace(/_/g, ' ');
  }

  function yieldSaneSelection(meta) {
    var yc = state.yieldCurves;
    var summary = yieldSaneProvinceSummary(yc.province);
    var empty = {
      available: false,
      shown: false,
      loading: false,
      noAnchor: false,
      anchor: null,
      data: null,
      status: ''
    };
    if (!meta || !summary) return empty;
    if (!yc.showSane) {
      return Object.assign({}, empty, { available: true });
    }
    var data = yc.saneData[yc.province];
    var byUid = yc.saneByUid[yc.province];
    if (!data || !byUid) {
      return Object.assign({}, empty, {
        available: true,
        shown: true,
        loading: true,
        status: yc.saneError ? 'V_sane payload unavailable: ' + yc.saneError : 'Loading V_sane anchors…'
      });
    }
    var anchor = byUid.get(String(meta.curve_uid));
    if (!anchor) {
      return Object.assign({}, empty, {
        available: true,
        shown: true,
        noAnchor: true,
        status: 'No V_sane anchor for this curve'
      });
    }
    return Object.assign({}, empty, {
      available: true,
      shown: true,
      anchor: anchor,
      data: data,
      status: ''
    });
  }

  function updateYieldSaneNotes(sane) {
    var yc = state.yieldCurves;
    var summary = yieldSaneProvinceSummary(yc.province);
    var visible = !!(summary && yc.showSane);
    var note = $('yield-sane-note');
    var status = $('yield-sane-status');
    if (note) {
      note.hidden = !visible;
      note.textContent = visible
        ? 'Fitted to ' + (summary.source || 'PSP/PEP') + ' cross-section; not production. Domain-level anchors are not tile-specific.'
        : '';
    }
    if (status) {
      status.hidden = !visible || !sane.status;
      status.textContent = visible && sane.status ? sane.status : '';
      status.classList.toggle('is-error', !!(visible && sane.noAnchor));
    }
  }

  function yieldSelectedMeta() {
    var yc = state.yieldCurves;
    if (!yc.byUid || yc.curveUid === null) return null;
    return yc.byUid.get(String(yc.curveUid)) || null;
  }

  function indexPspPoints(data) {
    var byTile = new Map();
    data.tiles.forEach(function (tile) {
      byTile.set(tile.tile_id, { meta: tile, points: [] });
    });
    data.points.forEach(function (point) {
      var bucket = byTile.get(point.tile_id);
      if (bucket) bucket.points.push(point);
    });
    return byTile;
  }

  async function loadYieldPsp() {
    var yc = state.yieldCurves;
    var summary = yieldOverlaySummary('psp', yc.province);
    if (!summary) return null;
    if (yc.pspData && yc.pspProvince === yc.province) return yc.pspData;
    if (yc.pspPromise && yc.pspPromiseProvince === yc.province) return yc.pspPromise;
    yc.pspPromiseProvince = yc.province;
    yc.pspPromise = (async function () {
      try {
        var data = await loadJSON(summary.path);
        validateYieldPsp(data, summary);
        yc.pspData = data;
        yc.pspProvince = yc.province;
        yc.pspByTile = indexPspPoints(data);
        yc.pspError = null;
        return data;
      } catch (error) {
        yc.pspError = error && error.message ? error.message : String(error);
        throw error;
      } finally {
        yc.pspPromise = null;
      }
    })();
    return yc.pspPromise;
  }

  function updateYieldOverlayCaption(psp, scanfi, nfi) {
    var yc = state.yieldCurves;
    var caption = $('yield-overlay-caption');
    if (!caption) return;
    function part(label, selection, enabled, available, unit) {
      if (!available) return label + ' n/a';
      if (!enabled) return label + ' hidden';
      if (!selection || selection.mode === 'loading') return label + ' …';
      return label + ' ' + fmt(selection.points ? selection.points.length : 0, 0) + ' ' + unit;
    }
    caption.textContent = [
      part('PSP', psp, yc.showPsp, !!yieldOverlaySummary('psp', yc.province), 'visits'),
      part('SCANFI', scanfi, yc.showScanfi, !!yieldOverlaySummary('scanfi_2025', yc.province), 'px'),
      part('kNN', nfi, yc.showNfiKnn, !!yieldOverlaySummary('nfi_knn', yc.province), 'px')
    ].join(' · ');
  }

  function updateYieldOverlayNote() {
    var yc = state.yieldCurves;
    var note = $('yield-overlay-note');
    if (!note || !yc.index || !yc.province) return;
    var coverage = [];
    ['psp', 'scanfi_2025', 'nfi_knn'].forEach(function (kind) {
      var provinces = yieldOverlayProvinces(kind);
      if (provinces.length) coverage.push(kind + ': ' + provinces.join('/'));
    });
    var supported = ['psp', 'scanfi_2025', 'nfi_knn'].filter(function (kind) {
      return !!yieldOverlaySummary(kind, yc.province);
    });
    note.hidden = false;
    if (supported.length === 3) {
      note.textContent = 'Clouds for ' + yc.province + ': ' + coverage.join(' · ') + '.';
    } else if (supported.length > 0) {
      note.textContent = 'For ' + yc.province + ', only ' + supported.join(', ') +
        ' has a published cloud. Other overlays are disabled. All published: ' + coverage.join(' · ') + '.';
    } else {
      note.textContent = 'No observed or pixel cloud is published for ' + yc.province +
        '. Available: ' + coverage.join(' · ') + '. The RSYC and v2 curves remain available.';
    }
  }

  function updateYieldPspControls() {
    var yc = state.yieldCurves;
    var input = $('yield-show-psp');
    if (!input) return;
    var summary = yieldOverlaySummary('psp', yc.province);
    var available = !!summary;
    input.disabled = !available;
    input.checked = available && !!yc.showPsp;
    var field = input.closest ? input.closest('fieldset') : null;
    if (field) field.classList.toggle('is-disabled', !available);
    if (field) {
      field.title = available
        ? ''
        : 'PSP/PEP observations are not available for ' + yc.province + '.';
    }
    var label = $('yield-psp-label');
    if (label && summary) label.textContent = summary.province === 'QC' ? 'QC PEP observations' : 'PSP points';
    var notes = $('yield-psp-notes');
    if (notes) notes.hidden = !available;
    var basis = $('yield-psp-basis');
    if (basis && summary) basis.textContent = summary.basis_note;
    updateYieldOverlayNote();
  }

  function yieldPspGroupsForCurve(meta, summary) {
    var group = meta && meta.species_group ? String(meta.species_group) : '';
    if (!summary || summary.province !== 'QC') return group ? [group] : [];
    if (group === 'spruce' || group === 'fir' || group === 'conifer_mixed') return ['spruce_fir'];
    if (group === 'deciduous') return ['tolerant_hardwood', 'intolerant_hardwood'];
    if (group === 'pine') return ['pine'];
    if (group === 'larch') return ['other_conifer'];
    return group ? [group] : [];
  }

  function yieldV2PspGroups(province, group) {
    if (province === 'QC') {
      if (group === 'spruce_fir') return ['spruce_fir'];
      if (group === 'deciduous') return ['intolerant_hardwood', 'tolerant_hardwood'];
      if (group === 'larch') return ['other_conifer'];
      if (group === 'pine') return ['pine'];
      if (group === 'conifer_mixed') return ['other_conifer'];
      return [];
    }
    if (group === 'spruce_fir') return ['spruce', 'fir'];
    if (group === 'deciduous') return ['deciduous'];
    if (group === 'conifer_mixed') return ['conifer_mixed'];
    if (group === 'pine') return ['pine'];
    if (group === 'larch') return ['larch'];
    return [];
  }

  function yieldV2PspSpecies(province, species) {
    if (province !== 'BC') return null;
    return {
      'PSEU.MEN': 'FD',
      'PINU.CON': 'PL',
      'PINU.PON': 'PY',
      'PINU.BAN': 'PJ',
      'PICE.GLA': 'SW',
      'PICE.MAR': 'SB',
      'ABIE.BAL': 'BA',
      'LARI.LAR': 'LW'
    }[species] || null;
  }

  function yieldPspFilterForCurve(meta, summary) {
    var indexGroups = yieldPspGroupsForCurve(meta, summary);
    var v2Group = meta && meta.v2_group ? String(meta.v2_group) : '';
    var v2Species = meta && meta.v2_species ? String(meta.v2_species) : '';
    if (!v2Group) {
      return { groups: indexGroups, species: null, mode: 'index', source: 'index species_group' };
    }
    var groups = yieldV2PspGroups(summary.province, v2Group);
    if (!groups.length) {
      return { groups: indexGroups, species: null, mode: 'index', source: 'index species_group' };
    }
    var species = yieldV2PspSpecies(summary.province, v2Species);
    return {
      groups: groups,
      species: species,
      mode: species ? 'exact' : 'group',
      source: species ? 'v2 species ' + v2Species : 'v2 group ' + v2Group
    };
  }

  function yieldPspSelection(meta, curvePoints) {
    var yc = state.yieldCurves;
    var summary = yieldOverlaySummary('psp', yc.province);
    var empty = { points: [], note: '', warning: null, bucket: null, mode: 'empty' };
    if (!meta || !summary) return empty;
    if (!yc.pspByTile || yc.pspProvince !== yc.province) {
      return {
        points: [],
        note: yc.pspError ? 'Observation overlay unavailable: ' + yc.pspError : 'Loading observation points…',
        warning: null,
        bucket: null,
        mode: 'loading'
      };
    }
    var bucket = yc.pspByTile.get(meta.tile_id);
    if (!bucket) {
      return {
        points: [],
        note: 'No observed visits in tile ' + meta.tile_id + '.',
        warning: null,
        bucket: null,
        mode: 'missing'
      };
    }
    var warning = null;
    var sourceLabel = summary.province === 'QC' ? 'QC PEP' : 'PSP';
    if (!yc.showPsp) {
      return { points: [], note: sourceLabel + ' points hidden.', warning: warning, bucket: bucket, mode: 'hidden' };
    }
    var filter = yieldPspFilterForCurve(meta, summary);
    var fallbackGroups = yieldPspGroupsForCurve(meta, summary);
    var minimum = Number(yc.pspData.fallback_min_points) || 5;
    var exactPoints = filter.species
      ? bucket.points.filter(function (point) { return point.species === filter.species; })
      : [];
    var groupPoints = bucket.points.filter(function (point) { return filter.groups.indexOf(point.group) !== -1; });
    var indexPoints = bucket.points.filter(function (point) { return fallbackGroups.indexOf(point.group) !== -1; });
    if (exactPoints.length >= minimum) {
      return {
        points: exactPoints,
        note: sourceLabel + ': ' + fmt(exactPoints.length, 0) + ' ' + filter.species +
          ' visits in tile ' + meta.tile_id + ' (' + filter.source + '; exact match).',
        warning: warning,
        bucket: bucket,
        mode: 'exact',
        filter: filter
      };
    }
    if (groupPoints.length >= minimum) {
      var groupNote = sourceLabel + ': ' + fmt(groupPoints.length, 0) + ' ' + filter.groups.join('/') +
        ' visits in tile ' + meta.tile_id + ' (' + filter.source + '; group match';
      if (filter.species) {
        groupNote += '; only ' + fmt(exactPoints.length, 0) + ' exact ' + filter.species +
          ' < ' + minimum + ', so group fallback';
      }
      groupNote += ').';
      return {
        points: groupPoints,
        note: groupNote,
        warning: warning,
        bucket: bucket,
        mode: 'group',
        filter: filter
      };
    }
    if (indexPoints.length >= minimum) {
      return {
        points: indexPoints,
        note: sourceLabel + ': ' + fmt(indexPoints.length, 0) + ' ' + fallbackGroups.join('/') +
          ' visits in tile ' + meta.tile_id + ' (documented index group fallback; ' +
          fmt(groupPoints.length, 0) + ' v2-group visits).',
        warning: warning,
        bucket: bucket,
        mode: 'index',
        filter: filter
      };
    }
    return {
      points: bucket.points,
      note: sourceLabel + ': only ' + fmt(groupPoints.length, 0) + ' ' + filter.groups.join('/') +
        ' visits; showing all ' + fmt(bucket.points.length, 0) + ' groups in tile ' + meta.tile_id + '.',
      warning: warning,
      bucket: bucket,
      mode: 'all',
      filter: filter
    };
  }

  function updateYieldPspNotes(psp) {
    var status = $('yield-psp-status');
    if (!status) return;
    var yc = state.yieldCurves;
    var summary = yieldOverlaySummary('psp', yc.province);
    if (!summary) {
      status.textContent = '';
      return;
    }
    status.textContent = psp.note || '';
  }

  function indexNfiPoints(data) {
    var byTile = new Map();
    data.tiles.forEach(function (tile) {
      byTile.set(tile.tile_id, { meta: tile, points: [] });
    });
    data.points.forEach(function (point) {
      var bucket = byTile.get(point.tile_id);
      if (bucket) bucket.points.push(point);
    });
    return byTile;
  }

  async function loadYieldNfi() {
    var yc = state.yieldCurves;
    var summary = yieldOverlaySummary('nfi_knn', yc.province);
    if (!summary) return null;
    if (yc.nfiData && yc.nfiProvince === yc.province) return yc.nfiData;
    if (yc.nfiPromise && yc.nfiPromiseProvince === yc.province) return yc.nfiPromise;
    yc.nfiPromiseProvince = yc.province;
    yc.nfiPromise = (async function () {
      try {
        var data = await loadJSON(summary.path);
        validateYieldNfi(data, summary);
        yc.nfiData = data;
        yc.nfiProvince = yc.province;
        yc.nfiByTile = indexNfiPoints(data);
        yc.nfiError = null;
        return data;
      } catch (error) {
        yc.nfiError = error && error.message ? error.message : String(error);
        throw error;
      } finally {
        yc.nfiPromise = null;
      }
    })();
    return yc.nfiPromise;
  }

  function updateYieldNfiControls(meta) {
    var yc = state.yieldCurves;
    var input = $('yield-show-nfi');
    if (!input) return;
    var summary = yieldOverlaySummary('nfi_knn', yc.province);
    var hasTile = !meta || !yc.nfiByTile || yc.nfiByTile.has(meta.tile_id);
    var available = !!summary && hasTile;
    input.disabled = !available;
    input.checked = available && !!yc.showNfiKnn;
    var field = input.closest ? input.closest('fieldset') : null;
    if (field) {
      field.classList.toggle('is-disabled', !summary);
      field.title = available
        ? ''
        : (!summary ? 'NFI kNN 2011 pixels are not published for ' + yc.province + '.' : 'No NFI kNN pixels in this tile.');
    }
    var label = $('yield-nfi-label');
    if (label) label.textContent = 'NFI kNN pixels';
    var notes = $('yield-nfi-notes');
    if (notes) notes.hidden = !summary;
    var basis = $('yield-nfi-basis');
    if (basis && summary) basis.textContent = summary.basis_note;
    updateYieldOverlayNote();
  }

  function yieldNfiSelection(meta) {
    var yc = state.yieldCurves;
    var summary = yieldOverlaySummary('nfi_knn', yc.province);
    var empty = { points: [], note: '', mode: 'empty' };
    if (!meta || !summary) return empty;
    if (!yc.showNfiKnn) {
      return { points: [], note: 'NFI kNN pixels hidden.', mode: 'hidden' };
    }
    if (!yc.nfiByTile || yc.nfiProvince !== yc.province) {
      return {
        points: [],
        note: yc.nfiError ? 'NFI kNN overlay unavailable: ' + yc.nfiError : 'Loading NFI kNN pixels…',
        mode: 'loading'
      };
    }
    var bucket = yc.nfiByTile.get(meta.tile_id);
    if (!bucket) {
      return { points: [], note: 'No NFI kNN pixels in tile ' + meta.tile_id + '.', mode: 'missing' };
    }
    return {
      points: bucket.points,
      note: 'NFI kNN 2011 ' + summary.province + ': ' + fmt(bucket.points.length, 0) +
        ' sampled 250 m pixels in tile ' + meta.tile_id +
        ' (all species, plotted on total volume; merchantable volume in the tooltip).',
      mode: 'shown'
    };
  }

  function updateYieldNfiNotes(nfi) {
    var status = $('yield-nfi-status');
    if (!status) return;
    var yc = state.yieldCurves;
    var summary = yieldOverlaySummary('nfi_knn', yc.province);
    if (!summary) {
      status.textContent = '';
      return;
    }
    status.textContent = nfi.note || '';
  }

  function indexScanfiPoints(data) {
    var byTile = new Map();
    data.tiles.forEach(function (tile) {
      byTile.set(tile.tile_id, { meta: tile, points: [] });
    });
    data.points.forEach(function (point) {
      var bucket = byTile.get(point.tile_id);
      if (bucket) bucket.points.push(point);
    });
    return byTile;
  }

  async function loadYieldScanfi() {
    var yc = state.yieldCurves;
    var summary = yieldOverlaySummary('scanfi_2025', yc.province);
    if (!summary) return null;
    if (yc.scanfiData && yc.scanfiProvince === yc.province) return yc.scanfiData;
    if (yc.scanfiPromise && yc.scanfiPromiseProvince === yc.province) return yc.scanfiPromise;
    yc.scanfiPromiseProvince = yc.province;
    yc.scanfiPromise = (async function () {
      try {
        var data = await loadJSON(summary.path);
        validateYieldScanfi(data, summary);
        yc.scanfiData = data;
        yc.scanfiProvince = yc.province;
        yc.scanfiByTile = indexScanfiPoints(data);
        yc.scanfiError = null;
        return data;
      } catch (error) {
        yc.scanfiError = error && error.message ? error.message : String(error);
        throw error;
      } finally {
        yc.scanfiPromise = null;
      }
    })();
    return yc.scanfiPromise;
  }

  function updateYieldScanfiControls(meta) {
    var yc = state.yieldCurves;
    var input = $('yield-show-scanfi');
    if (!input) return;
    var summary = yieldOverlaySummary('scanfi_2025', yc.province);
    var hasTile = !meta || !yc.scanfiByTile || yc.scanfiByTile.has(meta.tile_id);
    var available = !!summary && hasTile;
    input.disabled = !available;
    input.checked = available && !!yc.showScanfi;
    var field = input.closest ? input.closest('fieldset') : null;
    if (field) {
      field.classList.toggle('is-disabled', !summary);
      field.title = available
        ? ''
        : (!summary ? 'SCANFI 2025 pixels are not published for ' + yc.province + '.' : 'No SCANFI 2025 pixels in this tile.');
    }
    var label = $('yield-scanfi-label');
    if (label) label.textContent = 'SCANFI 2025 pixels';
    var notes = $('yield-scanfi-notes');
    if (notes) notes.hidden = !summary;
    var basis = $('yield-scanfi-basis');
    if (basis && summary) basis.textContent = summary.basis_note;
    var validation = $('yield-scanfi-validation');
    if (validation && summary && summary.validation) {
      var shifted = summary.validation.age_shifted || {};
      var same = summary.validation.same_age || {};
      var frame = summary.validation.reference_frame || {};
      var pspSame = summary.validation.psp_vs_knn_same_age || {};
      var pspShifted = summary.validation.psp_vs_knn_age_shifted || {};
      var previousText = Number.isFinite(frame.previous_age_shifted_median_ratio)
        ? 'Previous unmasked frame ' + fmt(frame.previous_age_shifted_median_ratio, 2) +
          '/' + fmt(frame.previous_same_age_median_ratio, 2) + '. '
        : 'First forest-masked ' + summary.province + ' frame; no previous unmasked ratio. ';
      validation.textContent =
        'SCANFI vs forest-masked kNN: merchantable median ratio ' + fmt(shifted.median_ratio, 2) +
        ' (age-shifted, n=' + fmt(shifted.n_cells, 0) + ' cells); same-age ' +
        fmt(same.median_ratio, 2) + ' (n=' + fmt(same.n_cells, 0) + ' cells). ' +
        previousText +
        (Number.isFinite(pspShifted.median_ratio) && Number.isFinite(pspSame.median_ratio)
          ? (summary.province === 'QC' ? 'QC PEP' : 'PSP') + ' vs kNN total ' +
            fmt(pspShifted.median_ratio, 2) + ' (age+14) / ' +
            fmt(pspSame.median_ratio, 2) + ' (same age), different basis.'
          : (summary.province === 'QC' ? 'QC PEP' : 'PSP') + ' vs kNN total unavailable in pooled cells.');
      validation.title =
        'Primary comparison: SCANFI 2025 age vs forest-masked kNN 2011 age + ' +
        summary.validation.age_shift_years + ' years. Merchantable volume only. ' +
        'The forest mask uses 2011 VegTreed >= 25%; the remaining gap is basis ' +
        'and age-definition, not the sample frame. ' +
        (summary.province === 'QC'
          ? 'QC PEP is taper-integrated total; it is not a BC PSP basis.'
          : 'PSP is whole-stem live total.');
    }
  }

  function yieldScanfiSelection(meta) {
    var yc = state.yieldCurves;
    var summary = yieldOverlaySummary('scanfi_2025', yc.province);
    var empty = { points: [], note: '', mode: 'empty' };
    if (!meta || !summary) return empty;
    if (!yc.showScanfi) {
      return { points: [], note: 'SCANFI 2025 pixels hidden.', mode: 'hidden' };
    }
    if (!yc.scanfiByTile || yc.scanfiProvince !== yc.province) {
      return {
        points: [],
        note: yc.scanfiError ? 'SCANFI 2025 overlay unavailable: ' + yc.scanfiError : 'Loading SCANFI 2025 pixels…',
        mode: 'loading'
      };
    }
    var bucket = yc.scanfiByTile.get(meta.tile_id);
    if (!bucket) {
      return { points: [], note: 'No SCANFI 2025 pixels in tile ' + meta.tile_id + '.', mode: 'missing' };
    }
    return {
      points: bucket.points,
      note: 'SCANFI 2025 ' + summary.province + ': ' + fmt(bucket.points.length, 0) +
        ' sampled 30 m pixels in tile ' + meta.tile_id +
        ' (plotted on inverted total live-tree volume; merchantable and biomass in the tooltip).',
      mode: 'shown'
    };
  }

  function updateYieldScanfiNotes(scanfi) {
    var status = $('yield-scanfi-status');
    if (!status) return;
    var yc = state.yieldCurves;
    var summary = yieldOverlaySummary('scanfi_2025', yc.province);
    if (!summary) {
      status.textContent = '';
      return;
    }
    status.textContent = scanfi.note || '';
  }

  function updateYieldV2Controls() {
    var yc = state.yieldCurves;
    var summary = yieldV2ProvinceSummary(yc.province);
    var available = !!summary;
    var input = $('yield-show-v2');
    if (input) {
      input.disabled = !available;
      input.checked = available && !!yc.showV2;
      var field = input.closest ? input.closest('fieldset') : null;
      if (field) {
        field.classList.toggle('is-disabled', !available);
        field.title = available
          ? 'Provisional v2 curves from the reviewed BC/QC core (f7a1540).'
          : 'V2 provisional curves are available for BC and QC only.';
      }
    }
    var modeField = $('yield-v2-mode-fieldset');
    var modeEnabled = available && !!yc.showV2;
    if (modeField) {
      modeField.disabled = !modeEnabled;
      modeField.classList.toggle('is-disabled', !modeEnabled);
      modeField.title = modeEnabled ? '' : 'Turn on V2 provisional to choose the v2 mode.';
    }
    var radios = document.querySelectorAll('input[name="yield-v2-mode"]');
    Array.prototype.forEach.call(radios, function (radio) {
      radio.disabled = !modeEnabled;
      radio.checked = radio.value === yc.v2Mode;
    });
  }

  function updateYieldSaneControls() {
    var yc = state.yieldCurves;
    var summary = yieldSaneProvinceSummary(yc.province);
    var available = !!summary;
    var input = $('yield-show-sane');
    if (input) {
      input.disabled = !available;
      input.checked = available && !!yc.showSane;
      var field = input.closest ? input.closest('fieldset') : null;
      if (field) {
        field.classList.toggle('is-disabled', !available);
        field.title = available
          ? 'Empirical ' + summary.source + ' cross-section fit. Not a production curve.'
          : 'V_sane anchors are available for BC and QC only.';
      }
    }
    updateYieldSaneNotes(yieldSaneSelection(yieldSelectedMeta()));
  }

  function yieldV2Selection(meta) {
    var yc = state.yieldCurves;
    var summary = yieldV2ProvinceSummary(yc.province);
    var empty = {
      available: false,
      shown: false,
      loading: false,
      noModel: false,
      quality: null,
      curve: null,
      values: null,
      anchor: null,
      status: ''
    };
    if (!meta || !summary) return empty;
    if (!yc.showV2) {
      return Object.assign({}, empty, { available: true });
    }
    var data = yc.v2Data[yc.province];
    if (!data) {
      return Object.assign({}, empty, {
        available: true,
        shown: true,
        loading: true,
        status: yc.v2Error ? 'V2 payload unavailable: ' + yc.v2Error : 'Loading provisional v2 curves…'
      });
    }
    var curve = data.curves[String(meta.curve_uid)];
    if (!curve) {
      return Object.assign({}, empty, {
        available: true,
        shown: true,
        status: 'V2 payload has no curve for this selection.'
      });
    }
    var statusRecord = yieldV2StatusRecord(meta);
    if (statusRecord && (statusRecord.reason_code === 'quality_gate' || statusRecord.reason_code === 'sanity_gate')) {
      return Object.assign({}, empty, {
        available: false,
        shown: true,
        noModel: true,
        quality: 'no_ratio_model',
        curve: Object.assign({}, curve, { quality: 'no_ratio_model' }),
        status: 'Hard quality gate: no operational v2 line'
      });
    }
    if (statusRecord && statusRecord.disposition === 'casebook_pending') {
      return Object.assign({}, empty, {
        available: false,
        shown: true,
        noModel: true,
        quality: 'no_ratio_model',
        curve: Object.assign({}, curve, { quality: 'no_ratio_model' }),
        status: 'QC casebook not graded for this curve — v2 not validated'
      });
    }
    if (statusRecord && statusRecord.disposition === 'no_model') {
      return Object.assign({}, empty, {
        available: false,
        shown: true,
        noModel: true,
        quality: 'no_ratio_model',
        curve: Object.assign({}, curve, { quality: 'no_ratio_model' }),
        status: 'No v2 model for this curve (applicability gate)'
      });
    }
    if (statusRecord && statusRecord.payload_available === false) {
      return Object.assign({}, empty, {
        available: false,
        shown: true,
        noModel: true,
        quality: 'no_ratio_model',
        curve: Object.assign({}, curve, { quality: 'no_ratio_model' }),
        status: 'No operational v2 payload for this curve (' + statusRecord.disposition.replace(/_/g, ' ') + ')'
      });
    }
    if (curve.quality === 'no_ratio_model' || !curve.modes.length) {
      return Object.assign({}, empty, {
        available: false,
        shown: true,
        noModel: true,
        quality: 'no_ratio_model',
        curve: curve,
        status: 'No v2 model for this curve (domain/no_ratio_model)'
      });
    }
    var values = yc.v2Mode === 'landscape' ? curve.v2_landscape : curve.v2_potential;
    var anchor = yc.v2Mode === 'landscape' ? curve.r100_landscape : curve.r100_potential;
    return Object.assign({}, empty, {
      available: true,
      shown: true,
      quality: curve.quality,
      curve: curve,
      values: values,
      anchor: anchor,
      status: ''
    });
  }

  function updateYieldV2Notes(v2) {
    var yc = state.yieldCurves;
    var note = $('yield-v2-note');
    var status = $('yield-v2-status');
    var summary = yieldV2ProvinceSummary(yc.province);
    var visible = !!(summary && yc.showV2);
    if (note) {
      note.hidden = !visible;
      note.textContent = visible && yc.index.v2 ? yc.index.v2.note : '';
    }
    if (status) {
      status.hidden = !visible || !v2.status;
      status.textContent = visible && v2.status ? v2.status : '';
    }
  }

  function yieldCurveScope() {
    var yc = state.yieldCurves;
    if (!yc.index) return [];
    return yc.index.curves.filter(function (curve) {
      if (curve.province !== yc.province) return false;
      if (yc.species !== 'all' && curve.species !== yc.species) return false;
      return true;
    });
  }

  function yieldCurveOptions() {
    var yc = state.yieldCurves;
    var statusMap = yc.v2StatusByUid[yc.province];
    return yieldCurveScope().filter(function (curve) {
      if (yc.v2Filter === 'all' || !statusMap) return true;
      var record = statusMap.get(String(curve.curve_uid));
      return !!record && record.disposition === yc.v2Filter;
    }).sort(function (a, b) {
      return String(a.model_id).localeCompare(String(b.model_id)) ||
        String(a.tile_id).localeCompare(String(b.tile_id)) ||
        String(a.species).localeCompare(String(b.species)) ||
        a.curve_uid - b.curve_uid;
    });
  }

  function populateYieldProvinces() {
    var yc = state.yieldCurves;
    var select = $('yield-province');
    if (!select || !yc.index) return;
    select.innerHTML = yc.index.provinces.map(function (province) {
      return '<option value="' + esc(province.code) + '">' + esc(province.label) + ' (' + esc(province.code) + ')</option>';
    }).join('');
    select.value = yc.province;
  }

  function populateYieldSpecies() {
    var yc = state.yieldCurves;
    var select = $('yield-species');
    var province = yieldProvinceSummary(yc.province);
    if (!select || !province) return;
    var options = ['<option value="all">All species &amp; groups</option>'];
    province.species.slice().sort(function (a, b) { return a.code.localeCompare(b.code); }).forEach(function (species) {
      options.push(
        '<option value="' + esc(species.code) + '">' + esc(species.code) + ' · ' + esc(species.group) +
        ' (' + fmt(species.count, 0) + ')</option>'
      );
    });
    select.innerHTML = options.join('');
    if (select.querySelector('option[value="' + yc.species + '"]')) {
      select.value = yc.species;
    } else {
      yc.species = 'all';
      select.value = 'all';
    }
  }

  function populateYieldCurves() {
    var yc = state.yieldCurves;
    var select = $('yield-curve');
    if (!select) return;
    var scope = yieldCurveScope();
    var curves = yieldCurveOptions();
    select.innerHTML = curves.map(function (curve) {
      var label = curve.tile_id + ' · ' + curve.species + ' · ' + curve.model_id;
      return '<option value="' + esc(curve.curve_uid) + '">' + esc(label) + '</option>';
    }).join('');
    select.disabled = curves.length === 0;
    var available = curves.some(function (curve) { return String(curve.curve_uid) === String(yc.curveUid); });
    if (!available) {
      yc.curveUid = curves.length ? curves[0].curve_uid : null;
    }
    if (yc.curveUid !== null) select.value = String(yc.curveUid);
    var hint = $('yield-key-hint');
    if (hint) hint.hidden = curves.length < 2;
    var note = $('yield-control-note');
    var filterLabel = yc.v2Filter === 'all' ? 'all statuses'
      : yc.v2Filter === 'no_model' ? 'no model'
      : yc.v2Filter.replace(/_/g, ' ');
    if (note) {
      if (!curves.length) {
        note.textContent = 'No ' + filterLabel + ' curves match ' + yc.province + ' · ' +
          (yc.species === 'all' ? 'all species' : yc.species) +
          '. Choose another V2 status filter.';
      } else {
        var evidenceText = '';
        if (yc.province === 'BC' && yc.v2StatusData) {
          var bcTiers = yieldBcTierCounts(yc.v2StatusData);
          evidenceText = ' · ' + fmt(bcTiers.sane_psp, 0) + ' SANE PSP · ' +
            fmt(bcTiers.local, 0) + ' LOCAL · ' +
            fmt(bcTiers.vdyp_tsa, 0) + ' VDYP TSA · ' +
            fmt(bcTiers.tail, 0) + ' tail';
        }
        note.textContent = fmt(curves.length, 0) + ' ' + filterLabel + ' curves · ' +
          fmt(scope.length, 0) + ' total · ' + yc.province + ' · ' +
          (yc.species === 'all' ? 'all species & groups' : yc.species) + evidenceText + ' · ' +
          (yc.provinceData[yc.province] ? 'province points loaded' : 'loading province points');
      }
      if (!curves.length) {
        updateYieldSelectedStatus(null);
        var metaStatus = $('yield-meta-status');
        var metaSub = $('yield-meta-status-sub');
        if (metaStatus) metaStatus.textContent = 'V2 STATUS: NO SELECTION';
        if (metaSub) metaSub.textContent = 'no curve matches the current V2 status filter';
      }
    }
  }

  function showYieldLoading(message) {
    var loading = $('yield-loading');
    var stateEl = $('yield-state');
    if (loading) {
      loading.textContent = message;
      loading.hidden = false;
    }
    if (stateEl) {
      stateEl.hidden = true;
      stateEl.classList.remove('is-error');
    }
  }

  function hideYieldLoading() {
    var loading = $('yield-loading');
    if (loading) loading.hidden = true;
  }

  function showYieldEmpty(message) {
    hideYieldLoading();
    var stateEl = $('yield-state');
    if (stateEl) {
      stateEl.textContent = message;
      stateEl.classList.remove('is-error');
      stateEl.hidden = false;
    }
    if (state.yieldCurves.chart) state.yieldCurves.chart.clear();
  }

  function showYieldError(message) {
    hideYieldLoading();
    var stateEl = $('yield-state');
    if (stateEl) {
      stateEl.textContent = message;
      stateEl.classList.add('is-error');
      stateEl.hidden = false;
    }
    if (state.yieldCurves.chart) state.yieldCurves.chart.clear();
  }

  async function loadYieldProvince(code) {
    var yc = state.yieldCurves;
    if (yc.provinceData[code]) return yc.provinceData[code];
    var data = await loadJSON(YIELD_PROVINCE_ROOT + encodeURIComponent(code) + '.json');
    validateYieldProvince(data, code);
    yc.provinceData[code] = data;
    return data;
  }

  async function changeYieldProvince(code) {
    var yc = state.yieldCurves;
    yc.province = code;
    yc.species = 'all';
    yc.curveUid = null;
    yc.error = false;
    yc.pspError = null;
    yc.scanfiError = null;
    yc.nfiError = null;
    yc.v2Error = null;
    yc.saneError = null;
    yc.cloudFitError = null;
    populateYieldSpecies();
    populateYieldCurves();
    updateYieldPspControls();
    updateYieldScanfiControls();
    updateYieldNfiControls();
    updateYieldV2Controls();
    updateYieldSaneControls();
    var overlays = [];
    if (yieldOverlaySummary('psp', code) && yc.showPsp) overlays.push(code === 'QC' ? 'QC PEP observations' : 'PSP points');
    if (yieldOverlaySummary('scanfi_2025', code) && yc.showScanfi) overlays.push('SCANFI 2025 pixels');
    if (yieldOverlaySummary('nfi_knn', code) && yc.showNfiKnn) overlays.push('NFI kNN 2011 pixels');
    showYieldLoading('Loading ' + code + ' yield curves' + (overlays.length ? ' and ' + overlays.join(' and ') : '') + '…');
    var token = ++yc.loadToken;
    var pspRequest = null;
    var scanfiRequest = null;
    var nfiRequest = null;
    var v2Request = null;
    var saneRequest = null;
    var cloudFitRequest = null;
    if (yieldOverlaySummary('psp', code)) {
      pspRequest = loadYieldPsp().catch(function () { return null; });
    }
    if (yieldOverlaySummary('scanfi_2025', code) && yc.showScanfi) {
      scanfiRequest = loadYieldScanfi().catch(function () { return null; });
    }
    if (yieldOverlaySummary('nfi_knn', code) && yc.showNfiKnn) {
      nfiRequest = loadYieldNfi().catch(function () { return null; });
    }
    if (yc.showV2 && yieldV2ProvinceSummary(code)) {
      v2Request = loadYieldV2(code).catch(function () { return null; });
    }
    if (yc.showSane && yieldSaneProvinceSummary(code)) {
      saneRequest = loadYieldSane(code).catch(function () { return null; });
    }
    if (yieldCloudFitSummary(code)) {
      cloudFitRequest = loadYieldCloudFit(code).catch(function () { return null; });
    }
    try {
      await loadYieldProvince(code);
      if (pspRequest) await pspRequest;
      if (scanfiRequest) await scanfiRequest;
      if (nfiRequest) await nfiRequest;
      if (v2Request) await v2Request;
      if (saneRequest) await saneRequest;
      if (cloudFitRequest) await cloudFitRequest;
      if (token !== yc.loadToken || yc.province !== code) return true;
      updateYieldPspControls();
      updateYieldScanfiControls();
      updateYieldNfiControls();
      updateYieldV2Controls();
      updateYieldSaneControls();
      populateYieldCurves();
      renderYieldCurves();
      return true;
    } catch (error) {
      if (token !== yc.loadToken) return true;
      yc.error = true;
      showYieldError('Yield curves for ' + code + ' failed their guard: ' + error.message);
      return false;
    }
  }

  async function initYieldCurves() {
    var yc = state.yieldCurves;
    if (yc.initialized) {
      renderYieldCurves();
      window.requestAnimationFrame(function () {
        if (state.tab === 'yield-curves' && yc.chart) yc.chart.resize();
      });
      return;
    }
    if (yc.loading || yc.error) return;
    yc.loading = true;
    showYieldLoading('Loading yield-curve index…');
    try {
      var index = await loadJSON(YIELD_INDEX_PATH);
      validateYieldIndex(index);
      yc.index = index;
      yc.byUid = new Map(index.curves.map(function (curve) { return [String(curve.curve_uid), curve]; }));
      try {
        await loadYieldV2Status();
      } catch (statusError) {
        yc.v2StatusError = statusError && statusError.message ? statusError.message : String(statusError);
      }
      yc.ageMin = index.ages[0];
      yc.ageMax = index.ages[1];
      yc.province = YIELD_DEFAULT_PROVINCE;
      populateYieldProvinces();
      bindYieldControls();
      var ok = await changeYieldProvince(YIELD_DEFAULT_PROVINCE);
      yc.loading = false;
      yc.initialized = ok;
    } catch (error) {
      yc.loading = false;
      yc.error = true;
      showYieldError('Yield-curve index failed its guard: ' + error.message);
    }
  }

  function bindYieldControls() {
    var yc = state.yieldCurves;
    if (yc.controlsBound) return;
    yc.controlsBound = true;
    var legacyPanel = $('yield-legacy');
    if (legacyPanel && !yc.legacyToggleBound) {
      yc.legacyToggleBound = true;
      legacyPanel.addEventListener('toggle', function () {
        if (!legacyPanel.open) return;
        window.requestAnimationFrame(function () {
          if (yc.chart) yc.chart.resize();
        });
      });
    }
    $('yield-province').addEventListener('change', function (event) {
      changeYieldProvince(event.target.value);
    });
    $('yield-species').addEventListener('change', function (event) {
      yc.species = event.target.value;
      populateYieldCurves();
      renderYieldCurves();
    });
    $('yield-curve').addEventListener('change', function (event) {
      yc.curveUid = Number(event.target.value);
      renderYieldCurves();
    });
    $('yield-v2-filter').addEventListener('change', function (event) {
      yc.v2Filter = event.target.value;
      yc.curveUid = null;
      populateYieldCurves();
      renderYieldCurves();
    });
    $('yield-scale-v2').addEventListener('change', function (event) {
      yc.includeV2Scale = event.target.checked;
      renderYieldCurves();
    });
    $('yield-show-raw').addEventListener('change', function (event) {
      yc.showRaw = event.target.checked;
      renderYieldCurves();
    });
    $('yield-show-v2').addEventListener('change', function (event) {
      yc.showV2 = event.target.checked;
      if (yc.showV2 && !yc.v2Data[yc.province] && yieldV2ProvinceSummary(yc.province)) {
        showYieldLoading('Loading provisional v2 curves…');
        loadYieldV2(yc.province).then(function () {
          updateYieldV2Controls();
          renderYieldCurves();
        }).catch(function () {
          updateYieldV2Controls();
          renderYieldCurves();
        });
        return;
      }
      updateYieldV2Controls();
      renderYieldCurves();
    });
    Array.prototype.forEach.call(
      document.querySelectorAll('input[name="yield-v2-mode"]'),
      function (radio) {
        radio.addEventListener('change', function (event) {
          if (!event.target.checked) return;
          yc.v2Mode = event.target.value === 'landscape' ? 'landscape' : 'potential';
          renderYieldCurves();
        });
      }
    );
    $('yield-show-sane').addEventListener('change', function (event) {
      yc.showSane = event.target.checked;
      if (yc.showSane && !yc.saneData[yc.province] && yieldSaneProvinceSummary(yc.province)) {
        showYieldLoading('Loading V_sane anchors…');
        loadYieldSane(yc.province).then(function () {
          updateYieldSaneControls();
          renderYieldCurves();
        }).catch(function () {
          updateYieldSaneControls();
          renderYieldCurves();
        });
        return;
      }
      updateYieldSaneControls();
      renderYieldCurves();
    });
    $('yield-show-psp').addEventListener('change', function (event) {
      yc.showPsp = event.target.checked;
      if (yc.showPsp && (!yc.pspByTile || yc.pspProvince !== yc.province) && yieldOverlaySummary('psp', yc.province)) {
        showYieldLoading('Loading PSP points…');
        loadYieldPsp().then(function () {
          updateYieldPspControls();
          renderYieldCurves();
        }).catch(function () {
          renderYieldCurves();
        });
        return;
      }
      renderYieldCurves();
    });
    $('yield-show-scanfi').addEventListener('change', function (event) {
      yc.showScanfi = event.target.checked;
      if (yc.showScanfi && (!yc.scanfiByTile || yc.scanfiProvince !== yc.province) && yieldOverlaySummary('scanfi_2025', yc.province)) {
        showYieldLoading('Loading SCANFI 2025 pixels…');
        loadYieldScanfi().then(function () {
          updateYieldScanfiControls();
          renderYieldCurves();
        }).catch(function () {
          renderYieldCurves();
        });
        return;
      }
      renderYieldCurves();
    });
    $('yield-show-nfi').addEventListener('change', function (event) {
      yc.showNfiKnn = event.target.checked;
      if (yc.showNfiKnn && (!yc.nfiByTile || yc.nfiProvince !== yc.province) && yieldOverlaySummary('nfi_knn', yc.province)) {
        showYieldLoading('Loading NFI kNN 2011 pixels…');
        loadYieldNfi().then(function () {
          updateYieldNfiControls();
          renderYieldCurves();
        }).catch(function () {
          renderYieldCurves();
        });
        return;
      }
      renderYieldCurves();
    });
    if (!yc.keyboardBound) {
      yc.keyboardBound = true;
      document.addEventListener('keydown', function (event) {
        if (state.tab !== 'yield-curves') return;
        if (event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
        if (event.key !== 'ArrowUp' && event.key !== 'ArrowDown') return;
        if (isYieldTextTarget(document.activeElement)) return;
        if (stepYieldCurve(event.key === 'ArrowDown' ? 1 : -1)) event.preventDefault();
      });
    }
  }

  function isYieldTextTarget(target) {
    if (!target) return false;
    var tag = String(target.tagName || '').toUpperCase();
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || tag === 'BUTTON') return true;
    return target.isContentEditable === true;
  }

  function stepYieldCurve(delta) {
    var yc = state.yieldCurves;
    if (!yc.index || yc.curveUid === null) return false;
    var curves = yieldCurveOptions();
    if (curves.length < 2) return false;
    var current = curves.findIndex(function (curve) {
      return String(curve.curve_uid) === String(yc.curveUid);
    });
    if (current < 0) current = 0;
    var next = (current + delta + curves.length) % curves.length;
    var curve = curves[next];
    yc.curveUid = curve.curve_uid;
    var select = $('yield-curve');
    if (select) select.value = String(curve.curve_uid);
    renderYieldCurves();
    announce(
      'Yield curve ' + (next + 1) + ' of ' + curves.length + ': ' +
      curve.tile_id + ' · ' + curve.species + ' · ' + curve.model_id
    );
    return true;
  }

  function updateYieldMeta(meta, v2, sane, cloud, status) {
    var yc = state.yieldCurves;
    function text(id, value) {
      var el = $(id);
      if (el) el.textContent = value;
    }
    function longText(id, value) {
      var el = $(id);
      if (!el) return;
      el.title = value;
      el.innerHTML = esc(value).replace(/_/g, '_<wbr>');
    }
    text('yield-meta-identity', meta.province + ' · ' + meta.species + ' · ' + meta.tile_id);
    longText('yield-meta-model', meta.model_id);
    text('yield-meta-raw-cmai', fmt(meta.raw_cmai, 2) + ' m³/ha/yr');
    text('yield-meta-raw-cmai-sub', 'age ' + fmt(meta.raw_cmai_age, 0) + ' · raw RSYC');
    text('yield-meta-v100', fmt(meta.v100, 1) + ' m³/ha');
    text('yield-meta-v100-sub', 'raw volume at age 100');
    text('yield-meta-qc', meta.qc_status + ' · ' + (meta.usable ? 'usable' : 'not usable'));
    text('yield-meta-qc-sub', 'basis_mismatch=' + String(meta.basis_mismatch));
    text('yield-meta-basis', meta.basis_mismatch ? 'basis mismatch' : (meta.source_managed_rebuilt ? 'managed source · natural rebuild' : 'natural source'));
    longText('yield-meta-basis-sub', meta.source_transform_class);

    var v2Summary = yieldV2ProvinceSummary(meta.province);
    if (v2Summary && v2 && v2.curve) {
      text('yield-meta-v2', v2.curve.domain + ' · ' + v2.curve.quality);
      var v2Parts = [];
      if (v2.quality === 'no_ratio_model') {
        v2Parts.push('no v2 volume emitted');
      } else {
        var anchor = yc.v2Mode === 'landscape' ? v2.curve.r100_landscape : v2.curve.r100_potential;
        v2Parts.push('R100 ' + fmt(anchor, 2));
        v2Parts.push('anchor age ' + fmt(v2.curve.anchor_age, 0));
        if (v2.curve.anchor_source && !/^observed_/.test(String(v2.curve.anchor_source))) {
          v2Parts.push(String(v2.curve.anchor_source).replace(/_/g, ' '));
        }
        v2Parts.push(yc.v2Mode);
        if (v2.curve.extrapolated) v2Parts.push('extrapolated ages');
      }
      text('yield-meta-v2-sub', v2Parts.join(' · '));
    } else if (v2Summary && yc.showV2) {
      text('yield-meta-v2', 'loading…');
      text('yield-meta-v2-sub', 'reviewed BC/QC core f7a1540');
    } else {
      text('yield-meta-v2', 'not shown');
      text('yield-meta-v2-sub', v2Summary ? 'turn on V2 provisional' : 'BC/QC only');
    }

    if (status) {
      var statusFlags = [];
      if (status.qc_delay) statusFlags.push('QC delay ' + status.qc_delay);
      if (status.qc_hump) statusFlags.push('QC mid-age hump flattened');
      var statusGrade = yieldTierGrade(status.evidence_grade || status.grade);
      if (statusGrade === 'BFEC_PRIOR') {
        text('yield-meta-status', 'V2 STATUS: NO TOTAL MODEL — BFEC MERCHANTABLE PRIOR');
        text('yield-meta-status-sub', 'merchantable managed/AAC prior; not total-volume truth');
      } else if (status.disposition === 'no_model') {
        text('yield-meta-status', 'V2 STATUS: NO MODEL');
        text('yield-meta-status-sub', 'coverage gap · no v2 volume emitted');
      } else if (status.disposition === 'review_required') {
        text('yield-meta-status', 'V2 STATUS: REVIEW REQUIRED');
        statusFlags.unshift('applicability gate failed · curve remains visible');
        text('yield-meta-status-sub', statusFlags.join(' · '));
      } else if (status.disposition === 'excluded') {
        text('yield-meta-status', 'V2 STATUS: EXCLUDED — ' + status.reason);
        statusFlags.unshift('not in the operational set · curve remains visible');
        text('yield-meta-status-sub', statusFlags.join(' · '));
      } else if (status.disposition === 'casebook_pending') {
        text('yield-meta-status', 'V2 STATUS: CASEBOOK PENDING');
        text('yield-meta-status-sub', 'QC not audited; v2 not validated');
      } else {
        var tierLabel = yieldTierLabel(status);
        text('yield-meta-status', 'V2 STATUS: ' + tierLabel);
        statusFlags.unshift(status.limit_reason || status.reason || 'in the operational set');
        if (yieldIsPriorTier(status)) statusFlags.unshift('not a local rotation');
        text('yield-meta-status-sub', statusFlags.join(' · '));
      }
      var statusStrong = $('yield-meta-status');
      if (statusStrong) {
        statusStrong.title = [status.reason, status.evidence ? 'Evidence: ' + status.evidence : '',
          status.limit_reason ? 'Limit: ' + status.limit_reason : ''].filter(Boolean).join(' · ');
      }
      text('yield-meta-evidence', yieldTierLabel(status));
      text('yield-meta-evidence-sub', status.evidence || status.reason || '—');
      text('yield-meta-limit', status.limit_reason || '—');
      text('yield-meta-limit-sub', yieldIsPriorTier(status) ? 'published; not a local rotation' : 'tier caveat');
    } else if (v2Summary) {
      text('yield-meta-status', 'V2 STATUS: loading…');
      text('yield-meta-status-sub', yc.v2StatusError || 'audited BC/QC disposition');
      text('yield-meta-evidence', '—');
      text('yield-meta-evidence-sub', '—');
      text('yield-meta-limit', '—');
      text('yield-meta-limit-sub', '—');
    } else {
      text('yield-meta-status', 'V2 STATUS: unavailable');
      text('yield-meta-status-sub', 'BC/QC audit payload only');
      text('yield-meta-evidence', '—');
      text('yield-meta-evidence-sub', '—');
      text('yield-meta-limit', '—');
      text('yield-meta-limit-sub', '—');
    }
    var coverage = yc.v2StatusData && yc.v2StatusData.counts.by_province[meta.province];
    if (coverage && meta.province === 'QC') {
      var qcGrades = (yc.v2StatusData.qc_grades) || {};
      var qcPrior = (qcGrades.BFEC_PRIOR || 0) + (qcGrades.NO_MODEL || 0);
      text('yield-meta-coverage', fmt(coverage.operational, 0) + ' operational · ' + fmt(coverage.review_required, 0) + ' review');
      text('yield-meta-coverage-sub', fmt(qcPrior, 0) + ' BFEC prior/no-model · ' + fmt(coverage.curves, 0) + ' total · group-level');
    } else if (coverage) {
      var bcTiers = yieldBcTierCounts(yc.v2StatusData);
      text('yield-meta-coverage', fmt(coverage.operational, 0) + ' operational · ' + fmt(coverage.review_required, 0) + ' review');
      text('yield-meta-coverage-sub', fmt(bcTiers.sane_psp, 0) + ' SANE PSP · ' +
        fmt(bcTiers.local, 0) + ' LOCAL · ' + fmt(bcTiers.vdyp_tsa, 0) +
        ' VDYP TSA · ' + fmt(bcTiers.tail, 0) + ' tail · ' + fmt(coverage.curves, 0) + ' total');
    } else {
      text('yield-meta-coverage', '—');
      text('yield-meta-coverage-sub', 'audit counts unavailable');
    }

    var anchorStrong = $('yield-meta-anchor');
    var anchorSub = $('yield-meta-anchor-sub');
    if (v2Summary && v2 && v2.curve) {
      if (v2.quality === 'no_ratio_model') {
        text('yield-meta-anchor', 'No v2 model');
        text('yield-meta-anchor-sub', 'no anchor marker');
      } else {
        var anchorAge = Number.isInteger(v2.curve.anchor_age) ? v2.curve.anchor_age : 100;
        var anchorRatio = Number(yc.v2Mode === 'landscape' ? v2.curve.r100_landscape : v2.curve.r100_potential);
        var provincePayload = yc.provinceData[meta.province];
        var selectedRaw = provincePayload && provincePayload.curves[String(meta.curve_uid)]
          ? Number(provincePayload.curves[String(meta.curve_uid)].raw[anchorAge - 1][1])
          : NaN;
        var anchorVolume = Number.isFinite(selectedRaw) && Number.isFinite(anchorRatio)
          ? selectedRaw * anchorRatio
          : NaN;
        text('yield-meta-anchor', 'age ' + fmt(anchorAge, 0) + ' · R100 ' + fmt(anchorRatio, 4) +
          ' · ' + String(v2.curve.anchor_source || 'unknown').replace(/_/g, ' '));
        if (anchorStrong) anchorStrong.title = 'V100 anchor · age ' + anchorAge + ' · R100 ' + anchorRatio +
          ' · ' + String(v2.curve.anchor_source || 'unknown');
        if (anchorSub) {
          anchorSub.textContent = 'raw @100 ' + fmt(selectedRaw, 1) + ' → v2 @100 ' +
            fmt(anchorVolume, 1) + ' m³/ha · ' + yc.v2Mode;
        }
      }
    } else if (v2Summary && yc.showV2) {
      text('yield-meta-anchor', 'loading…');
      text('yield-meta-anchor-sub', 'age 100 · R100');
    } else {
      text('yield-meta-anchor', 'not shown');
      text('yield-meta-anchor-sub', v2Summary ? 'turn on V2 provisional' : 'V2 is BC/QC only');
    }

    var saneSummary = yieldSaneProvinceSummary(meta.province);
    if (saneSummary && sane && sane.anchor) {
      var saneAnchor = sane.anchor;
      text('yield-meta-sane', saneAnchor.domain + ' · ' + saneAnchor.group + ' · ' + saneAnchor.source);
      text(
        'yield-meta-sane-sub',
        'V100 ' + fmt(saneAnchor.v100, 1) + ' m³/ha · peak ' +
        (saneAnchor.peak_identified ? fmt(saneAnchor.peak, 1) + ' @ ' + fmt(saneAnchor.peak_age, 0) : 'not identified') +
        ' · CMAI ' + fmt(saneAnchor.cmai, 2) + ' @ ' + fmt(saneAnchor.cmai_age, 0) +
        ' · R² ' + fmt(saneAnchor.r2, 3) + ' · n ' + fmt(saneAnchor.n_obs, 0) +
        ' · ' + saneAnchor.quality + (saneAnchor.thin ? ' · thin' : '') +
        ' · fitted to ' + saneAnchor.source + ' cross-section; not production'
      );
    } else if (saneSummary && yc.showSane && sane && sane.noAnchor) {
      text('yield-meta-sane', 'No V_sane anchor');
      text('yield-meta-sane-sub', 'No matching empirical ' + (saneSummary.source || 'PSP/PEP') + ' cross-section for this curve.');
    } else if (saneSummary && yc.showSane) {
      text('yield-meta-sane', 'loading…');
      text('yield-meta-sane-sub', 'Loading empirical anchor…');
    } else {
      text('yield-meta-sane', 'not shown');
      text('yield-meta-sane-sub', saneSummary ? 'turn on V_sane anchor' : 'BC/QC only');
    }

    if (cloud) {
      text(
        'yield-meta-fit',
        yieldFlagLabel(cloud.tile_fit) + ' · BEC ' + yieldFlagLabel(cloud.bec_match) +
        ' · species ' + cloud.species_match
      );
      text(
        'yield-meta-fit-sub',
        'tile fit: ' + yieldFlagLabel(cloud.tile_fit) + ' · BEC match ' + yieldFlagLabel(cloud.bec_match) +
        (cloud.bec_match !== 'not_assessed' && Number.isFinite(Number(cloud.bec_match_share))
          ? ' (' + fmt(cloud.bec_match_share, 2) + ')'
          : '') +
        ' · species ' + cloud.species_match + ' · v2-vs-PSP display diagnostic; not a model change'
      );
    } else if (yieldCloudFitSummary(meta.province)) {
      text('yield-meta-fit', 'not assessed');
      text('yield-meta-fit-sub', 'tile fit: not assessed');
    } else {
      text('yield-meta-fit', 'not assessed');
      text('yield-meta-fit-sub', 'tile fit: not assessed · BC cloud-fit payload only');
    }

    var badges = $('yield-meta-badges');
    if (badges) {
      var items = [];
      var grade = status && (status.evidence_grade || status.grade);
      var v2Blocked = status && (status.reason_code === 'quality_gate' || status.reason_code === 'sanity_gate' ||
        status.disposition === 'no_model' || status.disposition === 'casebook_pending');
      if (status && status.disposition === 'operational' && (yc.showV2 || v2Summary)) {
        var evidenceLabel = yieldTierLabel(status);
        var evidenceClass = yieldTierClass(grade || status.operational_tier);
        var evidenceTitle = [status.evidence, status.limit_reason].filter(Boolean).join(' · ');
        items.push('<span class="badge badge--yield-' + esc(evidenceClass) + '" title="' + esc(evidenceTitle) + '">' +
          esc(evidenceLabel) + '</span>');
        if (yieldIsPriorTier(status)) {
          items.push('<span class="badge badge--yield-prior-limit" title="' + esc(status.limit_reason) + '">NOT A LOCAL ROTATION</span>');
        }
      } else if (yc.showV2 && v2Summary && !v2Blocked) {
        items.push('<span class="badge badge--yield-provisional">PROVISIONAL</span>');
      }
      if (status && status.qc_group && status.casebook_tier !== 'BFEC_PRIOR') {
        items.push('<span class="badge badge--yield-group" title="group median; not species-specific">GROUP · ' + esc(status.qc_group) + '</span>');
      }
      if (status && status.disposition === 'review_required') {
        items.push('<span class="badge badge--yield-review" title="' + esc(status.reason) + '">V2 REVIEW REQUIRED</span>');
      }
      if (status && status.disposition === 'excluded') {
        items.push('<span class="badge badge--yield-excluded" title="' + esc(status.reason) + '">V2 EXCLUDED</span>');
      }
      if (status && status.disposition === 'no_model' && grade !== 'bfec_prior') {
        items.push('<span class="badge badge--yield-no-model">V2 NO MODEL</span>');
      }
      if (v2 && v2.quality === 'fail') items.push('<span class="badge badge--yield-danger">v2 domain fail</span>');
      if (cloud && cloud.poor_flag) {
        items.push('<span class="badge badge--yield-fit-poor" title="' + esc(cloud.tile_fit_detail && cloud.tile_fit_detail.reason ? cloud.tile_fit_detail.reason : 'tile fit poor') + '">tile fit poor</span>');
      }
      if (cloud && cloud.bec_match === 'low') {
        items.push('<span class="badge badge--yield-fit-low">BEC match low</span>');
      }
      if (meta.basis_mismatch) items.push('<span class="badge badge--yield-danger">basis mismatch</span>');
      if (!meta.usable) items.push('<span class="badge badge--yield-danger">not usable</span>');
      if (meta.source_managed_rebuilt || meta.source_basis_mismatch) items.push('<span class="badge badge--yield-warning">managed source rebuilt</span>');
      badges.innerHTML = items.join('');
      badges.hidden = items.length === 0;
    }
  }

  function yieldPspVolume(point) {
    if (Number.isFinite(Number(point.volume_wsV))) return Number(point.volume_wsV);
    if (Number.isFinite(Number(point.volume_total))) return Number(point.volume_total);
    return 0;
  }

  function yieldPspLabel() {
    var summary = yieldOverlaySummary('psp', state.yieldCurves.province);
    return summary && summary.province === 'QC' ? 'QC PEP observations' : 'PSP observations';
  }

  function yieldChartSeries(meta, points, pspPoints, nfiPoints, scanfiPoints, v2, sane) {
    var yc = state.yieldCurves;
    var series = [];
    if (yc.showRaw) {
      series.push({
        name: 'Raw RSYC',
        type: 'line',
        yAxisIndex: 0,
        data: points.raw,
        showSymbol: false,
        lineStyle: { color: '#7d837c', width: 1.8, type: 'dashed' },
        itemStyle: { color: '#7d837c' },
        emphasis: { focus: 'series' },
        z: 2
      });
    }
    if (v2 && v2.shown && v2.values && v2.values.length) {
      var anchorAge = v2.curve && Number.isInteger(v2.curve.anchor_age) ? v2.curve.anchor_age : 100;
      var r100 = v2.curve
        ? Number(yc.v2Mode === 'landscape' ? v2.curve.r100_landscape : v2.curve.r100_potential)
        : NaN;
      var rawAnchor = points.raw[anchorAge - 1] ? Number(points.raw[anchorAge - 1][1]) : NaN;
      var v2Anchor = Number.isFinite(r100) && Number.isFinite(rawAnchor) ? rawAnchor * r100 : NaN;
      series.push({
        id: 'v2',
        name: yc.v2Mode === 'landscape' ? 'V2 landscape (provisional)' : 'V2 potential (provisional)',
        type: 'line',
        yAxisIndex: 0,
        data: v2.values.map(function (value, index) {
          return [index + 1, value];
        }),
        showSymbol: false,
        lineStyle: { color: '#2f6fb0', width: 2.3, type: 'dotted' },
        itemStyle: { color: '#2f6fb0' },
        emphasis: { focus: 'series' },
        markLine: Number.isFinite(v2Anchor) ? {
          silent: true,
          symbol: 'none',
          animation: false,
          lineStyle: { color: '#2f6fb0', type: 'dashed', width: 1, opacity: 0.42 },
          label: {
            show: true,
            formatter: 'V100 anchor',
            position: 'insideEndTop',
            color: '#2f6fb0',
            fontFamily: 'IBM Plex Mono, monospace',
            fontSize: 9,
            opacity: 0.9
          },
          data: [{ xAxis: anchorAge }]
        } : undefined,
        z: 4
      });
      if (Number.isFinite(v2Anchor)) {
        series.push({
          id: 'v2_anchor',
          name: 'V100 anchor',
          type: 'scatter',
          yAxisIndex: 0,
          data: [{
            value: [anchorAge, v2Anchor],
            anchor: {
              age: anchorAge,
              raw: rawAnchor,
              v2: v2Anchor,
              r100: r100,
              source: v2.curve.anchor_source || '',
              mode: yc.v2Mode
            }
          }],
          symbol: 'diamond',
          symbolSize: 9,
          itemStyle: { color: '#2f6fb0', borderColor: '#fbf6e9', borderWidth: 1.2 },
          emphasis: { scale: 1.4 },
          z: 8
        });
      }
    }
    if (sane && sane.shown && sane.anchor) {
      var saneAnchor = sane.anchor;
      var saneBins = (saneAnchor.observed || []).filter(function (bin) {
        return Number(bin.n) >= 3;
      });
      series.push({
        id: 'v_sane',
        name: 'V_sane anchor (' + saneAnchor.source + ')',
        type: 'line',
        yAxisIndex: 0,
        data: saneAnchor.v_sane.map(function (value, index) {
          return [index + 1, value];
        }),
        showSymbol: false,
        lineStyle: {
          color: '#0b0b0b',
          width: 3,
          type: saneAnchor.line_style === 'dashed' ? 'dashed' : 'solid'
        },
        itemStyle: { color: '#0b0b0b' },
        emphasis: { focus: 'series' },
        z: 7
      });
      if (saneBins.length) {
        series.push({
          id: 'v_sane_obs',
          name: 'V_sane observed bins',
          type: 'scatter',
          yAxisIndex: 0,
          data: saneBins.map(function (bin) {
            return { value: [bin.age, bin.median], saneBin: bin, saneAnchor: saneAnchor };
          }),
          symbolSize: 5.5,
          itemStyle: { color: '#1f3128', borderColor: '#fbf6e9', borderWidth: 0.7 },
          emphasis: { scale: 1.5 },
          z: 8
        });
        series.push({
          id: 'v_sane_iqr',
          name: 'V_sane observed IQR',
          type: 'custom',
          yAxisIndex: 0,
          data: saneBins.map(function (bin) {
            return { value: [bin.age, bin.p25, bin.p75, bin.n], saneBin: bin, saneAnchor: saneAnchor };
          }),
          renderItem: function (params, api) {
            var age = api.value(0);
            var low = api.coord([age, api.value(1)]);
            var high = api.coord([age, api.value(2)]);
            var half = 4;
            return {
              type: 'group',
              children: [
                {
                  type: 'line',
                  shape: { x1: low[0], y1: low[1], x2: high[0], y2: high[1] },
                  style: { stroke: '#6c786c', lineWidth: 1, opacity: 0.62 }
                },
                {
                  type: 'line',
                  shape: { x1: low[0] - half, y1: low[1], x2: low[0] + half, y2: low[1] },
                  style: { stroke: '#6c786c', lineWidth: 1, opacity: 0.62 }
                },
                {
                  type: 'line',
                  shape: { x1: high[0] - half, y1: high[1], x2: high[0] + half, y2: high[1] },
                  style: { stroke: '#6c786c', lineWidth: 1, opacity: 0.62 }
                }
              ]
            };
          },
          z: 7
        });
      }
      series.push({
        id: 'v_sane_cmai',
        name: 'V_sane CMAI',
        type: 'scatter',
        yAxisIndex: 1,
        data: [{
          value: [saneAnchor.cmai_age, saneAnchor.cmai],
          saneAnchor: saneAnchor
        }],
        symbol: 'triangle',
        symbolSize: 11,
        itemStyle: { color: '#1f5d8a', borderColor: '#fbf6e9', borderWidth: 1.2 },
        emphasis: { scale: 1.5 },
        z: 11
      });
    }
    if (pspPoints && pspPoints.length) {
      series.push({
        id: 'psp',
        name: yieldPspLabel(),
        type: 'scatter',
        yAxisIndex: 0,
        data: pspPoints.map(function (point) {
          return { value: [point.age, yieldPspVolume(point)], psp: point };
        }),
        symbolSize: 6.5,
        itemStyle: { color: '#66746c', opacity: 0.72, borderColor: '#fbf6e9', borderWidth: 0.6 },
        emphasis: { itemStyle: { color: '#1f3128', opacity: 1, borderColor: '#fbf6e9', borderWidth: 1 } },
        z: 6
      });
    }
    if (scanfiPoints && scanfiPoints.length) {
      series.push({
        id: 'scanfi_2025',
        name: 'SCANFI 2025 pixels',
        type: 'scatter',
        yAxisIndex: 0,
        data: scanfiPoints.map(function (point) {
          return { value: [point.age, point.vol_total], scanfi: point };
        }),
        symbol: 'circle',
        symbolSize: 5.8,
        itemStyle: {
          color: 'rgba(47, 107, 63, 0.58)',
          borderColor: '#1f4d2c',
          borderWidth: 0.8,
          opacity: 0.82
        },
        emphasis: {
          itemStyle: {
            color: 'rgba(47, 107, 63, 0.95)',
            borderColor: '#0c1f19',
            borderWidth: 1.4,
            opacity: 1
          }
        },
        z: 7
      });
    }
    if (nfiPoints && nfiPoints.length) {
      series.push({
        id: 'nfi_knn',
        name: 'NFI kNN 2011 pixels',
        type: 'scatter',
        yAxisIndex: 0,
        data: nfiPoints.map(function (point) {
          return { value: [point.age, point.vol_total], nfi: point };
        }),
        symbol: 'rect',
        symbolSize: 5,
        itemStyle: {
          color: 'rgba(217, 138, 43, 0.08)',
          borderColor: '#b56a1f',
          borderWidth: 0.9,
          opacity: 0.68
        },
        emphasis: {
          itemStyle: {
            color: 'rgba(217, 138, 43, 0.30)',
            borderColor: '#6f3608',
            borderWidth: 1.4,
            opacity: 1
          }
        },
        z: 5
      });
    }
    if (yc.showRaw) {
      series.push({
        name: 'Raw CMAI',
        type: 'scatter',
        yAxisIndex: 1,
        data: [[meta.raw_cmai_age, meta.raw_cmai]],
        symbol: 'diamond',
        symbolSize: 13,
        itemStyle: { color: '#5c665d', borderColor: '#fbf6e9', borderWidth: 1 },
        z: 9
      });
    }
    return series;
  }

  function renderYieldChart(meta, points, psp, nfi, scanfi, v2, sane) {
    var yc = state.yieldCurves;
    var chartEl = $('yield-chart');
    var pspPoints = psp ? psp.points : [];
    var nfiPoints = nfi ? nfi.points : [];
    var scanfiPoints = scanfi ? scanfi.points : [];
    var v2Line = v2 && v2.shown && v2.values && v2.values.length ? v2.values : null;
    var saneAnchor = sane && sane.shown && sane.anchor ? sane.anchor : null;
    var saneLine = saneAnchor ? saneAnchor.v_sane : null;
    if (!window.echarts) {
      showYieldError('ECharts failed to load. Check vendor/echarts.min.js.');
      return;
    }
    if (!yc.showRaw && !v2Line && !saneLine) {
      if (sane && sane.noAnchor) {
        showYieldEmpty('No V_sane anchor for this curve');
      } else if (yc.showV2 && v2 && v2.noModel) {
        showYieldEmpty('No v2 model for this curve (domain/no_ratio_model)');
      } else {
        showYieldEmpty('All sources are hidden. Turn on Raw RSYC, V2 provisional, or V_sane anchor.');
      }
      return;
    }
    var series = yieldChartSeries(meta, points, pspPoints, nfiPoints, scanfiPoints, v2, sane);
    if (!series.length) {
      showYieldEmpty('Choose a source to draw the curve.');
      return;
    }
    var xMax = yc.ageMax;
    var rawMax = 0;
    var v2Peak = 0;
    var pspValues = [];
    var scanfiValues = [];
    function percentile(values, fraction) {
      if (!values.length) return 0;
      var ordered = values.slice().sort(function (a, b) { return a - b; });
      var index = Math.min(ordered.length - 1, Math.floor((ordered.length - 1) * fraction));
      return Number(ordered[index]) || 0;
    }
    points.raw.forEach(function (point) {
      var value = Number(point[1]);
      if (value > rawMax) rawMax = value;
    });
    if (v2Line) {
      v2Line.forEach(function (value) {
        if (Number(value) > v2Peak) v2Peak = Number(value);
      });
    }
    pspPoints.forEach(function (point) {
      if (point.age > xMax) xMax = point.age;
      pspValues.push(yieldPspVolume(point));
    });
    scanfiPoints.forEach(function (point) {
      if (point.age > xMax) xMax = point.age;
      scanfiValues.push(Number(point.vol_total));
    });
    nfiPoints.forEach(function (point) {
      if (point.age > xMax) xMax = point.age;
    });
    var observationMax = Math.max(
      rawMax,
      percentile(pspValues, 0.95),
      percentile(scanfiValues, 0.95)
    );
    if (saneAnchor) {
      saneAnchor.v_sane.forEach(function (value) { if (Number(value) > observationMax) observationMax = Number(value); });
      (saneAnchor.observed || []).forEach(function (bin) {
        if (Number(bin.age) > xMax) xMax = Number(bin.age);
        if (Number(bin.p75) > observationMax) observationMax = Number(bin.p75);
      });
    }
    var volumeMax = observationMax;
    if (v2Line && yc.includeV2Scale && v2Peak > volumeMax) volumeMax = v2Peak;
    xMax = Math.ceil(xMax / 10) * 10;
    var yMax = Math.max(10, Math.ceil(volumeMax / 50) * 50);
    var scaleWarning = $('yield-scale-warning');
    var scaleToggle = $('yield-scale-v2');
    if (scaleToggle) scaleToggle.checked = !!yc.includeV2Scale;
    var clippedCount = pspValues.concat(scanfiValues).filter(function (value) {
      return Number(value) > yMax;
    }).length;
    var offScale = !!(v2Line && !yc.includeV2Scale && v2Peak > yMax);
    if (scaleWarning) {
      scaleWarning.hidden = !offScale && !clippedCount;
      if (offScale) {
        var rawRatio = rawMax > 0 ? v2Peak / rawMax : 0;
        scaleWarning.textContent = 'V2 off-scale (' + fmt(rawRatio, 1) +
          '× raw) — axis fit to raw and 95th-percentile PSP/SCANFI observations. ' +
          (clippedCount ? fmt(clippedCount, 0) + ' extreme observation point(s) are outside the axis; ' : '') +
          'Turn on “Include V2 in scale” to fit the axis to V2.';
      } else if (clippedCount) {
        scaleWarning.textContent = 'Axis fit to 95th-percentile observations; ' +
          fmt(clippedCount, 0) + ' extreme observation point(s) are outside the axis.';
      } else {
        scaleWarning.textContent = '';
      }
    }
    if (!yc.chart) yc.chart = window.echarts.init(chartEl, null, { renderer: 'canvas' });
    hideYieldLoading();
    var stateEl = $('yield-state');
    if (stateEl) stateEl.hidden = true;
    yc.chart.setOption({
      animationDuration: 350,
      textStyle: { fontFamily: 'IBM Plex Sans, Segoe UI, sans-serif', color: '#435347' },
      color: ['#7d837c', '#a94f31', '#2f6fb0', '#66746c', '#5c665d', '#d98a2b'],
      grid: { left: 12, right: 12, top: 50, bottom: 42, containLabel: true },
      legend: {
        type: 'scroll',
        top: 2,
        left: 'center',
        width: '96%',
        itemWidth: 12,
        itemHeight: 8,
        itemGap: 10,
        textStyle: { fontFamily: 'IBM Plex Mono, monospace', fontSize: 10, color: '#435347' },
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
        extraCssText: 'max-height: 360px; max-width: 340px; overflow-y: auto;',
        textStyle: { color: '#f3ead7', fontFamily: 'IBM Plex Sans, sans-serif', fontSize: 12 },
        formatter: function (params) {
          if (!params || !params.length) return '';
          function kv(label, value) {
            return '<div class="chart-tip-kv"><span>' + esc(label) + '</span><b>' + esc(value) + '</b></div>';
          }
          var pspParams = params.filter(function (param) { return param.seriesId === 'psp'; });
          var nfiParams = params.filter(function (param) { return param.seriesId === 'nfi_knn'; });
          var scanfiParams = params.filter(function (param) { return param.seriesId === 'scanfi_2025'; });
          var anchorParams = params.filter(function (param) { return param.seriesId === 'v2_anchor'; });
          var saneCmParams = params.filter(function (param) { return param.seriesId === 'v_sane_cmai'; });
          var saneObsParams = params.filter(function (param) {
            return param.seriesId === 'v_sane_obs' || param.seriesId === 'v_sane_iqr';
          });
          var curveRows = params.filter(function (param) {
            return param.seriesId !== 'psp' && param.seriesId !== 'nfi_knn' &&
              param.seriesId !== 'scanfi_2025' && param.seriesId !== 'v2_anchor' &&
              param.seriesId !== 'v_sane_cmai' && param.seriesId !== 'v_sane_obs' &&
              param.seriesId !== 'v_sane_iqr';
          }).map(function (param) {
            var value = Array.isArray(param.value) ? param.value[1] : param.value;
            var unit = String(param.seriesName).indexOf('CMAI') !== -1 ? ' m³/ha/yr' : ' m³/ha';
            return kv(param.seriesName, fmt(value, 1) + unit);
          }).join('');
          var anchorRows = anchorParams.map(function (param) {
            var anchor = param.data && param.data.anchor;
            if (!anchor) return '';
            var ratio = anchor.raw > 0 ? anchor.v2 / anchor.raw : NaN;
            return [
              '<div class="chart-tip-anchor">',
              '<div class="chart-tip-anchor-head">V100 anchor · age ' + fmt(anchor.age, 0) + '</div>',
              kv('Raw @100', fmt(anchor.raw, 1) + ' m³/ha'),
              kv('V2 @100', fmt(anchor.v2, 1) + ' m³/ha'),
              kv('V2 / raw', fmt(ratio, 4)),
              kv('R100', fmt(anchor.r100, 4)),
              anchor.source ? kv('Anchor source', String(anchor.source).replace(/_/g, ' ')) : '',
              '</div>'
            ].join('');
          }).join('');
          var saneRows = '';
          if (saneAnchor) {
            saneRows += [
              '<div class="chart-tip-sane">',
              '<div class="chart-tip-sane-head">V_sane · ' + esc(saneAnchor.domain) + ' · ' +
                esc(saneAnchor.group) + ' · ' + esc(saneAnchor.source) + '</div>',
              kv('Quality', saneAnchor.quality + (saneAnchor.thin ? ' · thin' : '') + ' · not production'),
              kv('V100', fmt(saneAnchor.v100, 1) + ' m³/ha'),
              kv('Peak', saneAnchor.peak_identified ? fmt(saneAnchor.peak, 1) + ' m³/ha @ ' + fmt(saneAnchor.peak_age, 0) + ' yr' : 'not identified'),
              kv('CMAI', fmt(saneAnchor.cmai, 2) + ' m³/ha/yr @ ' + fmt(saneAnchor.cmai_age, 0) + ' yr'),
              kv('R² · n', fmt(saneAnchor.r2, 3) + ' · ' + fmt(saneAnchor.n_obs, 0)),
              '</div>'
            ].join('');
          }
          saneCmParams.forEach(function (param) {
            var anchor = param.data && param.data.saneAnchor;
            if (!anchor) return;
            saneRows += [
              '<div class="chart-tip-sane">',
              '<div class="chart-tip-sane-head">V_sane CMAI · age ' + fmt(anchor.cmai_age, 0) + '</div>',
              kv('CMAI', fmt(anchor.cmai, 2) + ' m³/ha/yr'),
              kv('Quality', anchor.quality + (anchor.thin ? ' · thin' : '') + ' · not production'),
              '</div>'
            ].join('');
          });
          saneObsParams.slice(0, 4).forEach(function (param) {
            var bin = param.data && param.data.saneBin;
            var anchor = param.data && param.data.saneAnchor;
            if (!bin) return;
            saneRows += [
              '<div class="chart-tip-sane">',
              '<div class="chart-tip-sane-head">V_sane observed bin · age ' + fmt(bin.age, 0) + '</div>',
              kv('Median', fmt(bin.median, 1) + ' m³/ha'),
              kv('IQR', fmt(bin.p25, 1) + '–' + fmt(bin.p75, 1) + ' m³/ha'),
              kv('n', fmt(bin.n, 0)),
              anchor ? kv('Anchor', anchor.domain + ' · ' + anchor.group + ' · ' + anchor.source) : '',
              '</div>'
            ].join('');
          });
          var pspSummary = yieldOverlaySummary('psp', yc.province);
          var pspTitle = pspSummary && pspSummary.province === 'QC' ? 'QC PEP' : 'PSP';
          var pspRows = pspParams.slice(0, 6).map(function (param) {
            var point = param.data && param.data.psp;
            if (!point) return '';
            var rows = [
              '<div class="chart-tip-psp">',
              '<div class="chart-tip-psp-head">' + pspTitle + ' plot ' + esc(point.plot_id) +
                ' · visit ' + esc(point.visit) + '</div>',
              kv('Species', point.species + ' · ' + point.group)
            ];
            if (point.tsa) {
              rows.push(kv('BEC · TSA', point.bec + ' · TSA ' + point.tsa));
            } else {
              rows.push(kv('BEC · region', point.bec + ' · ' + point.reg_eco));
              rows.push(kv('Dom_bio', point.dom_bio + (point.dom_bio_name ? ' · ' + point.dom_bio_name : '')));
            }
            rows.push(kv('Age' + (pspSummary && pspSummary.province === 'QC' ? ' (core height)' : ''), point.age + ' yr'));
            rows.push(kv(
              pspSummary && pspSummary.province === 'QC' ? 'Total stem volume' : 'Whole-stem volume',
              fmt(yieldPspVolume(point), 1) + ' m³/ha'
            ));
            if (point.volume_mer !== null && point.volume_mer !== undefined) {
              rows.push(kv('Merchantable', fmt(point.volume_mer, 1) + ' m³/ha'));
            }
            if (point.volume_dwb !== null && point.volume_dwb !== undefined) {
              rows.push(kv('Net merchantable', fmt(point.volume_dwb, 1) + ' m³/ha'));
            }
            if (Number.isFinite(Number(point.n_trees))) {
              rows.push(kv(pspSummary && pspSummary.province === 'QC' ? 'Live trees' : 'Live trees ≥7.5 cm', fmt(point.n_trees, 0)));
            }
            rows.push('</div>');
            return rows.join('');
          }).join('');
          if (pspParams.length > 6) {
            pspRows += '<div class="chart-tip-note">+' + fmt(pspParams.length - 6, 0) + ' more PSP visits at this age</div>';
          }
          var nfiRows = nfiParams.slice(0, 5).map(function (param) {
            var point = param.data && param.data.nfi;
            if (!point) return '';
            return [
              '<div class="chart-tip-nfi">',
              '<div class="chart-tip-nfi-head">NFI kNN 2011 · tile ' + esc(point.tile_id) + '</div>',
              kv('Age', fmt(point.age, 1) + ' yr'),
              kv('Total volume', fmt(point.vol_total, 1) + ' m³/ha'),
              kv('Merchantable', fmt(point.vol_merch, 1) + ' m³/ha'),
              kv('Pixel', 'row ' + fmt(point.row, 0) + ' · col ' + fmt(point.col, 0)),
              '</div>'
            ].join('');
          }).join('');
          if (nfiParams.length > 5) {
            nfiRows += '<div class="chart-tip-note">+' + fmt(nfiParams.length - 5, 0) + ' more NFI kNN pixels at this age</div>';
          }
          var scanfiRows = scanfiParams.slice(0, 5).map(function (param) {
            var point = param.data && param.data.scanfi;
            if (!point) return '';
            return [
              '<div class="chart-tip-scanfi">',
              '<div class="chart-tip-scanfi-head">SCANFI 2025 · tile ' + esc(point.tile_id) + '</div>',
              kv('Age', fmt(point.age, 0) + ' yr'),
              kv('Aboveground biomass', fmt(point.biomass_t_ha, 1) + ' t/ha'),
              kv('Total volume', fmt(point.vol_total, 1) + ' m³/ha'),
              kv('Merchantable', fmt(point.vol_merch, 1) + ' m³/ha'),
              kv('Top species', point.species_top + ' · ' + fmt(point.species_share, 1) + '%'),
              kv('Mixed (<50%)', point.mixed ? 'yes' : 'no'),
              kv('Ecozone', point.ecozone + ' (' + fmt(point.ecozone_code, 0) + ')'),
              kv('Tile', point.tile_id + ' · row ' + fmt(point.row, 0) + ' · col ' + fmt(point.col, 0)),
              '</div>'
            ].join('');
          }).join('');
          if (scanfiParams.length > 5) {
            scanfiRows += '<div class="chart-tip-note">+' + fmt(scanfiParams.length - 5, 0) + ' more SCANFI 2025 pixels at this age</div>';
          }
          return '<div class="chart-tip"><div class="chart-tip-head">Age ' + esc(params[0].axisValue) +
            ' years</div>' + curveRows + anchorRows + saneRows + pspRows + scanfiRows + nfiRows + '</div>';
        }
      },
      xAxis: {
        type: 'value',
        min: 0,
        max: xMax,
        splitNumber: 8,
        name: 'Age (years)',
        nameLocation: 'middle',
        nameGap: 27,
        nameTextStyle: { fontFamily: 'IBM Plex Mono, monospace', fontSize: 10, color: '#435347' },
        axisLabel: { fontFamily: 'IBM Plex Mono, monospace', fontSize: 10, color: '#6c786c', hideOverlap: true },
        splitLine: { lineStyle: { color: 'rgba(184,165,126,0.3)', type: 'dashed' } },
        axisLine: { lineStyle: { color: '#b8a57e' } }
      },
      yAxis: [
        {
          type: 'value',
          min: 0,
          max: yMax,
          name: 'Volume (m³/ha)',
          nameLocation: 'end',
          nameGap: 8,
          nameTextStyle: { fontFamily: 'IBM Plex Mono, monospace', fontSize: 10, color: '#435347', align: 'left' },
          axisLabel: { fontFamily: 'IBM Plex Mono, monospace', fontSize: 10, color: '#6c786c', formatter: fmtAxis },
          splitLine: { lineStyle: { color: 'rgba(184,165,126,0.35)', type: 'dashed' } },
          axisLine: { show: false }
        },
        {
          type: 'value',
          min: 0,
          name: 'MAI (m³/ha/yr)',
          nameLocation: 'end',
          nameGap: 8,
          nameTextStyle: { fontFamily: 'IBM Plex Mono, monospace', fontSize: 10, color: '#8a5a22', align: 'right' },
          axisLabel: { fontFamily: 'IBM Plex Mono, monospace', fontSize: 10, color: '#8a5a22', formatter: function (value) { return fmt(value, 1); } },
          splitLine: { show: false },
          axisLine: { show: false }
        }
      ],
      series: series
    }, true);
  }

  function renderYieldCurves() {
    var yc = state.yieldCurves;
    if (!yc.index) return;
    var meta = yieldSelectedMeta();
    var province = yc.provinceData[yc.province];
    var points = meta && province ? province.curves[String(meta.curve_uid)] : null;
    if (!meta || !points) {
      if (!yc.error) showYieldEmpty('Choose a province, species, and curve.');
      return;
    }
    var psp = yieldPspSelection(meta, points);
    var scanfi = yieldScanfiSelection(meta);
    var nfi = yieldNfiSelection(meta);
    var v2 = yieldV2Selection(meta);
    var sane = yieldSaneSelection(meta);
    var cloud = yieldCloudFitRecord(meta);
    var status = yieldV2StatusRecord(meta);
    updateYieldMeta(meta, v2, sane, cloud, status);
    updateYieldSelectedStatus(status);
    updateYieldV2Warning(status, v2);
    updateYieldOverlayCaption(psp, scanfi, nfi);
    updateYieldPspNotes(psp);
    updateYieldScanfiNotes(scanfi);
    updateYieldNfiNotes(nfi);
    updateYieldV2Notes(v2);
    updateYieldV2StatusPanel(status);
    updateYieldSaneNotes(sane);
    updateYieldScanfiControls(meta);
    updateYieldNfiControls(meta);
    renderYieldChart(meta, points, psp, nfi, scanfi, v2, sane);
  }

  /* ---------------- Release badge ---------------- */

  function renderReleaseBadge() {
    var badge = $('footer-release');
    var chip = $('header-release');
    if (!badge && !chip) return;

    var publication = window.CLEWS_PUBLICATION;
    if (!publication || typeof publication !== 'object' || (!publication.release && !publication.tag)) {
      if (badge) {
        badge.textContent = 'Development build · no static release';
        badge.setAttribute('data-release', 'development');
      }
      if (chip) {
        chip.textContent = 'dev build · no static release';
        chip.setAttribute('data-release', 'development');
        chip.title = 'Development build: no static publication metadata is loaded.';
      }
      return;
    }

    var release = typeof publication.release === 'string' ? publication.release : '';
    var tag = typeof publication.tag === 'string' ? publication.tag : '';
    var commit = typeof publication.commit === 'string' ? publication.commit.slice(0, 7) : '';
    var version = (release.match(/\bv\d+(?:\.\d+)*\b/) || tag.match(/\bv\d+(?:\.\d+)*\b/) || [''])[0];
    var label = version ? 'Release ' + version : release || tag || 'Static release';
    if (badge) {
      var parts = [label];
      if (tag) parts.push(tag);
      if (commit) parts.push(commit);
      badge.textContent = parts.join(' · ');
      badge.setAttribute('data-release', tag || release);
    }
    if (chip) {
      var shortLabel = version || release || tag || 'Static release';
      chip.textContent = tag && tag !== shortLabel ? shortLabel + ' · ' + tag : shortLabel;
      chip.setAttribute('data-release', tag || release);
      chip.title = [release, tag, commit ? 'commit ' + commit : ''].filter(Boolean).join(' · ');
    }
  }

  /* ---------------- Boot ---------------- */

  async function init() {
    try {
      var bundle = await Promise.all([
        loadJSON('manifest.json'),
        loadJSON('scenarios.json'),
        loadJSON('inputs/osecan_links.json'),
        loadJSON('inputs/harvest_basis.json'),
        loadJSON('inputs/supply_curve.json'),
        loadJSON('inputs/managed_landbase.json'),
        loadJSON('inputs/operable_proxy.json'),
        loadJSON('spatial/zone_nodes.json'),
        loadJSON('economics/summary.json'),
        loadJSON('economics/national.json'),
        loadJSON('economics/national.manifest.json')
      ]);
      buildCoreState({
        manifest: bundle[0],
        scenarios: bundle[1],
        links: bundle[2],
        harvest: bundle[3],
        supply: bundle[4],
        landbase: bundle[5],
        operable: bundle[6],
        zoneNodes: bundle[7],
        economics: bundle[8],
        national: bundle[9],
        nationalManifest: bundle[10]
      });
      await initLiveMode();
      if (state.warnings.length) {
        var banner = $('fatal-banner');
        banner.hidden = false;
        banner.textContent = state.warnings.join(' ');
      }
      announce('Scenario explorer ready. ' + state.core.scenarios.scenarios.length + ' scenarios loaded.');
    } catch (error) {
      showFatal(error);
    }
  }

  window.addEventListener('resize', function () {
    if (state.dispatch.chart) state.dispatch.chart.resize();
    if (state.tradeoffChart) state.tradeoffChart.resize();
    if (state.harvestChart) state.harvestChart.resize();
    if (state.economicsChart) state.economicsChart.resize();
    if (state.nationalNetValueChart) state.nationalNetValueChart.resize();
    if (state.mapState.map) state.mapState.map.resize();
    if (state.facilities.map) state.facilities.map.resize();
    if (state.yieldCurves.chart) state.yieldCurves.chart.resize();
    if (state.tab === 'explore') {
      if (state.paretoChart) state.paretoChart.resize();
      if (state.compareChart) state.compareChart.resize();
      window.clearTimeout(state.explore.resizeTimer);
      state.explore.resizeTimer = window.setTimeout(function () {
        if (state.tab === 'explore') renderParallelCoordinates();
      }, 140);
    }
  });

  renderReleaseBadge();
  init();
})();
