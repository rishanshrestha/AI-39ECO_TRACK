const EMISSION_FACTORS = {
  car: 0.21,
  motorbike: 0.11,
  bus: 0.089,
  beef: 27,
  chicken: 6.9,
  vegetables: 2,
  shopping: 3,
  heating: 0.9,
};

const DAILY_GOAL = 10;
const GLOBAL_AVG = (typeof window !== 'undefined' && window.GLOBAL_AVG !== undefined) ? window.GLOBAL_AVG : 15;
const RING_CIRC = 339;
const GRID_MIN = 0.02;
const GRID_MAX = 0.60;

function getNum(id) {
  const el = document.getElementById(id);
  return el ? parseFloat(el.value) || 0 : 0;
}

function setText(id, value) {
  const el = document.getElementById(id);
  if (el) el.textContent = value;
}

function getGridFactorFromSlider() {
  const gridEl = document.getElementById("co2-grid");
  if (!gridEl) return GRID_MIN;

  const raw = parseFloat(gridEl.value) || 0;
  const max = parseFloat(gridEl.max) || 100;

  // Supports both legacy 0-9 slider and requested 0-100 slider.
  if (max <= 9) {
    const presets = [0.02, 0.04, 0.06, 0.1, 0.15, 0.2, 0.3, 0.4, 0.5, 0.6];
    const idx = Math.max(0, Math.min(Math.round(raw), presets.length - 1));
    return presets[idx];
  }

  const t = Math.max(0, Math.min(raw / max, 1));
  return GRID_MIN + (GRID_MAX - GRID_MIN) * t;
}

