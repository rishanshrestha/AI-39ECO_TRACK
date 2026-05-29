const EMISSION_FACTORS = {
  car: 0.21,
  motorbike: 0.11,
  bus: 0.089,
  beef: 0.027,
  chicken: 0.0069,
  vegetables: 0.002,
  shopping: 3.0,
  heating: 0.9,
};

const GRID_PRESETS = [
  { label: 'Hydro', factor: 0.02 },
  { label: 'Nepal avg', factor: 0.04 },
  { label: 'Solar mix', factor: 0.06 },
  { label: 'Low coal', factor: 0.10 },
  { label: 'EU avg', factor: 0.15 },
  { label: 'World avg', factor: 0.20 },
  { label: 'High coal', factor: 0.30 },
  { label: 'Coal+', factor: 0.40 },
  { label: 'Dirty', factor: 0.50 },
  { label: 'Max', factor: 0.65 },
];

const DAILY_GOAL = 10;
const GLOBAL_AVG = 15;
const RING_CIRC = 339;
const RING_MAX = 20;

function getVal(id) {
  const el = document.getElementById(id);
  return el ? parseFloat(el.value) || 0 : 0;
}

function calcEmissions() {
  const car = getVal('co2-car');
  const moto = getVal('co2-moto');
  const bus = getVal('co2-bus');
  const kwh = getVal('co2-kwh');
  const gridIdx = Math.min(parseInt(getVal('co2-grid'), 10), 9);
  const beef = getVal('co2-beef');
  const chicken = getVal('co2-chicken');
  const veggies = getVal('co2-veggies');
  const shopping = getVal('co2-shopping');
  const heating = getVal('co2-heating');

  const transport = (car * 0.21) + (moto * 0.11) + (bus * 0.089);
  const electricity = kwh * GRID_PRESETS[gridIdx].factor;
  const food = (beef / 1000 * 27) + (chicken / 1000 * 6.9) + (veggies / 1000 * 2);
  const other = (shopping * 3) + (heating * 0.9);
  const total = transport + electricity + food + other;

  return {
    transport: parseFloat(transport.toFixed(1)),
    electricity: parseFloat(electricity.toFixed(1)),
    food: parseFloat(food.toFixed(1)),
    other: parseFloat(other.toFixed(1)),
    total: parseFloat(total.toFixed(1)),
    gridIdx: gridIdx,
  };
}

