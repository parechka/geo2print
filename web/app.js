// geo2print front end: map frame, generated option panels with tooltips, layer rail, 3D preview.
// Printer-agnostic: no printer, filament or slicer assumptions anywhere in the UI.
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';

// ------------------------------------------------------------------ i18n
const T = {
  en: {
    searchPh: 'Find a place or paste "lat, lon"', detail: 'Detail level', frameHere: 'Frame map centre',
    zoomFrame: 'Zoom to frame', emptyPreview: 'Set the frame on the map and press Generate.',
    viewIso: 'Iso', viewTop: 'Top', viewClose: 'Close-up', expand: 'Expand', collapse: 'Collapse',
    generate: 'Generate', cancel: 'Cancel', themeDark: 'Dark', themeLight: 'Light',
    p_max: 'Max detail', p_balanced: 'Balanced', p_coarse: 'Coarse', p_custom: 'Custom',
    b_osm: 'OSM', b_light: 'Grey', b_sat: 'Satellite', changed: n => `${n} changed`,
    queued: 'Queued…', done: 'Done', error: 'Error', cancelled: 'Cancelled',
    s_size: 'Size', s_outer: 'Outer size (with ledge)', s_scale: 'Scale', s_tris: 'Triangles', s_vol: 'Volume',
    s_bld: 'Buildings', s_models: 'Detailed models', s_trees: 'Trees', s_removed: 'Junk shells removed',
    s_nm: 'Slicer check', nmOk: (n) => n ? `0 non-manifold edges ✓ (repaired ${n})` : '0 non-manifold edges ✓',
    nmBad: (n) => `${n} non-manifold edges left — run your slicer's repair`,
    tipNm: 'Vertices are welded by identical coordinates exactly like a slicer does, then every edge must belong to exactly 2 faces.',
    f_tile_stl: 'Single closed body', f_tile_3mf: '3MF, one object',
    f_layers_3mf: '3MF, one object; parts in layer order 1–5, pre-assigned to extruders 1–5', f_layer: k => `Layer: ${k}`,
    f_report: 'Build report and all options',
    yandexNote: 'Yandex has no open export and its terms forbid automated extraction. Use for personal experiments only. Coverage is detailed in Russia, Belarus, Kazakhstan, Uzbekistan and Türkiye; elsewhere buildings may be missing.',
    bigFrame: 'Large frame: building it may take minutes. Small features will be merged at this scale.',
    tipPreviewColor: 'Preview colour only — not written to the files.', tintBtn: 'Tint',
    tipTint: 'Tint roads, water and vegetation in the preview so you can judge readability. The file is still one body.',
    tipSun: 'Sun height in the preview: lower = longer shadows, streets and lawns read better.',
    tipExpand: 'Enlarge the 3D preview (Esc to return). Generate, the log and the results stay at hand in a floating panel.',
    tipFpMin: 'Show or hide the log and results; Generate stays.', tipLayer: 'Click the spool to change the preview colour; the eye hides the layer.',
    tipBase: 'Base: ground, terrain, frame ledge and rim', tipRoads: 'Roads: carriageways and railways, without sidewalks and paths',
    tipBuildings: 'Buildings, detailed models and spires', tipWater: 'Water: rivers, lakes, fountains', tipVegetation: 'Vegetation: parks, lawns, forest, trees',
  },
  ru: {
    searchPh: 'Найти место или вставить «широта, долгота»', detail: 'Детализация', frameHere: 'Кадр в центр карты',
    zoomFrame: 'Показать кадр', emptyPreview: 'Поставьте кадр на карте и нажмите «Сгенерировать».',
    viewIso: 'Изо', viewTop: 'Сверху', viewClose: 'Крупно', expand: 'Развернуть', collapse: 'Свернуть',
    generate: 'Сгенерировать', cancel: 'Отменить', themeDark: 'Тёмная', themeLight: 'Светлая',
    p_max: 'Макс. детали', p_balanced: 'Сбалансированно', p_coarse: 'Обобщённо', p_custom: 'Своя',
    b_osm: 'OSM', b_light: 'Серая', b_sat: 'Спутник', changed: n => `изменено: ${n}`,
    queued: 'В очереди…', done: 'Готово', error: 'Ошибка', cancelled: 'Отменено',
    s_size: 'Размер', s_outer: 'Внешний размер (с краем)', s_scale: 'Масштаб', s_tris: 'Треугольники', s_vol: 'Объём',
    s_bld: 'Здания', s_models: 'Детальные модели', s_trees: 'Деревья', s_removed: 'Убрано мусора',
    s_nm: 'Проверка для слайсера', nmOk: (n) => n ? `0 non-manifold рёбер ✓ (исправлено ${n})` : '0 non-manifold рёбер ✓',
    nmBad: (n) => `осталось ${n} non-manifold рёбер — запустите починку в слайсере`,
    tipNm: 'Вершины свариваются по совпадающим координатам, как в слайсере, после чего каждое ребро должно принадлежать ровно двум граням.',
    f_tile_stl: 'Одно замкнутое тело', f_tile_3mf: '3MF, один объект',
    f_layers_3mf: '3MF, один объект; части по порядку слоёв 1–5, назначены на экструдеры 1–5', f_layer: k => `Слой: ${k}`,
    f_report: 'Отчёт сборки и все параметры',
    yandexNote: 'У Яндекса нет открытой выгрузки, а условия сервиса запрещают автоматическое извлечение данных. Только для личных экспериментов. Подробные данные — Россия, Беларусь, Казахстан, Узбекистан, Турция; в других странах зданий может не быть.',
    bigFrame: 'Большой кадр: сборка может занять минуты. Мелкие детали в таком масштабе сольются.',
    tipPreviewColor: 'Только цвет превью — в файлы не пишется.', tintBtn: 'Подкрасить',
    tipTint: 'Подкрасить дороги, воду и зелень в превью, чтобы оценить читаемость. Файл остаётся одним телом.',
    tipSun: 'Высота солнца в превью: ниже — длиннее тени, улицы и газоны читаются лучше.',
    tipExpand: 'Увеличить 3D-превью (Esc — вернуть). «Сгенерировать», журнал и результаты остаются под рукой в плавающей панели.',
    tipFpMin: 'Показать или скрыть журнал и результаты; кнопка генерации остаётся.', tipLayer: 'Клик по катушке — цвет превью; глаз скрывает слой.',
    tipBase: 'Основа: земля, рельеф, края под рамку и бортик', tipRoads: 'Дороги: проезжие части и железные дороги, без тротуаров и тропинок',
    tipBuildings: 'Здания, детальные модели и шпили', tipWater: 'Вода: реки, озёра, фонтаны', tipVegetation: 'Растительность: парки, газоны, лес, деревья',
  },
};
const store = {
  get(k, d) { try { const v = localStorage.getItem('g2p.' + k); return v === null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v) { try { localStorage.setItem('g2p.' + k, JSON.stringify(v)); } catch { /* private mode */ } },
};
let lang = store.get('lang', 'en');
const t = (k, ...a) => { const v = (T[lang] || T.en)[k]; return typeof v === 'function' ? v(...a) : (v ?? k); };
const L = o => (o && typeof o === 'object') ? (o[lang] ?? o.en ?? '') : (o ?? '');
const $ = s => document.querySelector(s);
const fmt = (v, d = 2) => Number(v).toLocaleString(lang === 'ru' ? 'ru-RU' : 'en-US', { maximumFractionDigits: d });
const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

// ------------------------------------------------------------------ state
let schema, S = {}, D = {}, ctrls = {}, items = {};
let colors = {}, visible = {};

async function init() {
  schema = await fetch('/api/schema').then(r => r.json());
  D = schema.defaults;
  // v2: храним только отличия от умолчаний (старый ключ 'opts' хранил всё и замораживал старые умолчания)
  const saved = store.get('opts.v2', null) ?? (() => { const o = store.get('opts', {}); return { center_lat: o.center_lat, center_lon: o.center_lon }; })();
  S = Object.assign({}, D);
  for (const [k, v] of Object.entries(saved || {})) if (v != null && (k in D)) S[k] = v;
  colors = Object.assign(Object.fromEntries(schema.layers.map(l => [l.key, l.color])), { single: '#D9D6CE' }, store.get('colors', {}));
  visible = Object.fromEntries(schema.layers.map(l => [l.key, true]));
  for (const g of schema.groups) for (const it of g.items) items[it.key] = it;
  initTips();
  initMap();
  init3d();
  renderAll();
  bind();
}
function save() {
  const diff = {};
  for (const k of Object.keys(S)) if (JSON.stringify(S[k]) !== JSON.stringify(D[k])) diff[k] = S[k];
  store.set('opts.v2', diff);
  store.set('colors', colors);
}

// ------------------------------------------------------------------ tooltips (hover + keyboard focus)
let tipTimer = null;
function initTips() {
  const tip = $('#tip');
  const show = el => {
    const txt = el.dataset.tip;
    if (!txt) return;
    tip.innerHTML = el.dataset.tipTitle ? `<b>${esc(el.dataset.tipTitle)}</b>${esc(txt)}` : esc(txt);
    const r = el.getBoundingClientRect();
    tip.style.left = '0px'; tip.style.top = '0px';
    tip.classList.add('on');
    const tw = tip.offsetWidth, th = tip.offsetHeight;
    let x = Math.min(window.innerWidth - tw - 8, Math.max(8, r.left));
    let y = r.bottom + 6;
    if (y + th > window.innerHeight - 8) y = r.top - th - 6;
    tip.style.left = `${x}px`; tip.style.top = `${y}px`;
  };
  const hide = () => { clearTimeout(tipTimer); tip.classList.remove('on'); };
  document.addEventListener('mouseover', e => {
    const el = e.target.closest('[data-tip]');
    clearTimeout(tipTimer);
    if (!el) { hide(); return; }
    tipTimer = setTimeout(() => show(el), 280);
  });
  // клавиатурный фокус показывает подсказку; клик мышью — нет (иначе она «залипает»)
  document.addEventListener('focusin', e => { const el = e.target.closest('[data-tip]'); if (el && e.target.matches(':focus-visible')) show(el); });
  document.addEventListener('mousedown', hide, true);
  document.addEventListener('focusout', hide);
  document.addEventListener('scroll', hide, true);
}
function setTip(el, text, title) {
  if (!el) return;
  if (text) { el.dataset.tip = text; if (title) el.dataset.tipTitle = title; else delete el.dataset.tipTitle; }
  else { delete el.dataset.tip; delete el.dataset.tipTitle; }
}

// ------------------------------------------------------------------ static text, theme
function applyStatic() {
  document.documentElement.lang = lang;
  document.querySelectorAll('[data-i18n]').forEach(el => { el.textContent = t(el.dataset.i18n); });
  document.querySelectorAll('[data-i18n-placeholder]').forEach(el => { el.placeholder = t(el.dataset.i18nPlaceholder); });
  document.querySelectorAll('#lang button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.lang === lang)));
  const theme = store.get('theme', 'dark');
  document.querySelectorAll('#theme button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.themeV === theme)));
  setTip($('#singleColor'), t('tipPreviewColor'));
  setTip($('#expand'), t('tipExpand'));
  setTip($('#fpMin'), t('tipFpMin'));
  setTip($('#tint'), t('tipTint'));
  setTip($('#sunWrap'), t('tipSun'));
  $('#expand').textContent = $('#viewport').classList.contains('max') ? t('collapse') : t('expand');
}
function setTheme(v) {
  store.set('theme', v);
  if (v === 'light') document.documentElement.dataset.theme = 'light'; else delete document.documentElement.dataset.theme;
  applyStatic();
  applySceneTheme();
}

function renderAll() {
  applyStatic();
  renderPresets();
  renderGroups();
  renderBasemaps();
  renderRail();
  updateReadout();
  updateNotice();
  drawFrame();
  if (lastResult) { showResult(lastResult, false); setProgress(100, t('done')); }
}

// ------------------------------------------------------------------ deps (enabled state)
const DEPS = {
  height_m: s => !s.square,
  yandex_models: s => s.buildings_src === 'yandex', yandex_meshes: s => s.buildings_src === 'yandex',
  exag_terrain: s => s.terrain, terrain_smooth: s => s.terrain, grid_mm: s => s.terrain,
  rim_above_mm: s => s.rim_mm > 0, ledge_h_mm: s => s.ledge_mm > 0, label_text: s => s.label,
  color_layer_mm: s => s.color_mode === 'multi',
  islands_rank_max: s => s.roads && s.islands !== 'keep', merge_carriageways_m: s => s.roads && s.islands !== 'keep',
  road_fill_holes_m2: s => s.roads && s.islands !== 'keep',
};
for (const k of ['exag_buildings', 'max_height_mm', 'min_visible_mm', 'default_height_m', 'level_height_m', 'min_building_mm2',
  'merge_gap_mm', 'min_hole_mm2', 'simplify_bld_m', 'roof_shapes', 'landmark_mode']) DEPS[k] = s => s.buildings;
for (const k of ['road_ranks', 'road_mode', 'road_depth_mm', 'road_width_scale', 'road_min_width_mm', 'islands', 'road_simplify_m'])
  DEPS[k] = s => s.roads;
for (const k of ['water_kinds', 'water_depth_mm', 'min_water_mm2', 'water_lines']) DEPS[k] = s => s.water;
for (const k of ['veg_kinds', 'veg_mode', 'veg_height_mm', 'min_veg_mm2', 'cut_paths']) DEPS[k] = s => s.vegetation;
for (const k of ['tree_source', 'tree_spacing_m', 'tree_crown_m', 'tree_height_m', 'tree_shape', 'tree_min_mm']) DEPS[k] = s => s.trees;
for (const k of ['rail_kinds', 'rail_yards', 'rail_width_m', 'rail_merge_m']) DEPS[k] = s => s.rails;
DEPS.road_mode = DEPS.road_depth_mm = s => s.roads || s.rails;      // railways share the road layer
DEPS.landmark_mode = s => s.buildings && s.buildings_src === 'yandex';
DEPS.landmark_block_mm = s => s.buildings && s.buildings_src === 'yandex' && s.landmark_mode === 'blocky';
const enabled = k => (DEPS[k] ? DEPS[k](S) : true);

// ------------------------------------------------------------------ option panels
function isDefault(k) { return JSON.stringify(S[k]) === JSON.stringify(D[k]); }
function defText(it) {
  const d = D[it.key];
  if (it.type === 'num') return `${fmt(d, 3)}${it.unit ? ' ' + it.unit : ''}`;
  if (it.type === 'bool') return d ? (lang === 'ru' ? 'вкл.' : 'on') : (lang === 'ru' ? 'выкл.' : 'off');
  if (it.type === 'select') return L(it.choices.find(c => c.v === d)?.t);
  if (it.type === 'multi') return it.choices.filter(c => d.map(String).includes(String(c.v))).map(c => L(c.t)).join(', ') || '—';
  return d || '—';
}
function tipFor(it) {
  const base = L(it.tip);
  const dl = lang === 'ru' ? 'По умолчанию' : 'Default';
  return `${base}${base ? ' ' : ''}${dl}: ${defText(it)}.`;
}

function renderGroups() {
  const host = $('#groups');
  const open = store.get('open', ['frame', 'src', 'roads']);
  host.innerHTML = '';
  ctrls = {};
  for (const g of schema.groups) {
    const det = document.createElement('details');
    det.className = 'group';
    det.dataset.id = g.id;
    det.open = open.includes(g.id);
    det.addEventListener('toggle', () => {
      const o = new Set(store.get('open', ['frame', 'src', 'roads']));
      det.open ? o.add(g.id) : o.delete(g.id);
      store.set('open', [...o]);
    });
    const sum = document.createElement('summary');
    sum.innerHTML = `<span>${esc(L(g.title))}</span><span class="changed"></span>`;
    if (L(g.tip)) setTip(sum.firstChild, L(g.tip));
    det.appendChild(sum);
    const body = document.createElement('div');
    body.className = 'group-body';
    if (L(g.tip)) { const p = document.createElement('p'); p.className = 'group-hint'; p.textContent = L(g.tip); body.appendChild(p); }
    for (const it of g.items) body.appendChild(makeCtl(it));
    det.appendChild(body);
    host.appendChild(det);
  }
  refreshCtlState();
}

function labelEl(it) {
  const s = document.createElement('span');
  s.className = 'name';
  s.textContent = L(it.label);
  setTip(s, tipFor(it), L(it.label));
  return s;
}

function makeCtl(it) {
  const k = it.key;
  let el;
  if (it.type === 'num') {
    el = $('#tpl-num').content.firstElementChild.cloneNode(true);
    el.querySelector('.name').replaceWith(labelEl(it));
    el.querySelector('.unit').textContent = it.unit || '';
    const r = el.querySelector('input[type=range]'), n = el.querySelector('input[type=number]');
    Object.assign(r, { min: it.min, max: it.max, step: it.step });
    Object.assign(n, { min: it.min, max: it.max, step: it.step });
    n.setAttribute('aria-label', L(it.label));
    r.setAttribute('aria-label', L(it.label));
    const set = v => { r.value = v; n.value = +(+v).toFixed(4); r.style.setProperty('--p', `${(v - it.min) / (it.max - it.min) * 100}%`); };
    r.addEventListener('input', () => { set(+r.value); change(k, +r.value); });
    n.addEventListener('change', () => { let v = +n.value; if (Number.isNaN(v)) v = S[k]; v = Math.min(it.max, Math.max(it.min, v)); set(v); change(k, v); });
    set(S[k]);
    ctrls[k] = { el, set };
  } else if (it.type === 'bool') {
    el = document.createElement('label');
    el.className = 'ctl switch';
    el.innerHTML = '<input type="checkbox">';
    el.appendChild(labelEl(it));
    const c = el.querySelector('input');
    c.checked = !!S[k];
    c.addEventListener('change', () => change(k, c.checked));
    ctrls[k] = { el, set: v => { c.checked = !!v; } };
  } else if (it.type === 'select' || it.type === 'multi') {
    el = document.createElement('div');
    el.className = 'ctl';
    const row = document.createElement('div');
    row.className = 'row';
    row.appendChild(labelEl(it));
    el.appendChild(row);
    const box = document.createElement('div');
    box.className = it.type === 'select' ? 'seg wide' : 'chips';
    box.setAttribute('role', 'group');
    box.setAttribute('aria-label', L(it.label));
    const setB = () => box.querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(
      it.type === 'select' ? b.dataset.v === String(S[k]) : (S[k] || []).map(String).includes(b.dataset.v))));
    for (const ch of it.choices) {
      const b = document.createElement('button');
      b.type = 'button';
      b.textContent = L(ch.t);
      b.dataset.v = ch.v;
      setTip(b, L(ch.tip));
      b.addEventListener('click', () => {
        if (it.type === 'select') change(k, ch.v);
        else {
          const cur = new Set((S[k] || []).map(String));
          cur.has(String(ch.v)) ? cur.delete(String(ch.v)) : cur.add(String(ch.v));
          change(k, it.choices.map(c => c.v).filter(v => cur.has(String(v))));
        }
        setB();
      });
      box.appendChild(b);
    }
    setB();
    el.appendChild(box);
    ctrls[k] = { el, set: setB };
  } else if (it.type === 'text') {
    el = document.createElement('label');
    el.className = 'ctl';
    const row = document.createElement('span');
    row.className = 'row';
    row.appendChild(labelEl(it));
    el.appendChild(row);
    const i = document.createElement('input');
    i.type = 'text'; i.maxLength = 40; i.value = S[k] || '';
    i.addEventListener('input', () => change(k, i.value));
    el.appendChild(i);
    ctrls[k] = { el, set: v => { i.value = v || ''; } };
  }
  return el;
}

function refreshCtlState() {
  for (const [k, c] of Object.entries(ctrls)) {
    c.el.classList.toggle('off', !enabled(k));
    c.el.classList.toggle('mod', !isDefault(k));
    c.el.querySelectorAll('input,button,select').forEach(x => { x.disabled = !enabled(k); });
  }
  document.querySelectorAll('details.group').forEach(det => {
    const g = schema.groups.find(x => x.id === det.dataset.id);
    const n = g.items.filter(it => !isDefault(it.key)).length;
    det.querySelector('.changed').textContent = n ? t('changed', n) : '';
  });
  markPreset();
}

function change(k, v, { silent = false } = {}) {
  S[k] = v;
  if (k === 'square' && v) { S.height_m = S.width_m; ctrls.height_m?.set(S.height_m); }
  if (k === 'width_m' && S.square) { S.height_m = v; ctrls.height_m?.set(v); }
  save();
  if (!silent) refreshCtlState();
  if (['width_m', 'height_m', 'rotation_deg', 'square', 'tile_mm', 'ledge_mm'].includes(k)) { drawFrame(); updateReadout(); }
  if (k.endsWith('_src')) updateNotice();
  if (['color_mode', 'road_mode', 'road_depth_mm', 'veg_mode', 'veg_height_mm', 'water_depth_mm', 'exag_buildings', 'base_mm'].includes(k)) renderRail();
}

// ------------------------------------------------------------------ detail slider
// 0 = coarse, 50 = balanced (the defaults), 100 = max. Numbers are interpolated between the
// neighbouring anchors and rounded to the option's step; choices come from the nearest anchor.
function detailParams(d) {
  const P = schema.presets, out = {};
  const [a, b, f] = d >= 50 ? [P.balanced, P.max, (d - 50) / 50] : [P.coarse, P.balanced, d / 50];
  for (const k of Object.keys(P.balanced)) {
    const va = a[k], vb = b[k];
    if (typeof va === 'number' && typeof vb === 'number') {
      const st = items[k]?.step || 0.01;
      out[k] = +(Math.round((va + (vb - va) * f) / st) * st).toFixed(6);
    } else out[k] = f < 0.5 ? va : vb;
  }
  return out;
}
function detailOfState() {
  for (let d = 0; d <= 100; d += 5) {
    const p = detailParams(d);
    if (Object.entries(p).every(([k, v]) => JSON.stringify(S[k]) === JSON.stringify(v))) return d;
  }
  return null;
}
function renderPresets() {
  const r = $('#detail');
  setTip($('#detailWrap'), L(schema.detail_tip), t('detail'));
  r.oninput = () => {
    const d = +r.value;
    for (const [k, v] of Object.entries(detailParams(d))) { S[k] = v; ctrls[k]?.set(v); }
    store.set('detail', d);
    save();
    refreshCtlState();
  };
  markPreset();
}
function markPreset() {
  const d = detailOfState();
  const r = $('#detail');
  if (d !== null) { r.value = d; store.set('detail', d); } else r.value = store.get('detail', 50);
  const name = d === null ? t('p_custom') : d === 0 ? t('p_coarse') : d === 50 ? t('p_balanced') : d === 100 ? t('p_max') : String(d);
  $('#detailVal').textContent = d === null || [0, 50, 100].includes(d) ? name : `${d} / 100`;
  $('#detailWrap').classList.toggle('custom', d === null);
}

// ------------------------------------------------------------------ readout / notice
function scaleN() { return S.width_m * 1000 / S.tile_mm; }
function tileDims() {
  const h = S.square ? S.width_m : S.height_m;
  const th = h * S.tile_mm / S.width_m;
  const L2 = 2 * (S.ledge_mm || 0);
  return { h, tw: S.tile_mm, th, ow: S.tile_mm + L2, oh: th + L2 };
}
function updateReadout() {
  const d = tileDims();
  const outer = S.ledge_mm > 0 ? ` <span title="${lang === 'ru' ? 'с краем под рамку' : 'with frame ledge'}">(${fmt(d.ow, 0)}×${fmt(d.oh, 0)})</span>` : '';
  $('#readout').innerHTML =
    `<b>${fmt(S.width_m / 1000)}×${fmt(d.h / 1000)}</b> km<span class="sep">|</span>` +
    `<b>1:${fmt(Math.round(scaleN() / 10) * 10, 0)}</b><span class="sep">|</span>` +
    `<b>${fmt(d.tw, 0)}×${fmt(d.th, 0)}</b> mm${outer}<span class="sep">|</span>` +
    `${S.center_lat.toFixed(5)}, ${S.center_lon.toFixed(5)}`;
}
function updateNotice() {
  const msgs = [];
  if ([S.buildings_src, S.roads_src, S.vegetation_src].some(v => v === 'yandex' || v === 'both')) msgs.push(t('yandexNote'));
  if (S.width_m * (S.square ? S.width_m : S.height_m) > 9e6) msgs.push(t('bigFrame'));
  const n = $('#notice');
  n.hidden = !msgs.length;
  n.textContent = msgs.join(' ');
}

// ------------------------------------------------------------------ map + frame
let map, frameLayer, maskLayer, hMove, hSize, hRot, labelMarker, baseLayers = {}, curBase;
const L_ = window.L;
const BASES = {
  osm: () => L_.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',
    { maxZoom: 19, attribution: '© OpenStreetMap contributors' }),
  light: () => L_.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}',
    { maxZoom: 18, maxNativeZoom: 16, attribution: 'Tiles © Esri — Esri, HERE, Garmin, © OpenStreetMap contributors' }),
  sat: () => L_.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
    { maxZoom: 19, attribution: 'Imagery © Esri, Maxar, Earthstar Geographics' }),
};

