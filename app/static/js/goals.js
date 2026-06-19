(() => {
  const root = document.querySelector("[data-goal-root]");
  if (!root) {
    return;
  }

  const slider = root.querySelector("[data-goal-slider]");
  const sliderValue = root.querySelector("[data-goal-slider-value]");
  const targetDisplays = Array.from(root.querySelectorAll("[data-goal-target-display]"));
  const actualDisplays = Array.from(root.querySelectorAll("[data-goal-actual-display]"));
  const streakDisplays = Array.from(root.querySelectorAll("[data-goal-streak-display]"));
  const progressBars = Array.from(root.querySelectorAll("[data-goal-progress-bar]"));
  const progressTexts = Array.from(root.querySelectorAll("[data-goal-progress-text]"));
  const statusTexts = Array.from(root.querySelectorAll("[data-goal-status-text]"));
  const feedback = root.querySelector("[data-goal-feedback]");
  const earnedCount = root.querySelector("[data-goal-earned-count]");
  const badgeTiles = Array.from(root.querySelectorAll("[data-badge-code]"));

  const formatKg = (value) => `${Number(value || 0).toFixed(1)} kg`;

  const applyPayload = (payload) => {
    const target = Number(payload?.target_kg || 0);
    const today = Number(payload?.today_kg || 0);
    const streak = Number(payload?.streak || 0);
    const progress = Number(payload?.progress_pct || 0);
    const width = Number(payload?.progress_width || 0);
    const statusTone = String(payload?.status_tone || "neutral");
    const statusLabel = String(payload?.status_label || "No logs yet");

    if (slider) {
      slider.value = String(Math.round(target));
    }
    if (sliderValue) {
      sliderValue.textContent = `${Math.round(target)} kg`;
    }
    targetDisplays.forEach((node) => {
      node.textContent = formatKg(target);
    });
    actualDisplays.forEach((node) => {
      node.textContent = formatKg(today);
    });
    streakDisplays.forEach((node) => {
      node.textContent = streak > 0 ? `${streak} day${streak === 1 ? "" : "s"}` : "No streak";
    });
    progressBars.forEach((node) => {
      node.style.width = `${Math.max(0, Math.min(100, width))}%`;
    });
    progressTexts.forEach((node) => {
      node.textContent = `${Math.max(0, Math.round(progress))}%`;
    });
    statusTexts.forEach((node) => {
      node.textContent = statusLabel;
      node.classList.remove("goal-status-good", "goal-status-danger", "goal-status-neutral");
      node.classList.add(`goal-status-${statusTone === "danger" ? "danger" : statusTone === "good" ? "good" : "neutral"}`);
    });
    if (earnedCount) {
      earnedCount.textContent = String(Number(payload?.earned_badge_count || 0));
    }
    if (feedback) {
      feedback.hidden = true;
      feedback.textContent = "";
    }

    const badges = Array.isArray(payload?.badges) ? payload.badges : [];
    badgeTiles.forEach((tile) => {
      const code = tile.getAttribute("data-badge-code");
      const badge = badges.find((item) => String(item.code) === code);
      if (!badge) {
        return;
      }
      const icon = tile.querySelector("[data-badge-icon]");
      const label = tile.querySelector("[data-badge-label]");
      const description = tile.querySelector("[data-badge-description]");

      tile.classList.toggle("is-earned", Boolean(badge.earned));
      tile.classList.toggle("is-locked", !badge.earned);
      if (icon) {
        icon.textContent = badge.earned ? String(badge.icon || "military_tech") : "lock";
      }
      if (label) {
        label.textContent = String(badge.label || "");
      }
      if (description) {
        description.textContent = String(badge.description || "");
      }
    });
  };

  const refreshProgress = async () => {
    try {
      const response = await fetch("/goals/progress", { credentials: "same-origin" });
      const payload = await response.json().catch(() => null);
      if (response.ok && payload) {
        applyPayload(payload);
      }
    } catch (error) {
      console.error("Goal refresh failed", error);
    }
  };

  const saveTarget = async () => {
    if (!slider) {
      return;
    }

    const target = Number(slider.value || 0);
    if (!Number.isFinite(target)) {
      return;
    }

    if (sliderValue) {
      sliderValue.textContent = `${target} kg`;
    }

    try {
      const response = await fetch("/goals/target", {
        method: "POST",
        credentials: "same-origin",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ target_kg: target }),
      });
      const payload = await response.json().catch(() => null);
      if (response.ok && payload) {
        applyPayload(payload);
      } else if (payload?.error) {
        if (feedback) {
          feedback.textContent = String(payload.error);
          feedback.hidden = false;
        }
        console.warn(payload.error);
      }
    } catch (error) {
      if (feedback) {
        feedback.textContent = "Unable to save the target right now.";
        feedback.hidden = false;
      }
      console.error("Goal save failed", error);
    }
  };

  if (slider) {
    slider.addEventListener("change", saveTarget);
  }

  refreshProgress();
})();
