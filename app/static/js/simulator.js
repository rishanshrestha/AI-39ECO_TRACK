(() => {
  const root = document.querySelector("[data-simulator-root]");
  if (!root) return;

  const payloadEl = document.getElementById("simulator-data");
  const payload = payloadEl ? JSON.parse(payloadEl.textContent || "{}") : {};
  const baseline = payload.baseline || {};
  const factors = payload.factors || {};
  const currentScoreInfo = payload.current_score_info || {};
  const chartCanvas = document.getElementById("simulatorBarChart");

  const state = {
    chart: null,
    timer: null,
  };

  const selectors = {
    car: document.getElementById("carUsage"),
    diet: document.getElementById("dietType"),
    electricity: document.getElementById("electricityUsage"),
    transit: document.getElementById("transitDays"),
  };

  const outputs = {
    car: document.querySelector("[data-value='car']"),
    diet: document.querySelector("[data-value='diet']"),
    electricity: document.querySelector("[data-value='electricity']"),
    transit: document.querySelector("[data-value='transit']"),
    current: document.getElementById("currentCo2"),
    projected: document.getElementById("projectedCo2"),
    delta: document.getElementById("projectedDelta"),
    savings: document.getElementById("co2SavedValue"),
    trees: document.getElementById("treesSavedValue"),
    fuel: document.getElementById("fuelCostSavedValue"),
    currentScore: document.getElementById("currentScoreValue"),
    projectedScore: document.getElementById("projectedScoreValue"),
    scoreBadge: document.getElementById("scoreDeltaBadge"),
    scoreRing: document.querySelector("[data-score-ring]"),
    scoreRingInner: document.querySelector("[data-score-ring-inner]"),
    scoreRingLabel: document.querySelector("[data-score-ring-label]"),
    status: document.getElementById("simulatorStatus"),
  };

  const dietLabels = ["Meat-heavy", "Omnivore", "Vegetarian", "Vegan"];

  const clamp = (value, min, max) => Math.min(max, Math.max(min, value));
  const num = (value, fallback = 0) => {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : fallback;
  };
  const formatKg = (value) => `${num(value).toFixed(1)} kg CO2/day`;
  const formatKgMonth = (value) => `${num(value).toFixed(2)} kg CO2/month`;
  const formatMoney = (value) => `NPR ${num(value).toFixed(2)}`;

  const currentBaseline = {
    transport_kg: num(baseline.transport_kg),
    electricity_kg: num(baseline.electricity_kg),
    food_kg: num(baseline.food_kg),
    other_kg: num(baseline.other_kg),
    total_kg: num(baseline.total_kg, num(baseline.transport_kg) + num(baseline.electricity_kg) + num(baseline.food_kg) + num(baseline.other_kg)),
    goal_kg: num(currentScoreInfo.daily_goal_kg || baseline.goal_kg, 10),
  };

  const currentScore = num(payload.current_score, currentScoreInfo.score);

  const setText = (el, value) => {
    if (!el) return;
    el.textContent = value;
  };

  const updateSliderLabels = () => {
    const car = num(selectors.car?.value);
    const diet = num(selectors.diet?.value);
    const electricity = num(selectors.electricity?.value);
    const transit = num(selectors.transit?.value);

    setText(outputs.car, `${car}%`);
    setText(outputs.diet, dietLabels[diet] || dietLabels[0]);
    setText(outputs.electricity, `${electricity}%`);
    setText(outputs.transit, `${transit} day${transit === 1 ? "" : "s"}/week`);
  };

  const readInputs = () => ({
    car_pct: clamp(num(selectors.car?.value), 0, 100),
    diet_type: clamp(num(selectors.diet?.value), 0, 3),
    electricity_pct: clamp(num(selectors.electricity?.value), 0, 100),
    transit_days: clamp(num(selectors.transit?.value), 0, 7),
  });

  const getDietProfile = (dietType) => {
    const profiles = factors.diet_profiles || {};
    return profiles[dietType] || {
      id: dietType,
      key: dietLabels[dietType]?.toLowerCase().replace(/[^a-z]+/g, "_") || "omnivore",
      label: dietLabels[dietType] || "Omnivore",
      reduction_pct: [0, 20, 45, 70][dietType] || 20,
    };
  };

  const calculateScenario = (inputs) => {
    const carPct = clamp(num(inputs.car_pct), 0, 100);
    const dietType = clamp(Math.round(num(inputs.diet_type)), 0, 3);
    const electricityPct = clamp(num(inputs.electricity_pct), 0, 100);
    const transitDays = clamp(num(inputs.transit_days), 0, 7);

    const transportCarEfficiency = num(factors.transport_car_use_reduction_pct_per_slider_pct, 0.75);
    const transitDayEfficiency = num(factors.transport_transit_day_reduction_pct, 5.0);
    const electricityGreenEfficiency = num(factors.electricity_green_mix_reduction_pct_per_slider_pct, 0.8);
    const dietProfile = getDietProfile(dietType);
    const dietReductionPct = clamp(num(dietProfile.reduction_pct), 0, 100);

    const transportReductionPct = clamp((carPct * transportCarEfficiency) + (transitDays * transitDayEfficiency), 0, 100);
    const electricityReductionPct = clamp(electricityPct * electricityGreenEfficiency, 0, 100);

    const currentByCategory = {
      transport: currentBaseline.transport_kg,
      electricity: currentBaseline.electricity_kg,
      food: currentBaseline.food_kg,
      other: currentBaseline.other_kg,
    };

    const projectedByCategory = {
      transport: Math.max(0, currentBaseline.transport_kg * (1 - (transportReductionPct / 100))),
      electricity: Math.max(0, currentBaseline.electricity_kg * (1 - (electricityReductionPct / 100))),
      food: Math.max(0, currentBaseline.food_kg * (1 - (dietReductionPct / 100))),
      other: Math.max(0, currentBaseline.other_kg),
    };

    const currentTotal = Object.values(currentByCategory).reduce((sum, value) => sum + value, 0);
    const projectedTotal = Object.values(projectedByCategory).reduce((sum, value) => sum + value, 0);
    const co2SavedPerDay = Math.max(0, currentTotal - projectedTotal);
    const co2SavedPerMonth = co2SavedPerDay * 30;

    const treesAbsorbedPerYear = num(factors.trees_absorbed_per_year, 21);
    const treesSaved = treesAbsorbedPerYear > 0 ? (co2SavedPerDay * 365) / treesAbsorbedPerYear : 0;

    const carCo2PerKm = num(factors.car_co2_per_km, 0.192);
    const fuelCostPerKm = num(factors.fuel_cost_per_km, 0.12);
    const transportSavings = Math.max(0, currentByCategory.transport - projectedByCategory.transport);
    const fuelCostSaved = carCo2PerKm > 0 ? (transportSavings / carCo2PerKm) * fuelCostPerKm : 0;

    const currentScoreValue = Math.max(0, Math.min(100, 100 - ((currentTotal / (currentBaseline.goal_kg || 10)) * 20)));
    const projectedScoreValue = Math.max(0, Math.min(100, 100 - ((projectedTotal / (currentBaseline.goal_kg || 10)) * 20)));
    const scoreDelta = projectedScoreValue - currentScoreValue;
    const projectedDeltaPct = currentTotal > 0 ? ((projectedTotal - currentTotal) / currentTotal) * 100 : 0;

    return {
      current_co2_per_day: currentTotal,
      projected_co2_per_day: projectedTotal,
      co2_saved_per_day: co2SavedPerDay,
      co2_saved_per_month: co2SavedPerMonth,
      savings_co2: co2SavedPerDay,
      trees_saved: treesSaved,
      fuel_cost_saved: fuelCostSaved,
      current_by_category: currentByCategory,
      projected_by_category: projectedByCategory,
      current_total: currentTotal,
      projected_total: projectedTotal,
      current_score: currentScoreValue,
      projected_score: projectedScoreValue,
      score_delta: scoreDelta,
      score_delta_label: `${scoreDelta >= 0 ? "+" : ""}${scoreDelta.toFixed(0)} pts`,
      projected_delta_pct: projectedDeltaPct,
      diet_label: dietProfile.label || dietLabels[dietType] || "Omnivore",
    };
  };

  const ensureChart = (payloadResult) => {
    if (!chartCanvas || typeof Chart === "undefined") return;
    const current = [
      payloadResult.current_by_category?.transport ?? currentBaseline.transport_kg,
      payloadResult.current_by_category?.electricity ?? currentBaseline.electricity_kg,
      payloadResult.current_by_category?.food ?? currentBaseline.food_kg,
      payloadResult.current_by_category?.other ?? currentBaseline.other_kg,
    ];
    const projected = [
      payloadResult.projected_by_category?.transport ?? currentBaseline.transport_kg,
      payloadResult.projected_by_category?.electricity ?? currentBaseline.electricity_kg,
      payloadResult.projected_by_category?.food ?? currentBaseline.food_kg,
      payloadResult.projected_by_category?.other ?? currentBaseline.other_kg,
    ];
    const labels = ["Transport", "Electricity", "Food", "Other"];

    if (!state.chart) {
      state.chart = new Chart(chartCanvas.getContext("2d"), {
        type: "bar",
        data: {
          labels,
          datasets: [
            {
              label: "Current",
              data: current,
              backgroundColor: ["#1D9E75AA", "#378ADDAA", "#EF9F27AA", "#E24B4AAA"],
              borderColor: ["#1D9E75", "#378ADD", "#EF9F27", "#E24B4A"],
              borderWidth: 1,
              borderRadius: 8,
            },
            {
              label: "Projected",
              data: projected,
              backgroundColor: ["#1D9E75", "#378ADD", "#EF9F27", "#E24B4A"],
              borderColor: ["#1D9E75", "#378ADD", "#EF9F27", "#E24B4A"],
              borderWidth: 1,
              borderRadius: 8,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: {
              labels: { color: "#D7E7DD" },
            },
            tooltip: {
              callbacks: {
                label(context) {
                  return `${context.dataset.label}: ${num(context.raw).toFixed(2)} kg CO2/day`;
                },
              },
            },
          },
          scales: {
            x: {
              grid: { display: false },
              ticks: { color: "#8BA49A" },
            },
            y: {
              beginAtZero: true,
              grid: { color: "rgba(255,255,255,0.07)" },
              ticks: { color: "#8BA49A" },
            },
          },
        },
      });
      return;
    }

    state.chart.data.datasets[0].data = current;
    state.chart.data.datasets[1].data = projected;
    state.chart.update("none");
  };

  const updateRing = (currentScoreValue, projectedScoreValue) => {
    const ring = outputs.scoreRing;
    if (!ring) return;
    const pct = clamp(projectedScoreValue, 0, 100);
    ring.style.setProperty("--score-pct", `${pct}`);
    if (outputs.scoreRingInner) {
      outputs.scoreRingInner.textContent = `${Math.round(projectedScoreValue)}`;
    }
    if (outputs.scoreRingLabel) {
      outputs.scoreRingLabel.textContent = `${Math.round(currentScoreValue)} -> ${Math.round(projectedScoreValue)}`;
    }
  };

  const renderPayload = (payloadResult) => {
    setText(outputs.current, formatKg(payloadResult.current_co2_per_day));
    setText(outputs.projected, formatKg(payloadResult.projected_co2_per_day));

    const diff = num(payloadResult.projected_delta_pct);
    const diffLabel = diff > 0 ? `+${diff.toFixed(1)}%` : diff < 0 ? `-${Math.abs(diff).toFixed(1)}%` : "0.0%";
    setText(outputs.delta, diffLabel);
    outputs.delta?.classList.toggle("is-positive", diff <= 0);

    setText(outputs.savings, formatKgMonth(payloadResult.co2_saved_per_month));
    setText(outputs.trees, `${num(payloadResult.trees_saved).toFixed(1)} trees`);
    setText(outputs.fuel, formatMoney(payloadResult.fuel_cost_saved));

    setText(outputs.currentScore, `${num(payloadResult.current_score).toFixed(1)}`);
    setText(outputs.projectedScore, `${num(payloadResult.projected_score).toFixed(1)}`);
    if (outputs.scoreBadge) {
      outputs.scoreBadge.textContent = payloadResult.score_delta_label || "+0 pts";
      outputs.scoreBadge.classList.toggle("is-positive", num(payloadResult.score_delta) >= 0);
    }

    updateRing(num(payloadResult.current_score), num(payloadResult.projected_score));
    ensureChart(payloadResult);
    if (outputs.status) {
      outputs.status.textContent = `Updated for ${payloadResult.diet_label || "selected diet"} scenario.`;
    }
  };

  const recalculate = () => {
    renderPayload(calculateScenario(readInputs()));
  };

  const debounceRecalculate = () => {
    window.clearTimeout(state.timer);
    state.timer = window.setTimeout(recalculate, 80);
  };

  Object.values(selectors).forEach((slider) => {
    slider?.addEventListener("input", () => {
      updateSliderLabels();
      debounceRecalculate();
    });
  });

  updateSliderLabels();
  recalculate();
})();