function updateUI(data) {
  const { transport, electricity, food, other, total, gridIdx } = data;

  const totalEl = document.getElementById('co2-total-num');
  if (totalEl) {
    totalEl.textContent = total.toFixed(1);
    totalEl.classList.remove('co2-bump');
    void totalEl.offsetWidth;
    totalEl.classList.add('co2-bump');
  }

  const ring = document.getElementById('co2-ring-arc');
  if (ring) {
    const offset = RING_CIRC * (1 - Math.min(total / RING_MAX, 1));
    ring.style.strokeDashoffset = offset.toFixed(1);
    ring.style.stroke =
      total === 0 ? '#2a2a2a' :
      total <= 10 ? '#22c55e' :
      total <= 15 ? '#EF9F27' : '#E24B4A';
  }

  const pill = document.getElementById('co2-status-pill');
  const dot = pill ? pill.querySelector('.pill-dot') : null;
  const txt = document.getElementById('co2-status-text');
  if (pill && dot && txt) {
    if (total === 0) {
      pill.style.background = '#2a2a2a';
      dot.style.background = '#888';
      txt.style.color = '#888';
      txt.textContent = 'No data yet';
    } else if (total <= 10) {
      pill.style.background = '#1a3a1a';
      dot.style.background = '#22c55e';
      txt.style.color = '#22c55e';
      txt.textContent = 'On target';
    } else if (total <= 15) {
      pill.style.background = '#3a2a00';
      dot.style.background = '#EF9F27';
      txt.style.color = '#EF9F27';
      txt.textContent = 'Over goal';
    } else {
      pill.style.background = '#3a1a1a';
      dot.style.background = '#E24B4A';
      txt.style.color = '#E24B4A';
      txt.textContent = 'High emissions';
    }
  }

  const dv = document.getElementById('co2-delta-val');
  const dl = document.getElementById('co2-delta-lab');
  if (dv && dl) {
    if (total === 0) {
      dv.textContent = '—';
      dv.style.color = '#888';
      dl.textContent = 'vs goal';
    } else if (total <= 10) {
      dv.textContent = '–' + (10 - total).toFixed(1) + ' kg';
      dv.style.color = '#22c55e';
      dl.textContent = 'under goal';
    } else {
      dv.textContent = '+' + (total - 10).toFixed(1) + ' kg';
      dv.style.color = '#E24B4A';
      dl.textContent = 'over goal';
    }
  }

  const cats = {
    'co2-trans-kg': transport,
    'co2-elec-kg': electricity,
    'co2-food-kg': food,
    'co2-other-kg': other,
  };
  for (const [id, val] of Object.entries(cats)) {
    const el = document.getElementById(id);
    if (el) el.textContent = val.toFixed(1) + ' kg';
  }

  const gf = document.getElementById('co2-grid-fact');
  if (gf) {
    gf.textContent = GRID_PRESETS[gridIdx].label + ' grid: ~' + GRID_PRESETS[gridIdx].factor + ' kg/kWh';
  }

  const bars = [
    { bar: 'co2-bar-trans', bv: 'co2-bv-trans', bp: 'co2-bp-trans', val: transport },
    { bar: 'co2-bar-elec', bv: 'co2-bv-elec', bp: 'co2-bp-elec', val: electricity },
    { bar: 'co2-bar-food', bv: 'co2-bv-food', bp: 'co2-bp-food', val: food },
    { bar: 'co2-bar-other', bv: 'co2-bv-other', bp: 'co2-bp-other', val: other },
  ];

  bars.forEach(function ({ bar, bv, bp, val }) {
    const b = document.getElementById(bar);
    const v = document.getElementById(bv);
    const p = document.getElementById(bp);
    if (b) b.style.width = (total > 0 ? (val / total * 100) : 0).toFixed(1) + '%';
    if (v) v.textContent = val.toFixed(1) + ' kg';
    if (p) p.textContent = total > 0 ? Math.round(val / total * 100) + '%' : '0%';
  });

  const ft = document.getElementById('co2-footer-status');
  if (ft) {
    if (total === 0) {
      ft.textContent = 'Move a slider to start';
      ft.style.color = '#888';
    } else if (total <= 10) {
      ft.textContent = (10 - total).toFixed(1) + ' kg remaining today';
      ft.style.color = '#22c55e';
    } else {
      ft.textContent = (total - 10).toFixed(1) + ' kg over daily goal';
      ft.style.color = '#E24B4A';
    }
  }

  const readouts = {
    'co2-car': { id: 'co2-car-val', suffix: ' km' },
    'co2-moto': { id: 'co2-moto-val', suffix: ' km' },
    'co2-bus': { id: 'co2-bus-val', suffix: ' km' },
    'co2-kwh': { id: 'co2-kwh-val', suffix: ' kWh' },
    'co2-grid': { id: 'co2-grid-val', suffix: '', preset: true },
    'co2-beef': { id: 'co2-beef-val', suffix: ' g' },
    'co2-chicken': { id: 'co2-chicken-val', suffix: ' g' },
    'co2-veggies': { id: 'co2-veggies-val', suffix: ' g' },
    'co2-shopping': { id: 'co2-shopping-val', suffix: ' items' },
    'co2-heating': { id: 'co2-heating-val', suffix: ' hrs' },
  };

  for (const [slid, cfg] of Object.entries(readouts)) {
    const s = document.getElementById(slid);
    const r = document.getElementById(cfg.id);
    if (s && r) {
      r.textContent = cfg.preset
        ? GRID_PRESETS[parseInt(s.value, 10)].label
        : parseFloat(s.value).toFixed(parseFloat(s.step) < 1 ? 1 : 0) + cfg.suffix;
    }
  }
}

window.calcEmissions = function () { updateUI(calcEmissions()); };

document.addEventListener('DOMContentLoaded', function () {
  const ids = [
    'co2-car', 'co2-moto', 'co2-bus',
    'co2-kwh', 'co2-grid',
    'co2-beef', 'co2-chicken', 'co2-veggies',
    'co2-shopping', 'co2-heating',
  ];
  ids.forEach(function (id) {
    const el = document.getElementById(id);
    if (el) el.addEventListener('input', function () {
      updateUI(calcEmissions());
    });
  });
  updateUI(calcEmissions());
});