function initMap() {
  map = L_.map('map', { zoomControl: true, attributionControl: true }).setView([S.center_lat, S.center_lon], 15);
  frameLayer = L_.polygon([], { color: '#E2378E', weight: 2, fill: false, interactive: false }).addTo(map);
  maskLayer = L_.polygon([], { stroke: false, fillColor: '#0B0D10', fillOpacity: 0.28, interactive: false }).addTo(map);
  const icon = (cls) => L_.divIcon({ className: cls, html: '<i></i>', iconSize: [14, 14] });
  hMove = L_.marker([0, 0], { icon: icon('h-move'), draggable: true, keyboard: true }).addTo(map);
  hSize = L_.marker([0, 0], { icon: icon('h-size'), draggable: true }).addTo(map);
  hRot = L_.marker([0, 0], { icon: icon('h-rot'), draggable: true }).addTo(map);
  labelMarker = L_.marker([0, 0], { icon: L_.divIcon({ className: '', html: '', iconSize: [0, 0] }), interactive: false }).addTo(map);
  hMove.on('drag', e => { const p = e.target.getLatLng(); S.center_lat = p.lat; S.center_lon = p.lng; drawFrame(); updateReadout(); });
  hMove.on('dragend', () => { save(); drawFrame(); });
  hSize.on('drag', e => {
    const [dx, dy] = ll2m(e.target.getLatLng());
    const a = -S.rotation_deg * Math.PI / 180;
    const fx = dx * Math.cos(a) - dy * Math.sin(a), fy = dx * Math.sin(a) + dy * Math.cos(a);
    let w = Math.max(100, Math.min(8000, Math.round(Math.abs(fx) * 2 / 10) * 10));
    let h = Math.max(100, Math.min(8000, Math.round(Math.abs(fy) * 2 / 10) * 10));
    if (S.square) { w = h = Math.max(w, h); }
    S.width_m = w; S.height_m = h;
    ctrls.width_m?.set(w); ctrls.height_m?.set(h);
    drawFrame(); updateReadout();
  });
  hSize.on('dragend', () => { save(); refreshCtlState(); drawFrame(); });
  hRot.on('drag', e => {
    const [dx, dy] = ll2m(e.target.getLatLng());
    S.rotation_deg = Math.round(Math.atan2(-dx, dy) * 180 / Math.PI);
    ctrls.rotation_deg?.set(S.rotation_deg);
    drawFrame(); updateReadout();
  });
  hRot.on('dragend', () => { save(); refreshCtlState(); drawFrame(); });
  map.on('zoomend', () => drawFrame());
}
function setBase(id, persist = false) {
  if (!BASES[id]) id = 'osm';
  if (curBase) map.removeLayer(curBase);
  curBase = (baseLayers[id] ||= BASES[id]());
  curBase.addTo(map);
  curBase.bringToBack();
  if (persist) store.set('basemap', id);
  document.querySelectorAll('#basemap button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.b === id)));
}
function renderBasemaps() {
  const host = $('#basemap');
  host.innerHTML = '';
  for (const id of ['osm', 'light', 'sat']) {
    const b = document.createElement('button');
    b.type = 'button'; b.dataset.b = id; b.textContent = t('b_' + id);
    b.addEventListener('click', () => setBase(id, true));
    host.appendChild(b);
  }
  setBase(store.get('basemap', 'osm'));
}

const M_LAT = 111320;
function m2ll(dx, dy) { return [S.center_lat + dy / M_LAT, S.center_lon + dx / (M_LAT * Math.cos(S.center_lat * Math.PI / 180))]; }
function ll2m(p) { return [(p.lng - S.center_lon) * M_LAT * Math.cos(S.center_lat * Math.PI / 180), (p.lat - S.center_lat) * M_LAT]; }
function rot(x, y) { const a = S.rotation_deg * Math.PI / 180; return [x * Math.cos(a) - y * Math.sin(a), x * Math.sin(a) + y * Math.cos(a)]; }
const dragging = m => m?.dragging?._draggable?._moving;

function drawFrame() {
  if (!map) return;
  const w = S.width_m, h = S.square ? S.width_m : S.height_m;
  const corners = [[-w / 2, -h / 2], [w / 2, -h / 2], [w / 2, h / 2], [-w / 2, h / 2]].map(([x, y]) => m2ll(...rot(x, y)));
  frameLayer.setLatLngs(corners);
  maskLayer.setLatLngs([[[-85, -400], [-85, 400], [85, 400], [85, -400]], corners]);
  if (!dragging(hMove)) hMove.setLatLng([S.center_lat, S.center_lon]);
  if (!dragging(hSize)) hSize.setLatLng(m2ll(...rot(w / 2, h / 2)));
  if (!dragging(hRot)) hRot.setLatLng(m2ll(...rot(0, h / 2 + Math.max(h * 0.08, 40))));
  const d = tileDims();
  labelMarker.setLatLng(m2ll(...rot(0, h / 2)));
  labelMarker.setIcon(L_.divIcon({
    className: '', iconSize: [0, 0],
    html: `<span class="frame-label">${fmt(w / 1000)}×${fmt(h / 1000)} km · 1:${fmt(Math.round(scaleN() / 10) * 10, 0)} · ${fmt(d.tw, 0)}×${fmt(d.th, 0)} mm${S.rotation_deg ? ` · ${S.rotation_deg}°` : ''}</span>`,
  }));
}

// ------------------------------------------------------------------ layer rail (layers mode only)
function offText(mode, amount) {
  const a = (+amount).toFixed(2);
  return mode === 'recess' ? `↓ ${a}` : mode === 'raise' ? `↑ ${a}` : '= 0';
}
function renderRail() {
  const host = $('#rail');
  const multi = S.color_mode === 'multi';
  host.hidden = !multi;
  $('#singleColor').hidden = multi;
  $('#tint').hidden = multi;
  $('#singleColor').style.setProperty('--c', colors.single);
  $('#singleColor input').value = colors.single;
  host.innerHTML = '';
  if (!multi) return;
  schema.layers.forEach((l, i) => {
    const off = { roads: offText(S.road_mode, S.road_depth_mm), vegetation: offText(S.veg_mode, S.veg_height_mm),
      water: `↓ ${(+S.water_depth_mm).toFixed(2)}`, buildings: `× ${(+S.exag_buildings).toFixed(1)}`,
      base: `${(+S.base_mm).toFixed(1)} mm` }[l.key] || '';
    const d = document.createElement('div');
    d.className = 'slot' + (visible[l.key] === false ? ' hidden-layer' : '');
    const name = L(l.name);
    d.innerHTML = `<span class="num">${i + 1}</span>
      <label class="spool" style="--c:${colors[l.key]}"><input type="color" value="${colors[l.key]}" aria-label="${esc(name)}"></label>
      <span class="lname">${esc(name)}</span><span class="loff">${off}</span>
      <button type="button" class="eye" aria-pressed="${visible[l.key] !== false}" aria-label="Show/hide">◉</button>`;
    setTip(d.querySelector('.spool'), `${t('tip' + l.key[0].toUpperCase() + l.key.slice(1))}. ${t('tipLayer')}`);
    const inp = d.querySelector('input');
    inp.addEventListener('input', () => {
      colors[l.key] = inp.value;
      d.querySelector('.spool').style.setProperty('--c', inp.value);
      save();
      recolor();
    });
    d.querySelector('.eye').addEventListener('click', e => {
      visible[l.key] = !(visible[l.key] !== false);
      e.currentTarget.setAttribute('aria-pressed', String(visible[l.key]));
      d.classList.toggle('hidden-layer', !visible[l.key]);
      recolor();
    });
    host.appendChild(d);
  });
}

// ------------------------------------------------------------------ 3D preview
let renderer, scene, camera, controls, floor, modelRoot, modelInfo, hemi, sun;
let sunElev = store.get('sunElev', 32);
function setSun(elev) {
  sunElev = elev;
  const e = elev * Math.PI / 180, az = -148 * Math.PI / 180, r = 420;
  sun.position.set(r * Math.cos(e) * Math.cos(az), r * Math.sin(e), -r * Math.cos(e) * Math.sin(az));
  store.set('sunElev', elev);
}
function init3d() {
  const canvas = $('#view3d');
  renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  scene = new THREE.Scene();
  camera = new THREE.PerspectiveCamera(32, 1, 1, 8000);
  controls = new OrbitControls(camera, canvas);
  controls.enableDamping = true;
  controls.maxPolarAngle = Math.PI * 0.495;
  hemi = new THREE.HemisphereLight(0xffffff, 0x7d838a, 0.75);
  scene.add(hemi);
  scene.add(new THREE.AmbientLight(0xffffff, 0.12));
  const fill = new THREE.DirectionalLight(0xdfe6ee, 0.4);   // fill from the opposite side: walls away from the sun stay readable
  fill.position.set(240, 160, -200);
  scene.add(fill);
  sun = new THREE.DirectionalLight(0xfff6ea, 2.3);
  setSun(sunElev);      // low sun: recessed streets and raised lawns cast readable shadows
  sun.castShadow = true;
  sun.shadow.mapSize.set(4096, 4096);
  Object.assign(sun.shadow.camera, { left: -300, right: 300, top: 300, bottom: -300, near: 10, far: 1500 });
  sun.shadow.bias = -0.0003;
  sun.shadow.normalBias = 0.15;
  scene.add(sun);
  applySceneTheme();
  setView('iso');
  new ResizeObserver(resize3d).observe($('#viewport'));
  resize3d();
  (function loop() { requestAnimationFrame(loop); controls.update(); renderer.render(scene, camera); })();
}
function makeFloor(size) {
  // neutral measuring floor: 10 mm grid, 50 mm major lines; no printer-specific bed
  const light = document.documentElement.dataset.theme === 'light';
  const n = Math.ceil(size / 50) * 50;
  const g = new THREE.Group();
  const plane = new THREE.Mesh(new THREE.PlaneGeometry(n * 2, n * 2),
    new THREE.ShadowMaterial({ opacity: light ? 0.18 : 0.38 }));
  plane.rotation.x = -Math.PI / 2;
  plane.receiveShadow = true;
  g.add(plane);
  const minor = new THREE.GridHelper(n * 2, n * 2 / 10, light ? 0xc7ccd2 : 0x2a3036, light ? 0xc7ccd2 : 0x2a3036);
  const major = new THREE.GridHelper(n * 2, n * 2 / 50, light ? 0xa7aeb6 : 0x3b434c, light ? 0xa7aeb6 : 0x3b434c);
  minor.position.y = -0.05; major.position.y = -0.04;
  g.add(minor, major);
  return g;
}
function applySceneTheme() {
  if (!scene) return;
  if (floor) { scene.remove(floor); floor.traverse(o => { o.geometry?.dispose(); o.material?.dispose?.(); }); }
  floor = makeFloor(modelInfo ? Math.max(modelInfo.w, modelInfo.d) : 260);
  scene.add(floor);
}
function resize3d() {
  const el = $('#viewport');
  renderer.setSize(el.clientWidth, el.clientHeight, false);
  camera.aspect = el.clientWidth / Math.max(el.clientHeight, 1);
  camera.updateProjectionMatrix();
}
function setView(v) {
  const s = modelInfo ? Math.max(modelInfo.w, modelInfo.d) * 1.15 : 260;
  const fit = 1 / Math.min(1, camera.aspect);
  controls.target.set(0, modelInfo ? modelInfo.h * 0.25 : 0, 0);
  if (v === 'top') camera.position.set(0.001, s * 1.85 * fit, 0.001);
  else if (v === 'close') { camera.position.set(-s * 0.2, s * 0.24, s * 0.28); controls.target.set(0, 4, 0); }
  else camera.position.set(-s * 0.78 * fit, s * 0.95 * fit, s * 1.05 * fit);
  camera.lookAt(controls.target);
  controls.update();
}
function matFor(key) {
  return new THREE.MeshStandardMaterial({ color: colors[key] || '#ccc', roughness: 0.85, metalness: 0, flatShading: true });
}
// one-body mode: optional preview tint of surface classes (the printed file stays one colour)
const TINT = { base: null, roads: '#5F656D', buildings: null, water: '#3E78B8', vegetation: '#6E9A57' };
let tint = store.get('tint', true);
function recolor() {
  if (!modelRoot) return;
  modelRoot.traverse(o => {
    if (o.isMesh) {
      const key = o.userData.layer;
      const c = modelInfo.multi ? (colors[key] || '#ccc') : (tint && TINT[key]) || colors.single;
      o.material.color.set(c);
      o.visible = !modelInfo.multi || visible[key] !== false;
    }
  });
  $('#tint').setAttribute('aria-pressed', String(tint));
}
async function loadPreview(url, report) {
  const gltf = await new GLTFLoader().loadAsync(url);
  if (modelRoot) { scene.remove(modelRoot); modelRoot.traverse(o => { o.geometry?.dispose(); o.material?.dispose?.(); }); }
  const root = gltf.scene;
  const multi = (report?.options?.color_mode) === 'multi';
  root.traverse(o => {
    if (o.isMesh) {
      const n = o.name || o.parent?.name || 'base';
      const key = ['base', 'roads', 'buildings', 'water', 'vegetation'].find(k => n.startsWith(k)) || 'base';
      o.userData.layer = key;
      o.material = matFor(multi ? key : 'single');
      o.castShadow = true;
      o.receiveShadow = true;
    }
  });
  const g = new THREE.Group();
  root.rotation.x = -Math.PI / 2;           // Z-up (print) -> Y-up (three)
  g.add(root);
  const box = new THREE.Box3().setFromObject(g);
  const c = box.getCenter(new THREE.Vector3());
  root.position.set(-c.x, -box.min.y, -c.z);
  scene.add(g);
  modelRoot = g;
  const sz = box.getSize(new THREE.Vector3());
  modelInfo = { w: sz.x, d: sz.z, h: sz.y, multi };
  applySceneTheme();
  $('#viewEmpty').hidden = true;
  const tris = report?.mesh?.triangles;
  $('#dims').textContent = `${fmt(sz.x, 1)} × ${fmt(sz.z, 1)} × ${fmt(sz.y, 1)} mm${tris ? ` · ${fmt(tris, 0)} tris` : ''}`;
  recolor();
  setView('iso');
}
function toggleExpand(force) {
  const vp = $('#viewport');
  const on = force ?? !vp.classList.contains('max');
  vp.classList.toggle('max', on);
  // expanded: Generate, progress, log and results float over the preview (same nodes, moved)
  const parts = [$('#runRow'), $('#log'), $('#results')];
  if (on) $('#floatPanel').append(...parts); else $('#rail').after(...parts);
  $('#log').scrollTop = 1e9;
  $('#expand').setAttribute('aria-pressed', String(on));
  $('#expand').textContent = on ? t('collapse') : t('expand');
  requestAnimationFrame(() => { resize3d(); });
}

// ------------------------------------------------------------------ build
let job = null, logLen = 0, poll = null, lastResult = null;
async function build() {
  if (job && ['queued', 'running'].includes(job.state)) return;
  $('#build').disabled = true;
  $('#cancel').hidden = false;
  $('#progress').hidden = false;
  $('#results').hidden = true;
  $('#log').innerHTML = '';
  logLen = 0;
  setProgress(1, t('queued'));
  const opts = Object.assign({}, S, { colors });
  if (S.square) opts.height_m = S.width_m;
  const r = await fetch('/api/build', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(opts) });
  job = await r.json();
  job.state = 'queued';
  poll = setInterval(pollJob, 600);
}
function setProgress(p, msg) { $('#pfill').style.width = `${p}%`; $('#pstage').textContent = msg; }
function logLine(rec, err = false) {
  const li = document.createElement('li');
  if (err) li.className = 'err';
  li.innerHTML = `<span class="t">${rec.t != null ? (+rec.t).toFixed(1) + 's' : ''}</span><span class="m">${rec.rss_gb > 0 ? (+rec.rss_gb).toFixed(2) + 'G' : ''}</span><span></span>`;
  li.lastChild.textContent = rec.msg;
  $('#log').appendChild(li);
  $('#log').scrollTop = 1e9;
}
async function pollJob() {
  const j = await fetch(`/api/jobs/${job.id}?since=${logLen}`).then(r => r.json());
  for (const rec of j.log) logLine(rec, rec.stage === 'error');
  logLen = j.log_len;
  job.state = j.state;
  const last = j.log.length ? j.log[j.log.length - 1].msg : null;
  if (last) setProgress(j.pct || 2, last);
  if (['done', 'error', 'cancelled'].includes(j.state)) {
    clearInterval(poll);
    $('#build').disabled = false;
    $('#cancel').hidden = true;
    if (j.state === 'done') { setProgress(100, t('done')); showResult(j.result); }
    else if (j.state === 'error') { setProgress(100, `${t('error')}: ${j.error || ''}`); logLine({ msg: j.error || 'error' }, true); }
    else setProgress(0, t('cancelled'));
  }
}
function size(b) { return b > 1e6 ? `${(b / 1e6).toFixed(1)} MB` : `${Math.round(b / 1e3)} kB`; }
function showResult(res, reload = true) {
  lastResult = res;
  const rep = res.report || {};
  const mesh = rep.mesh || {};
  const fx = rep.fixes || {};
  const rows = [
    [t('s_size'), mesh.size_mm ? `${mesh.size_mm.map(v => fmt(v, 1)).join(' × ')} mm` : ''],
    [t('s_outer'), rep.ledge ? `${rep.ledge.outer_mm.map(v => fmt(v, 1)).join(' × ')} mm` : ''],
    [t('s_scale'), mesh.scale || ''],
    [t('s_tris'), fmt(mesh.triangles || 0, 0)],
    [t('s_vol'), mesh.volume_cm3 != null ? `${fmt(mesh.volume_cm3, 1)} cm³` : ''],
    [t('s_bld'), rep.counts ? fmt(rep.counts.buildings, 0) : ''],
    [t('s_models'), rep.counts?.landmarks ? fmt(rep.counts.landmarks, 0) : ''],
    [t('s_trees'), rep.trees != null ? fmt(rep.trees, 0) : ''],
    [t('s_removed'), fx.junk_shells_removed != null ? fmt(fx.junk_shells_removed, 0) : ''],
  ];
  const nm = rep.non_manifold_edges;
  if (nm) {
    const b0 = Object.values(nm).reduce((a, v) => a + (v.before || 0), 0);
    const b1 = Object.values(nm).reduce((a, v) => a + (v.after || 0), 0);
    rows.unshift([`<span data-tip="${esc(t('tipNm'))}">${t('s_nm')}</span>`, b1 ? `<span style="color:var(--err)">${t('nmBad', b1)}</span>` : t('nmOk', b0)]);
  }
  $('#stats').innerHTML = rows.filter(r => r[1] !== '').map(([a, b]) => `<dt>${a}</dt><dd>${b}</dd>`).join('');
  const desc = f => f === 'tile.stl' ? t('f_tile_stl') : f === 'tile.3mf' ? t('f_tile_3mf') : f === 'tile_layers.3mf' ? t('f_layers_3mf')
    : f.startsWith('layer_') ? t('f_layer', f.slice(6, -4)) : f === 'report.json' ? t('f_report') : '';
  $('#files').innerHTML = (res.files || []).filter(f => f !== 'preview.glb').map(f =>
    `<a href="/api/jobs/${res.job || job.id}/files/${f}" download><div><b>${f}</b><br><span>${desc(f)}</span></div><small>${res.sizes?.[f] ? size(res.sizes[f]) : ''}</small></a>`).join('');
  $('#results').hidden = false;
  if ((rep.notes || []).length) { const n = $('#notice'); n.hidden = false; n.textContent = rep.notes.join(' '); }
  if (reload) loadPreview(`/api/jobs/${job.id}/files/preview.glb`, rep).catch(e => logLine({ msg: 'Preview: ' + e.message }, true));
}

