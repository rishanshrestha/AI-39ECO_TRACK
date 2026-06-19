(function () {
  const root = document.querySelector("[data-simulator-root]");
  if (!root) {
    return;
  }

  const dataEl = document.getElementById("simulator-data");
  let payload = {};
  try {
    payload = dataEl ? JSON.parse(dataEl.textContent || "{}") : {};
  } catch (error) {
    console.warn("Simulator payload could not be parsed", error);
    payload = {};
  }

  const baseline = payload.baseline || {};
  const factors = payload.factors || {};
  const baseBreakdown = payload.baseline_breakdown || {};
  const baseScore = Number(payload.current_score || 0);
  const scoreInfo = payload.current_score_info || {};

  const elements = {
    car: document.getElementById("carUsage"),
    diet: document.getElementById("dietType"),
    electricity: document.getElementById("electricityUsage"),
    transit: document.getElementById("transitDays"),
    status: document.getElementById("simulatorStatus"),
    currentCo2: document.getElementById("currentCo2"),
    projectedCo2: document.getElementById("projectedCo2"),
    projectedDelta: document.getElementById("projectedDelta"),
    co2Saved: document.getElementById("co2SavedValue"),
    treesSaved: document.getElementById("treesSavedValue"),
    fuelCostSaved: document.getElementById("fuelCostSavedValue"),
    currentScore: document.getElementById("currentScoreValue"),
    projectedScore: document.getElementById("projectedScoreValue"),
    scoreDelta: document.getElementById("scoreDeltaBadge"),
    scoreRing: document.querySelector("[data-score-ring]"),
    scoreRingInner: document.querySelector("[data-score-ring-inner]"),
    scoreRingLabel: document.querySelector("[data-score-ring-label]"),
    chartCanvas: document.getElementById("simulatorBarChart"),
  };

  const fmtNum = (value, digits = 1) => {
    const n = Number(value || 0);
    return Number.isFinite(n) ? n.toFixed(digits) : (0).toFixed(digits);
  };

  const clamp = (value, min, max) => Math.max(min, Math.min(max, value));

  const formatCurrency = (value) => {
    const n = Number(value || 0);
    return `NPR ${Number.isFinite(n) ? n.toFixed(2) : "0.00"}`;
  };

  const getNumber = (node) => Number(node ? node.value : 0) || 0;

  const baselineTotal = Number(baseline.total_kg || 0);
  const goalTarget = Number(scoreInfo.daily_goal_kg || 10);
  const transportBase = Number(baseBreakdown.transport || baselineTotal * 0.34);
  const electricityBase = Number(baseBreakdown.electricity || baselineTotal * 0.18);
  const foodBase = Number(baseBreakdown.food || baselineTotal * 0.32);
  const otherBase = Number(baseBreakdown.other || baselineTotal * 0.16);

  const dietMix = [
    factors.meat_heavy ?? 1,
    factors.balanced ?? 0.72,
    factors.vegetarian ?? 0.48,
    factors.vegan ?? 0.28,
  ];

  const transportFactor = Number(factors.car || 0.21);
  const transitBonus = Number(factors.transit_daily_bonus || 0.06);
  const electricityFactor = Number(factors.electricity || 0.28);
  const treeAbsorption = 21;
  const fuelRate = 180;

  let chart;

  const readScenario = () => {
    const carUsage = getNumber(elements.car);
    const dietType = clamp(Math.round(getNumber(elements.diet)), 0, dietMix.length - 1);
    const electricityUsage = getNumber(elements.electricity);
    const transitDays = clamp(Math.round(getNumber(elements.transit)), 0, 7);

    const transportReduction = clamp(
      (carUsage / 100) * 0.65 + (transitDays / 7) * 0.35 + (transitDays > 0 ? transitBonus * transitDays : 0),
      0,
      0.9,
    );
    const electricityReduction = clamp((electricityUsage / 100) * (electricityFactor / 0.28), 0, 0.95);
    const foodMultiplier = dietMix[dietType] ?? 1;
    const otherMultiplier = clamp(1 - (carUsage / 100) * 0.02, 0.95, 1);

    const projected = {
      transport: transportBase * (1 - transportReduction),
      electricity: electricityBase * (1 - electricityReduction),
      food: foodBase * foodMultiplier,
      other: otherBase * otherMultiplier,
    };

    projected.total = projected.transport + projected.electricity + projected.food + projected.other;

    return {
      carUsage,
      dietType,
      electricityUsage,
      transitDays,
      transportReduction,
      electricityReduction,
      foodMultiplier,
      projected,
    };
  };

  const ensureChart = (scenario) => {
    if (!elements.chartCanvas || typeof Chart === "undefined") {
      return;
    }

    const ctx = elements.chartCanvas.getContext("2d");
    const labels = ["Transport", "Electricity", "Food", "Other"];
    const currentValues = [transportBase, electricityBase, foodBase, otherBase].map((value) => Number(value.toFixed(2)));
    const projectedValues = [
      scenario.projected.transport,
      scenario.projected.electricity,
      scenario.projected.food,
      scenario.projected.other,
    ].map((value) => Number(value.toFixed(2)));

    if (chart) {
      chart.data.datasets[0].data = currentValues;
      chart.data.datasets[1].data = projectedValues;
      chart.update();
      return;
    }

    chart = new Chart(ctx, {
      type: "bar",
      data: {
        labels,
        datasets: [
          {
            label: "Before",
            data: currentValues,
            backgroundColor: "rgba(255, 107, 125, 0.88)",
            borderColor: "#ff6b7d",
            borderWidth: 1,
          },
          {
            label: "After",
            data: projectedValues,
            backgroundColor: "rgba(78, 229, 143, 0.88)",
            borderColor: "#4ee58f",
            borderWidth: 1,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: {
            labels: {
              color: "#d8e3ea",
              usePointStyle: true,
            },
          },
          tooltip: {
            callbacks: {
              label(context) {
                return `${context.dataset.label}: ${fmtNum(context.raw, 2)} kg`;
              },
            },
          },
        },
        scales: {
          x: {
            ticks: {
              color: "#93a4b4",
            },
            grid: {
              color: "rgba(148, 163, 184, 0.08)",
            },
          },
          y: {
            beginAtZero: true,
            ticks: {
              color: "#93a4b4",
            },
            grid: {
              color: "rgba(148, 163, 184, 0.08)",
            },
          },
        },
      },
    });
  };

  const render = () => {
    const scenario = readScenario();
    const currentTotal = baselineTotal || (scenario.projected.total > 0 ? scenario.projected.total : 0);
    const projectedTotal = scenario.projected.total;
    const savings = Math.max(0, currentTotal - projectedTotal);
    const savingsPct = currentTotal > 0 ? (savings / currentTotal) * 100 : 0;
    const currentScore = clamp(baseScore, 0, 100);
    const projectedScore = clamp(currentScore + savingsPct * 0.45, 0, 100);
    const scoreDelta = projectedScore - currentScore;

    if (elements.status) {
      const status =
        projectedTotal <= goalTarget
          ? "Projected footprint stays inside the daily goal."
          : "Projected footprint still sits above the daily goal.";
      elements.status.textContent = status;
    }

    if (elements.currentCo2) {
      elements.currentCo2.textContent = `${fmtNum(currentTotal, 1)} kg CO2/day`;
    }
    if (elements.projectedCo2) {
      elements.projectedCo2.textContent = `${fmtNum(projectedTotal, 1)} kg CO2/day`;
    }
    if (elements.projectedDelta) {
      elements.projectedDelta.textContent = `${savingsPct >= 0 ? "-" : "+"}${fmtNum(Math.abs(savingsPct), 1)}%`;
      elements.projectedDelta.classList.toggle("is-positive", savings >= 0);
      elements.projectedDelta.classList.toggle("is-negative", savings < 0);
    }
    if (elements.co2Saved) {
      elements.co2Saved.textContent = `${fmtNum(savings, 2)} kg`;
    }
    if (elements.treesSaved) {
      elements.treesSaved.textContent = `${fmtNum(savings / treeAbsorption, 1)} trees`;
    }
    if (elements.fuelCostSaved) {
      const transportSaved = Math.max(0, transportBase - scenario.projected.transport);
      elements.fuelCostSaved.textContent = formatCurrency(transportSaved * fuelRate);
    }
    if (elements.currentScore) {
      elements.currentScore.textContent = fmtNum(currentScore, 1);
    }
    if (elements.projectedScore) {
      elements.projectedScore.textContent = fmtNum(projectedScore, 1);
    }
    if (elements.scoreDelta) {
      elements.scoreDelta.textContent = `${scoreDelta >= 0 ? "+" : ""}${fmtNum(scoreDelta, 0)} pts`;
      elements.scoreDelta.classList.toggle("is-positive", scoreDelta >= 0);
      elements.scoreDelta.classList.toggle("is-negative", scoreDelta < 0);
    }
    if (elements.scoreRing) {
      elements.scoreRing.style.setProperty("--score-pct", String(projectedScore));
    }
    if (elements.scoreRingInner) {
      elements.scoreRingInner.textContent = fmtNum(projectedScore, 0);
    }
    if (elements.scoreRingLabel) {
      elements.scoreRingLabel.textContent = `${fmtNum(currentScore, 0)} -> ${fmtNum(projectedScore, 0)}`;
    }

    ensureChart(scenario);
  };

  const syncLabels = () => {
    const pairs = [
      [elements.car, "sim-slider-value", "car", "%"],
      [elements.diet, "sim-slider-value", "diet", ""],
      [elements.electricity, "sim-slider-value", "electricity", "%"],
      [elements.transit, "sim-slider-value", "transit", " days/week"],
    ];

    pairs.forEach(([input, selector, key, suffix]) => {
      if (!input) return;
      const label = input.parentElement ? input.parentElement.querySelector(`.${selector}[data-value="${key}"]`) : null;
      if (!label) return;
      if (key === "diet") {
        label.textContent = ["Meat-heavy", "Balanced", "Vegetarian", "Vegan"][clamp(Math.round(Number(input.value || 0)), 0, 3)];
      } else if (key === "transit") {
        label.textContent = `${Math.round(Number(input.value || 0))}${suffix}`;
      } else {
        label.textContent = `${Math.round(Number(input.value || 0))}${suffix}`;
      }
    });
  };

  const bindInput = (input) => {
    if (!input) return;
    input.addEventListener("input", () => {
      syncLabels();
      render();
    });
  };

  if (elements.car) elements.car.value = String(elements.car.value || 0);
  if (elements.diet) elements.diet.value = String(elements.diet.value || 0);
  if (elements.electricity) elements.electricity.value = String(elements.electricity.value || 0);
  if (elements.transit) elements.transit.value = String(elements.transit.value || 0);

  [elements.car, elements.diet, elements.electricity, elements.transit].forEach(bindInput);
  syncLabels();
  render();
})();
