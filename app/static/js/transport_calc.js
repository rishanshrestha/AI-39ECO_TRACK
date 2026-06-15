document.addEventListener("DOMContentLoaded", () => {
    const calcButton = document.getElementById("calc-btn");
    const distanceInput = document.getElementById("distance-input");
    const errorMsg = document.getElementById("input-error");
    const placeholder = document.querySelector(".result-placeholder");
    const resultContent = document.querySelector(".result-content");
    const logButton = document.getElementById("log-btn");
    const logStatus = document.getElementById("log-status");

    let selectedMode = null;
    let lastResult = null;

    const modeIcons = {
        car_petrol: "🚗",
        car_diesel: "🚘",
        car_electric: "🔌",
        bus: "🚌",
        train: "🚆",
        flight: "✈️",
        motorcycle: "🏍️",
        bicycle: "🚲",
        walk: "🚶",
    };

    const getCsrfToken = () => {
        const meta = document.querySelector('meta[name="csrf-token"]');
        return meta ? meta.content : "";
    };

    const setCo2Color = (value, isZero) => {
        const co2Display = document.getElementById("co2-display");
        co2Display.classList.remove("green", "amber", "red");
        if (isZero) {
            co2Display.classList.add("green");
        } else if (value < 1) {
            co2Display.classList.add("amber");
        } else if (value >= 5) {
            co2Display.classList.add("red");
        }
    };

    const showError = (message) => {
        errorMsg.textContent = message;
    };

    const clearError = () => {
        errorMsg.textContent = "";
    };

    const checkFormReady = () => {
        const distanceValue = parseFloat(distanceInput.value);
        const isValid =
            selectedMode && Number.isFinite(distanceValue) && distanceValue > 0;
        calcButton.disabled = !isValid;
    };

    const animateNumber = (el, target, duration) => {
        const startTime = performance.now();
        const startValue = 0;

        const step = (timestamp) => {
            const progress = Math.min((timestamp - startTime) / duration, 1);
            const value = startValue + (target - startValue) * progress;
            el.textContent = value.toFixed(3);
            if (progress < 1) {
                requestAnimationFrame(step);
            }
        };

        requestAnimationFrame(step);
    };

    const getComparison = (co2Kg) => {
        if (co2Kg === 0) {
            return "Zero emissions — great choice! 🌿";
        }
        if (co2Kg < 0.1) {
            return "Less than a 10-minute phone charge worth of emissions.";
        }
        if (co2Kg < 1) {
            return `About ${Math.round(co2Kg * 1000)}g — lighter than a bottle of water.`;
        }
        if (co2Kg < 5) {
            return `Equivalent to charging around ${Math.round(co2Kg * 122)} smartphones.`;
        }
        if (co2Kg < 20) {
            return `Similar to leaving a 60W bulb on for ${Math.round(co2Kg * 16.7)} hours.`;
        }
        return "Consider combining trips or switching to lower-emission transport.";
    };

    const updateResultCard = (data) => {
        const modeLabel = document.getElementById("result-mode");
        const distanceLabel = document.getElementById("result-distance");
        const factorLabel = document.getElementById("result-factor");
        const comparisonText = document.getElementById("comparison-text");

        placeholder.classList.add("hidden");
        resultContent.classList.add("visible");

        animateNumber(document.getElementById("co2-display"), data.co2_kg, 700);
        modeLabel.textContent = data.mode_label;
        distanceLabel.textContent = `${data.distance_km} km`;
        factorLabel.textContent = `${Math.round(data.factor * 1000)} g/km`;
        comparisonText.textContent = getComparison(data.co2_kg);
        setCo2Color(data.co2_kg, data.is_zero);

        logButton.style.display = "inline-flex";
        logStatus.textContent = "";
        lastResult = data;
    };

    const prependHistoryRow = (trip) => {
        const tbody = document.querySelector("#history-table tbody");
        const emptyRow = tbody.querySelector(".empty-row");
        if (emptyRow) {
            emptyRow.remove();
        }

        const row = document.createElement("tr");
        row.classList.add("row-flash");

        const modeCell = document.createElement("td");
        const modeIcon = modeIcons[trip.mode] || "🚲";
        const modeLabel = window.MODE_LABELS?.[trip.mode] || trip.mode;
        modeCell.textContent = `${modeIcon} ${modeLabel}`;

        const distanceCell = document.createElement("td");
        distanceCell.textContent = Number(trip.distance_km).toFixed(2);

        const co2Cell = document.createElement("td");
        co2Cell.textContent = Number(trip.co2_kg).toFixed(3);

        const dateCell = document.createElement("td");
        dateCell.textContent = trip.logged_at;

        const noteCell = document.createElement("td");
        noteCell.textContent = trip.note || "—";

        row.append(modeCell, distanceCell, co2Cell, dateCell, noteCell);
        tbody.prepend(row);
    };

    const calculateCO2 = async () => {
        clearError();
        logStatus.textContent = "";
        const distanceValue = parseFloat(distanceInput.value);
        if (!selectedMode || !Number.isFinite(distanceValue) || distanceValue <= 0) {
            showError("Please select a mode and enter a valid distance.");
            return;
        }

        calcButton.disabled = true;
        calcButton.textContent = "Calculating...";

        try {
            const response = await fetch("/transport/calculate", {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRFToken": getCsrfToken(),
                },
                body: JSON.stringify({
                    mode: selectedMode,
                    distance: distanceValue,
                }),
            });
            const data = await response.json();
            if (!response.ok) {
                showError(data.error || "Unable to calculate emissions.");
                return;
            }
            updateResultCard(data);
        } catch (error) {
            showError("Network error. Please try again.");
        } finally {
            calcButton.disabled = false;
            calcButton.textContent = "Calculate Emissions";
            checkFormReady();
        }
    };

    const logTrip = async () => {
        if (!lastResult) {
            return;
        }
        clearError();
        logStatus.textContent = "Saving...";

        const noteInput = document.getElementById("trip-note");
        const noteValue = noteInput ? noteInput.value.trim() : "";

        try {
            const response = await fetch("/transport/log", {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRFToken": getCsrfToken(),
                },
                body: JSON.stringify({
                    mode: lastResult.mode,
                    distance: lastResult.distance_km,
                    co2_kg: lastResult.co2_kg,
                    note: noteValue,
                }),
            });
            const data = await response.json();
            if (!response.ok) {
                showError(data.error || "Unable to save the trip.");
                logStatus.textContent = "";
                return;
            }
            prependHistoryRow(data.trip);
            logButton.style.display = "none";
            logStatus.textContent = "Saved!";
        } catch (error) {
            showError("Network error. Please try again.");
            logStatus.textContent = "";
        }
    };

    window.selectMode = (mode) => {
        document.querySelectorAll(".mode-tile").forEach((tile) => {
            tile.classList.remove("active");
        });
        const activeTile = document.querySelector(`.mode-tile[data-mode="${mode}"]`);
        if (activeTile) {
            activeTile.classList.add("active");
        }
        selectedMode = mode;
        checkFormReady();
    };

    window.calculateCO2 = calculateCO2;
    window.logTrip = logTrip;

    distanceInput.addEventListener("input", checkFormReady);
    checkFormReady();
});