function calc() {
  const carKm = getNum("co2-car");
  const motoKm = getNum("co2-moto");
  const busKm = getNum("co2-bus");
  const kwh = getNum("co2-kwh");
  const beefG = getNum("co2-beef");
  const chickenG = getNum("co2-chicken");
  const veggiesG = getNum("co2-veggies");
  const shoppingItems = getNum("co2-shopping");
  const heatingHrs = getNum("co2-heating");

  const gridFactor = getGridFactorFromSlider();

  const transport =
    carKm * EMISSION_FACTORS.car +
    motoKm * EMISSION_FACTORS.motorbike +
    busKm * EMISSION_FACTORS.bus;

  const electricity = kwh * gridFactor;

  const food =
    (beefG * EMISSION_FACTORS.beef +
      chickenG * EMISSION_FACTORS.chicken +
      veggiesG * EMISSION_FACTORS.vegetables) /
    1000;

  const other =
    shoppingItems * EMISSION_FACTORS.shopping +
    heatingHrs * EMISSION_FACTORS.heating;

  const total = transport + electricity + food + other;

  const t = parseFloat(total.toFixed(1));
  const tr = parseFloat(transport.toFixed(1));
  const el = parseFloat(electricity.toFixed(1));
  const fd = parseFloat(food.toFixed(1));
  const ot = parseFloat(other.toFixed(1));

  const totalEl = document.getElementById("co2-total-num");
  if (totalEl) {
    totalEl.textContent = t.toFixed(1);
    totalEl.classList.remove("co2-bump");
    void totalEl.offsetWidth;
    totalEl.classList.add("co2-bump");
  }

  setText("co2-trans-kg", tr.toFixed(1) + " kg");
  setText("co2-elec-kg", el.toFixed(1) + " kg");
  setText("co2-food-kg", fd.toFixed(1) + " kg");
  setText("co2-other-kg", ot.toFixed(1) + " kg");

  const ring = document.getElementById("co2-ring-arc");
  if (ring) {
    const offset = RING_CIRC * (1 - Math.min(t / 20, 1));
    ring.style.strokeDashoffset = offset.toFixed(1);
    ring.style.stroke = t === 0 ? "#2a2a2a" : t <= 10 ? "#22c55e" : t <= 15 ? "#EF9F27" : "#E24B4A";
  }

  const statusPill = document.getElementById("co2-status-pill");
  const statusDot = statusPill ? statusPill.querySelector(".pill-dot") : null;
  const statusText = document.getElementById("co2-status-text");
  if (statusPill && statusDot && statusText) {
    if (t === 0) {
      statusPill.style.background = "#2a2a2a";
      statusDot.style.background = "#888";
      statusText.style.color = "#888";
      statusText.textContent = "No data yet";
    } else if (t <= DAILY_GOAL) {
      statusPill.style.background = "#1a3a1a";
      statusDot.style.background = "#22c55e";
      statusText.style.color = "#22c55e";
      statusText.textContent = "On track";
    } else {
      statusPill.style.background = "#3a2a00";
      statusDot.style.background = "#EF9F27";
      statusText.style.color = "#EF9F27";
      statusText.textContent = "Over goal";
    }
  }

  const deltaVal = document.getElementById("co2-delta-val");
  const deltaLab = document.getElementById("co2-delta-lab");
  if (deltaVal && deltaLab) {
    if (t === 0) {
      deltaVal.textContent = "—";
      deltaVal.style.color = "#888";
      deltaLab.textContent = "vs goal";
    } else if (t <= DAILY_GOAL) {
      deltaVal.textContent = "–" + (DAILY_GOAL - t).toFixed(1) + " kg";
      deltaVal.style.color = "#22c55e";
      deltaLab.textContent = "under goal";
    } else {
      deltaVal.textContent = "+" + (t - DAILY_GOAL).toFixed(1) + " kg";
      deltaVal.style.color = "#E24B4A";
      deltaLab.textContent = "over goal";
    }
  }

  const bars = [
    { val: tr, bar: "co2-bar-trans", kg: "co2-bv-trans", pct: "co2-bp-trans" },
    { val: el, bar: "co2-bar-elec", kg: "co2-bv-elec", pct: "co2-bp-elec" },
    { val: fd, bar: "co2-bar-food", kg: "co2-bv-food", pct: "co2-bp-food" },
    { val: ot, bar: "co2-bar-other", kg: "co2-bv-other", pct: "co2-bp-other" },
  ];

  bars.forEach(function (item) {
    const width = t > 0 ? (item.val / t) * 100 : 0;
    const b = document.getElementById(item.bar);
    const k = document.getElementById(item.kg);
    const p = document.getElementById(item.pct);
    if (b) b.style.width = width.toFixed(1) + "%";
    if (k) k.textContent = item.val.toFixed(1) + " kg";
    if (p) p.textContent = t > 0 ? Math.round(width) + "%" : "0%";
  });

  const footer = document.getElementById("co2-footer-status");
  if (footer) {
    if (t === 0) {
      footer.textContent = "Move a slider to start";
      footer.style.color = "#888";
    } else if (t <= DAILY_GOAL) {
      footer.textContent = (DAILY_GOAL - t).toFixed(1) + " kg remaining today";
      footer.style.color = "#22c55e";
    } else {
      footer.textContent = (t - DAILY_GOAL).toFixed(1) + " kg over daily goal";
      footer.style.color = "#E24B4A";
    }
  }

  setText("co2-car-val", carKm.toFixed(0) + " km");
  setText("co2-moto-val", motoKm.toFixed(0) + " km");
  setText("co2-bus-val", busKm.toFixed(0) + " km");
  setText("co2-kwh-val", kwh.toFixed(1) + " kWh");
  setText("co2-beef-val", beefG.toFixed(0) + " g");
  setText("co2-chicken-val", chickenG.toFixed(0) + " g");
  setText("co2-veggies-val", veggiesG.toFixed(0) + " g");
  setText("co2-shopping-val", shoppingItems.toFixed(0) + " items");
  setText("co2-heating-val", heatingHrs.toFixed(0) + " hrs");

  const gridEl = document.getElementById("co2-grid");
  const gridReadout = document.getElementById("co2-grid-val");
  if (gridEl && gridReadout) {
    const max = parseFloat(gridEl.max) || 100;
    if (max <= 9) {
      const labels = ["Hydro", "Nepal avg", "Solar mix", "Low coal", "EU avg", "World avg", "High coal", "Coal+", "Dirty", "Max"];
      const idx = Math.max(0, Math.min(Math.round(parseFloat(gridEl.value) || 0), labels.length - 1));
      gridReadout.textContent = labels[idx];
    } else {
      gridReadout.textContent = Math.round((parseFloat(gridEl.value) || 0) / max * 100) + "%";
    }
  }

  const gridFact = document.getElementById("co2-grid-fact");
  if (gridFact) {
    gridFact.textContent = "Grid factor: ~" + gridFactor.toFixed(2) + " kg/kWh";
  }

  // keep external compatibility
  return {
    transport: tr,
    electricity: el,
    food: fd,
    other: ot,
    total: t,
    gridFactor: parseFloat(gridFactor.toFixed(2)),
  };
}

window.calcEmissions = calc;

document.addEventListener("DOMContentLoaded", function () {
  const sliders = document.querySelectorAll("input[type=range]");
  sliders.forEach(function (el) {
    if (el.dataset.liveCalcBound === "1") return;
    el.addEventListener("input", calc);
    el.dataset.liveCalcBound = "1";
  });
  calc();
});

window.addEventListener("pageshow", function () {
  const sliders = document.querySelectorAll("input[type=range]");
  if (sliders.length > 0) calc();
});