// ------------------------------------------------------------------ search
let hitsData = [], hitIdx = -1, sTimer;
async function search(q) {
  const m = q.match(/^\s*(-?\d+(?:\.\d+)?)\s*[, ]\s*(-?\d+(?:\.\d+)?)\s*$/);
  if (m) hitsData = [{ name: `${m[1]}, ${m[2]}`, lat: +m[1], lon: +m[2] }];
  else hitsData = await fetch(`/api/geocode?q=${encodeURIComponent(q)}&lang=${lang}`).then(r => r.ok ? r.json() : []).catch(() => []);
  const ul = $('#hits');
  ul.innerHTML = hitsData.map((h, i) => `<li role="option" data-i="${i}">${esc(h.name.split(',').slice(0, 3).join(','))}<br><small>${h.lat.toFixed(4)}, ${h.lon.toFixed(4)}${h.type ? ' · ' + esc(h.type) : ''}</small></li>`).join('');
  ul.hidden = !hitsData.length;
  hitIdx = -1;
}
function pick(i) {
  clearTimeout(sTimer);
  const h = hitsData[i];
  if (!h) return;
  S.center_lat = h.lat; S.center_lon = h.lon;
  save();
  map.setView([h.lat, h.lon], 15);
  drawFrame(); updateReadout();
  $('#hits').hidden = true;
}

