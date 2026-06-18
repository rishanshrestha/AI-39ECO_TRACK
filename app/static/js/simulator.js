(() => {
  const bootstrap = window.SIMULATOR_BOOTSTRAP || {};
  const state = {
    current: window.SIMULATOR_CURRENT_AVERAGES || bootstrap.current || {
      transport_kg: 0,
      food_kg: 0,
      electricity_kg: 0,
      total_kg: 0,
      current_score: 0,
    },
    projected: bootstrap.projected || {
      transport_kg: 0,
      food_kg: 0,
      electricity_kg: 0,
      total_kg: 0,
      score: 0,
    },
    inputs: bootstrap.inputs || {
      car_pct: 0,
      diet_type: "omnivore",
      electricity_pct: 0,
      transit_days: 0,
    },
    timer: null,
  };

  const els = {
    car: document.getElementById("car_pct"),
    electricity: document.getElementById("electricity_pct"),
    transit: document.getElementById("transit_days"),
    carLabel: document.getElementById("car_pct_label"),
    dietLabel: document.getElementById("diet_type_label"),
    electricityLabel: document.getElementById("electricity_pct_label"),
    transitLabel: document.getElementById("transit_days_label"),
    error: document.getElementById("simulator-error"),
    currentTotal: document.getElementById("current_total_display"),
    projectedTotal: document.getElementById("projected_total_display"),
    savings: document.getElementById("savings_display"),
    trees: document.getElementById("trees_display"),
    fuel: document.getElementById("fuel_display"),
    score: document.getElementById("score_display"),
    scoreCurrent: document.getElementById("score_current_display"),
    scoreProjected: document.getElementById("score_projected_display"),
    scoreDelta: document.getElementById("score_delta_display"),
    heroProjected: document.querySelector(".simulator-hero-project"),
    chart: document.getElementById("simulator-chart"),
    dietButtons: Array.from(document.querySelectorAll("[data-diet-option]")),
  };

  if (!els.car || !els.electricity || !els.transit || !els.chart || !els.dietButtons.length) {
    return;
  }

  const formatKg = (value) => `${Number(value || 0).toFixed(1)} kg/day`;
  const formatTrees = (value) => `~ ${Number(value || 0).toFixed(2)} trees/day`;
  const formatMoney = (value) => `~ $${Number(value || 0).toFixed(2)}/day`;

  const dietLabel = (value) => {
    const map = { omnivore: "Omnivore", vegetarian: "Vegetarian", vegan: "Vegan" };
    return map[String(value || "").toLowerCase()] || "Omnivore";
  };

  const setError = (message) => {
    if (!els.error) return;
    if (!message) {
      els.error.hidden = true;
      els.error.textContent = "";
      return;
    }
    els.error.hidden = false;
    els.error.textContent = message;
  };

  const setProjectedTone = (currentTotal, projectedTotal) => {
    if (!els.heroProjected) return;
    els.heroProjected.classList.remove("is-lower", "is-higher", "is-neutral");
    if (projectedTotal < currentTotal) {
      els.heroProjected.classList.add("is-lower");
      return;
    }
    if (projectedTotal > currentTotal) {
      els.heroProjected.classList.add("is-higher");
      return;
    }
    els.heroProjected.classList.add("is-neutral");
  };

  const setScoreTone = (delta) => {
    if (!els.scoreDelta) return;
    els.scoreDelta.classList.remove("simulator-score-positive", "simulator-score-negative");
    if (delta > 0) {
      els.scoreDelta.classList.add("simulator-score-positive");
    } else if (delta < 0) {
      els.scoreDelta.classList.add("simulator-score-negative");
    }
  };

  const renderChart = (payload) => {
    if (!els.chart) return;

    const groups = [
      {
        key: "transport",
        label: "Transport",
        current: Number(payload.current.transport_kg || 0),
        projected: Number(payload.projected.transport_kg || 0),
      },
      {
        key: "food",
        label: "Food",
        current: Number(payload.current.food_kg || 0),
        projected: Number(payload.projected.food_kg || 0),
      },
      {
        key: "electricity",
        label: "Electricity",
        current: Number(payload.current.electricity_kg || 0),
        projected: Number(payload.projected.electricity_kg || 0),
      },
    ];

    const maxValue = Math.max(0, ...groups.flatMap((item) => [item.current, item.projected]));
    const scale = maxValue > 0 ? maxValue : 1;

    els.chart.innerHTML = "";
    groups.forEach((group) => {
      const source = document.createElement("div");
      source.className = "simulator-source";

      const title = document.createElement("div");
      title.className = "simulator-source-title";
      title.textContent = group.label;

      const bars = document.createElement("div");
      bars.className = "simulator-source-bars";

      const makeBar = (value, label, toneClass) => {
        const wrap = document.createElement("div");
        wrap.className = "simulator-bar-wrap";

        const shell = document.createElement("div");
        shell.className = "simulator-bar-shell";

        const bar = document.createElement("div");
        bar.className = `simulator-bar ${toneClass}`;
        bar.style.height = `${Math.max((value / scale) * 100, value > 0 ? 4 : 0)}%`;
        bar.style.maxHeight = "180px";
        bar.style.width = "100%";
        bar.title = `${label}: ${value.toFixed(2)} kg/day`;

        shell.appendChild(bar);

        const valueEl = document.createElement("div");
        valueEl.className = "simulator-bar-value";
        valueEl.textContent = `${value.toFixed(2)} kg`;

        const labelEl = document.createElement("div");
        labelEl.className = "simulator-bar-label";
        labelEl.textContent = label;

        wrap.appendChild(shell);
        wrap.appendChild(valueEl);
        wrap.appendChild(labelEl);
        return wrap;
      };

      bars.appendChild(makeBar(group.current, "Current", "current"));
      bars.appendChild(makeBar(group.projected, "Projected", "projected"));

      source.appendChild(title);
      source.appendChild(bars);
      els.chart.appendChild(source);
    });
  };

  const renderPayload = (payload) => {
    if (!payload || !payload.current || !payload.projected || !payload.savings) return;

    state.projected = payload.projected;

    if (els.currentTotal) {
      els.currentTotal.textContent = formatKg(payload.current.total_kg);
    }
    if (els.projectedTotal) {
      els.projectedTotal.textContent = formatKg(payload.projected.total_kg);
    }
    if (els.savings) {
      const sign = Number(payload.savings.kg || 0) >= 0 ? "-" : "+";
      els.savings.textContent = `${sign}${Math.abs(Number(payload.savings.kg || 0)).toFixed(1)} kg CO2/day`;
    }
    if (els.trees) {
      els.trees.textContent = formatTrees(payload.savings.trees_saved);
    }
    if (els.fuel) {
      els.fuel.textContent = formatMoney(payload.savings.fuel_cost_saved);
    }
    if (els.scoreCurrent) {
      els.scoreCurrent.textContent = `${payload.current.score}`;
    }
    if (els.scoreProjected) {
      els.scoreProjected.textContent = `${payload.projected.score}`;
    }
    if (els.scoreDelta) {
      els.scoreDelta.textContent = `${payload.score_delta >= 0 ? "+" : ""}${payload.score_delta}`;
      setScoreTone(Number(payload.score_delta || 0));
    }

    setProjectedTone(Number(payload.current.total_kg || 0), Number(payload.projected.total_kg || 0));
    renderChart(payload);
    setError("");
  };

  const syncLabels = () => {
    if (els.carLabel) els.carLabel.textContent = `${Number(els.car.value || 0)}%`;
    if (els.dietLabel) els.dietLabel.textContent = dietLabel(state.inputs.diet_type || "omnivore");
    if (els.electricityLabel) els.electricityLabel.textContent = `${Number(els.electricity.value || 0)}%`;
    if (els.transitLabel) els.transitLabel.textContent = `${Number(els.transit.value || 0)} days`;
    els.dietButtons.forEach((button) => {
      const isActive = button.dataset.dietOption === (state.inputs.diet_type || "omnivore");
      button.classList.toggle("is-active", isActive);
      button.setAttribute("aria-pressed", String(isActive));
    });
  };

  const readInputs = () => ({
    car_pct: Number(els.car.value || 0),
    diet_type: state.inputs.diet_type || "omnivore",
    electricity_pct: Number(els.electricity.value || 0),
    transit_days: Number(els.transit.value || 0),
  });

  const scheduleSimulate = () => {
    window.clearTimeout(state.timer);
    state.timer = window.setTimeout(async () => {
      const inputs = readInputs();
      state.inputs = inputs;
      syncLabels();
      try {
        const response = await fetch("/simulator/simulate", {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "Accept": "application/json",
          },
          body: JSON.stringify(inputs),
        });

        const data = await response.json().catch(() => ({}));
        if (!response.ok || data.error) {
          setError(data.error || "Unable to calculate the simulation right now.");
          return;
        }

        renderPayload(data);
      } catch (error) {
        setError("Unable to calculate the simulation right now.");
      }
    }, 300);
  };

  const bind = (el) => {
    el.addEventListener("input", () => {
      syncLabels();
      scheduleSimulate();
    });
    el.addEventListener("change", () => {
      syncLabels();
      scheduleSimulate();
    });
  };

  bind(els.car);
  bind(els.electricity);
  bind(els.transit);

  els.dietButtons.forEach((button) => {
    button.addEventListener("click", () => {
      state.inputs.diet_type = button.dataset.dietOption || "omnivore";
      syncLabels();
      scheduleSimulate();
    });
  });

  syncLabels();
  renderPayload(bootstrap);

  window.fetch("/simulator/averages", {
    method: "GET",
    headers: {
      "Accept": "application/json",
    },
    credentials: "same-origin",
  })
    .then((response) => response.json())
    .then((data) => {
      state.current = {
        transport_kg: Number(data.transport_kg || 0),
        food_kg: Number(data.food_kg || 0),
        electricity_kg: Number(data.electricity_kg || 0),
        total_kg: Number(data.total_kg || 0),
        current_score: Number(data.current_score || 0),
      };
    })
    .catch(() => {});
})();