// ------------------------------------------------------------------ bind
function bind() {
  $('#build').addEventListener('click', build);
  $('#cancel').addEventListener('click', () => job && fetch(`/api/jobs/${job.id}/cancel`, { method: 'POST' }));
  document.addEventListener('keydown', e => {
    if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') { e.preventDefault(); build(); }
    if (e.key === 'Escape' && $('#viewport').classList.contains('max')) toggleExpand(false);
  });
  document.querySelectorAll('[data-view]').forEach(b => b.addEventListener('click', () => setView(b.dataset.view)));
  $('#expand').addEventListener('click', () => toggleExpand());
  $('#fpMin').addEventListener('click', () => {
    const fp = $('#floatPanel'), mini = !fp.classList.contains('mini');
    fp.classList.toggle('mini', mini);
    $('#fpMin').setAttribute('aria-expanded', String(!mini));
    $('#fpMin').textContent = mini ? '▸' : '▾';
  });
  $('#tint').addEventListener('click', () => { tint = !tint; store.set('tint', tint); recolor(); });
  const sr = $('#sun');
  sr.value = sunElev;
  sr.addEventListener('input', () => setSun(+sr.value));
  $('#view3d').addEventListener('dblclick', () => toggleExpand());
  $('#singleColor input').addEventListener('input', e => {
    colors.single = e.target.value;
    $('#singleColor').style.setProperty('--c', colors.single);
    save();
    recolor();
  });
  document.querySelectorAll('#lang button').forEach(b => b.addEventListener('click', () => { lang = b.dataset.lang; store.set('lang', lang); renderAll(); }));
  document.querySelectorAll('#theme button').forEach(b => b.addEventListener('click', () => setTheme(b.dataset.themeV)));
  $('#frameHere').addEventListener('click', () => { const c = map.getCenter(); S.center_lat = c.lat; S.center_lon = c.lng; save(); drawFrame(); updateReadout(); });
  $('#zoomFrame').addEventListener('click', () => map.fitBounds(frameLayer.getBounds(), { padding: [40, 40] }));
  const q = $('#q');
  q.addEventListener('input', () => { clearTimeout(sTimer); if (q.value.trim().length > 2) sTimer = setTimeout(() => search(q.value), 450); else $('#hits').hidden = true; });
  q.addEventListener('keydown', e => {
    const lis = [...document.querySelectorAll('#hits li')];
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      hitIdx = (hitIdx + (e.key === 'ArrowDown' ? 1 : -1) + lis.length) % Math.max(lis.length, 1);
      lis.forEach((li, i) => li.setAttribute('aria-selected', String(i === hitIdx)));
    } else if (e.key === 'Escape') $('#hits').hidden = true;
  });
  $('#search').addEventListener('submit', e => { e.preventDefault(); clearTimeout(sTimer); if (hitIdx >= 0) pick(hitIdx); else if (hitsData.length) pick(0); else search(q.value).then(() => pick(0)); });
  $('#hits').addEventListener('click', e => { const li = e.target.closest('li'); if (li) pick(+li.dataset.i); });
}

init().catch(e => { document.body.insertAdjacentHTML('afterbegin', `<pre style="color:#ff6b7d;padding:12px">geo2print failed to start: ${esc(e.message)}</pre>`); });
