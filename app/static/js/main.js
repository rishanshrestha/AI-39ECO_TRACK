// EcoTrack AI shell interactions
function renderThemeIcon(theme) {
  const sunIcon = "<svg viewBox='0 0 24 24' aria-hidden='true' focusable='false'><circle cx='12' cy='12' r='4'></circle><path d='M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41'></path></svg>";
  const moonIcon = "<svg viewBox='0 0 24 24' aria-hidden='true' focusable='false'><path d='M21 12.79A9 9 0 1 1 11.21 3c.1 0 .2 0 .3.01A7 7 0 0 0 21 12.79z'></path></svg>";
  return theme === "light" ? moonIcon : sunIcon;
}

function resolveTopbarSearchTarget(rawQuery) {
  const query = String(rawQuery || "").trim().toLowerCase();
  if (!query) return null;

  const routes = [
    { terms: ["dashboard", "overview", "home"], url: "/dashboard" },
    { terms: ["carbon overview", "footprint", "carbon"], url: "/footprint/" },
    { terms: ["transport", "commute", "travel"], url: "/footprint/transport" },
    { terms: ["electricity", "power", "energy"], url: "/footprint/electricity" },
    { terms: ["food", "meal", "diet"], url: "/footprint/food" },
    { terms: ["monthly trends", "trends"], url: "/monthly-trends" },
    { terms: ["live calculator", "calculator"], url: "/footprint/live-calculator" },
    { terms: ["ai insights", "insights"], url: "/ai/" },
    { terms: ["forecast", "6 month", "six month"], url: "/ai/forecast" },
    { terms: ["anomaly", "anomalies", "spike"], url: "/anomaly" },
    { terms: ["recommendation", "tips"], url: "/ai/recommendations" },
    { terms: ["daily goal", "goal", "co2 goal", "reduction goal"], url: "/goals" },
    { terms: ["aqi", "air quality", "environment"], url: "/environment/aqi" },
    { terms: ["alerts", "notification", "warnings"], url: "/environment/alerts" },
    { terms: ["industry", "fuel", "emission intensity", "risk", "compliance"], url: "/industry/" },
    { terms: ["reports", "pdf"], url: "/reports" },
    { terms: ["chatbot", "chat", "ai chat"], url: "/chatbot/" },
  ];

  for (const route of routes) {
    if (route.terms.some((term) => query.includes(term))) {
      return route.url;
    }
  }

  return query.length > 2 ? "/dashboard" : null;
}

function toggleTheme() {
  const html = document.documentElement;
  const body = document.body;
  const current = html.getAttribute("data-theme");
  const next = current === "light" ? "dark" : "light";
  html.setAttribute("data-theme", next);
  if (body) {
    body.classList.toggle("light-mode", next === "light");
  }
  localStorage.setItem("theme", next);
  const toggle = document.getElementById("theme-toggle");
  if (toggle) {
    toggle.innerHTML = renderThemeIcon(next);
  }
}

(function () {
  const saved = localStorage.getItem("theme") || "dark";
  document.documentElement.setAttribute("data-theme", saved);
  if (document.body) {
    document.body.classList.toggle("light-mode", saved === "light");
  }
  const btn = document.getElementById("theme-toggle");
  if (btn) btn.innerHTML = renderThemeIcon(saved);
})();

(function () {
  const input = document.getElementById("topbar-search-input");
  if (!input) return;

  const goSearch = () => {
    const target = resolveTopbarSearchTarget(input.value);
    if (!target) return;
    window.location.href = target;
  };

  input.addEventListener("keydown", (event) => {
    if (event.key !== "Enter") return;
    event.preventDefault();
    goSearch();
  });
})();

// Landing mobile auth menu
(function () {
  const MOBILE_BREAKPOINT = 640;

  document.addEventListener("DOMContentLoaded", () => {
    const nav = document.querySelector(".landing-nav");
    const toggle = document.getElementById("landing-menu-toggle");
    const menu = document.getElementById("landing-mobile-menu");
    if (!nav || !toggle || !menu) return;

    const setOpen = (open) => {
      nav.classList.toggle("menu-open", open);
      toggle.setAttribute("aria-expanded", String(open));
      toggle.setAttribute("aria-label", open ? "Close navigation menu" : "Open navigation menu");
      menu.hidden = !open;
    };

    toggle.addEventListener("click", (event) => {
      event.stopPropagation();
      setOpen(!nav.classList.contains("menu-open"));
    });

    menu.addEventListener("click", (event) => {
      if (event.target.closest("a")) {
        setOpen(false);
      }
    });

    document.addEventListener("click", (event) => {
      if (!nav.contains(event.target)) {
        setOpen(false);
      }
    });

    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape") {
        setOpen(false);
      }
    });

    window.addEventListener("resize", () => {
      if (window.innerWidth > MOBILE_BREAKPOINT) {
        setOpen(false);
      }
    });
  });
})();

// Auth page compatibility helpers (supports legacy and new auth markup)
(function () {
  const removeMicrosoftButton = () => {
    const candidates = Array.from(document.querySelectorAll("a,button,div,span"));
    candidates.forEach((el) => {
      const txt = (el.textContent || "").trim().toLowerCase();
      if (!txt) return;
      if (txt.includes("continue with microsoft")) {
        const removable = el.closest("a,button,.social-btn,.oauth-btn,.auth-social-btn,.auth-social-item") || el;
        removable.remove();
      }
    });
  };

  const resolveToggleTarget = (toggle) => {
    const explicit = toggle.getAttribute("data-toggle-password")
      || toggle.getAttribute("data-target")
      || toggle.getAttribute("aria-controls");
    if (explicit) return document.getElementById(explicit);

    const wrap = toggle.closest(".auth-input-wrap,.input-group,.password-field,.field,.form-group");
    if (wrap) return wrap.querySelector("input[type='password'],input[type='text']");
    return null;
  };

  const bindPasswordToggle = (toggle) => {
    if (!toggle || toggle.dataset.boundPwToggle === "1") return;
    toggle.dataset.boundPwToggle = "1";
    toggle.addEventListener("click", (event) => {
      event.preventDefault();
      const input = resolveToggleTarget(toggle);
      if (!input) return;
      const reveal = input.type === "password";
      input.type = reveal ? "text" : "password";
      if (toggle.textContent && (toggle.textContent.includes("Show") || toggle.textContent.includes("Hide"))) {
        toggle.textContent = reveal ? "Hide" : "Show";
      }
      toggle.setAttribute("aria-label", reveal ? "Hide password" : "Show password");
    });
  };

  const initPasswordToggles = () => {
    document
      .querySelectorAll("#password-toggle,[data-toggle-password],.password-toggle,.toggle-password,[data-password-toggle]")
      .forEach(bindPasswordToggle);
  };

  document.addEventListener("DOMContentLoaded", () => {
    removeMicrosoftButton();
    initPasswordToggles();
  });
})();

// Landing navbar: hide on scroll down, show on scroll up
(function () {
  const nav = document.querySelector(".landing-nav");
  if (!nav) return;

  let lastY = window.scrollY || 0;
  let ticking = false;
  const TOP_LOCK = 20;
  const DELTA = 8;

  const updateNav = () => {
    const currentY = window.scrollY || 0;
    const diff = currentY - lastY;

    if (currentY <= TOP_LOCK) {
      nav.classList.remove("nav-hidden");
      nav.classList.add("nav-visible");
      lastY = currentY;
      ticking = false;
      return;
    }

    if (diff > DELTA) {
      nav.classList.add("nav-hidden");
      nav.classList.remove("nav-visible");
    } else if (diff < -DELTA) {
      nav.classList.remove("nav-hidden");
      nav.classList.add("nav-visible");
    }

    lastY = currentY;
    ticking = false;
  };

  window.addEventListener("scroll", () => {
    if (ticking) return;
    ticking = true;
    window.requestAnimationFrame(updateNav);
  }, { passive: true });
})();

// Auto-dismiss flash messages on dashboard pages
document.addEventListener("DOMContentLoaded", () => {
  const flashes = Array.from(document.querySelectorAll(".flash-message"));
  if (!flashes.length) return;

  flashes.forEach((flash) => {
    const timeout = Number(flash.dataset.timeout || 3500);
    window.setTimeout(() => {
      flash.classList.add("is-dismissing");
      window.setTimeout(() => flash.remove(), 220);
    }, timeout);
  });
});

function toggleProfileMenu() {
  const popup = document.getElementById("profilePopup");
  if (!popup) return;
  popup.classList.toggle("active");
}

function openProfileEditor() {
  const modal = document.getElementById("profileEditorModal");
  const popup = document.getElementById("profilePopup");
  if (popup) popup.classList.remove("active");
  if (!modal) return;
  modal.classList.add("active");
  modal.setAttribute("aria-hidden", "false");
}

function closeProfileEditor() {
  const modal = document.getElementById("profileEditorModal");
  if (!modal) return;
  modal.classList.remove("active");
  modal.setAttribute("aria-hidden", "true");
}

document.addEventListener("click", (event) => {
  const profile = document.getElementById("sidebarProfile");
  const popup = document.getElementById("profilePopup");
  if (!popup || !profile) return;
  if (!profile.contains(event.target)) {
    popup.classList.remove("active");
  }

  const modal = document.getElementById("profileEditorModal");
  const dialog = document.querySelector(".profile-editor-dialog");
  if (modal && modal.classList.contains("active") && !dialog?.contains(event.target) && event.target === modal) {
    closeProfileEditor();
  }
});

document.addEventListener("DOMContentLoaded", () => {
  const fileInput = document.getElementById("profilePhotoInput");
  const imageEl = document.getElementById("profileEditorAvatarImage");
  const initialsEl = document.getElementById("profileEditorAvatarInitials");
  const profileTrigger = document.getElementById("profileTrigger");

  if (profileTrigger) {
    profileTrigger.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        toggleProfileMenu();
      }
    });
  }

  if (!fileInput || !imageEl) return;
  fileInput.addEventListener("change", () => {
    const file = fileInput.files && fileInput.files[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = (e) => {
      imageEl.src = e.target?.result || "";
      imageEl.hidden = false;
      if (initialsEl) initialsEl.hidden = true;
    };
    reader.readAsDataURL(file);
  });
});

function showInlineProfileErrors(errors) {
  document.querySelectorAll("[data-field-error]").forEach((el) => {
    const key = el.getAttribute("data-field-error");
    el.textContent = (errors && errors[key]) || "";
  });
}

function showToast(message, category = "success") {
  const stack = document.querySelector(".flash-stack") || document.body.appendChild(Object.assign(document.createElement("div"), { className: "flash-stack" }));
  const toast = document.createElement("div");
  toast.className = `flash-message flash-${category}`;
  toast.innerHTML = `<span>${message}</span><button type="button" aria-label="Dismiss alert">×</button>`;
  toast.querySelector("button")?.addEventListener("click", () => toast.remove());
  stack.appendChild(toast);
  window.setTimeout(() => {
    toast.classList.add("is-dismissing");
    window.setTimeout(() => toast.remove(), 220);
  }, 2600);
}

document.addEventListener("DOMContentLoaded", () => {
  const form = document.getElementById("profileEditorForm");
  if (!form) return;
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    showInlineProfileErrors({});
    const formData = new FormData(form);
    const res = await fetch(form.action, {
      method: "POST",
      body: formData,
      credentials: "same-origin",
      headers: { "X-Requested-With": "XMLHttpRequest" },
    });
    const data = await res.json();
    if (!res.ok || !data.ok) {
      showInlineProfileErrors(data.errors || {});
      return;
    }

    const nameEl = document.querySelector(".sidebar-username");
    const popupNameEl = document.querySelector(".popup-username");
    const initialsEls = document.querySelectorAll(".sidebar-avatar, .popup-avatar, #profileEditorAvatarInitials");
    if (nameEl) nameEl.textContent = data.user.display_name;
    if (popupNameEl) popupNameEl.textContent = data.user.display_name;
    initialsEls.forEach((el) => {
      if (!el.querySelector("img")) {
        el.textContent = data.user.initials;
      }
    });
    closeProfileEditor();
    showToast("Profile updated", "success");
    window.setTimeout(() => window.location.reload(), 500);
  });
});

(function () {
  const MOBILE_BREAKPOINT = 980;
  const root = document.querySelector(".app-shell");
  const toggleBtn = document.querySelector("[data-toggle-sidebar]");
  const closeBackdrop = document.querySelector("[data-close-sidebar]");

  if (!root || !toggleBtn) {
    return;
  }

  const setToggleIcon = () => {
    const icon = toggleBtn.querySelector(".toggle-icon");
    const isMobile = window.innerWidth <= MOBILE_BREAKPOINT;
    const isOpen = isMobile ? root.classList.contains("sidebar-open") : !root.classList.contains("sidebar-collapsed");
    toggleBtn.setAttribute("aria-expanded", String(isOpen));
    if (icon) {
      icon.textContent = isOpen ? "menu_open" : "menu";
    }
  };

  const applyDesktopPreference = () => {
    if (window.innerWidth <= MOBILE_BREAKPOINT) {
      root.classList.remove("sidebar-collapsed");
      setToggleIcon();
      return;
    }
    const saved = localStorage.getItem("ecotrack_sidebar");
    if (saved === "collapsed") {
      root.classList.add("sidebar-collapsed");
    } else {
      root.classList.remove("sidebar-collapsed");
    }
    root.classList.remove("sidebar-open");
    setToggleIcon();
  };

  const toggleSidebar = () => {
    if (window.innerWidth <= MOBILE_BREAKPOINT) {
      root.classList.toggle("sidebar-open");
      setToggleIcon();
      return;
    }

    root.classList.toggle("sidebar-collapsed");
    const collapsed = root.classList.contains("sidebar-collapsed");
    localStorage.setItem("ecotrack_sidebar", collapsed ? "collapsed" : "expanded");
    setToggleIcon();
  };

  toggleBtn.addEventListener("click", toggleSidebar);

  if (closeBackdrop) {
    closeBackdrop.addEventListener("click", () => {
      root.classList.remove("sidebar-open");
      setToggleIcon();
    });
  }

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      const popup = document.getElementById("profilePopup");
      if (popup) {
        popup.classList.remove("active");
      }
      closeProfileEditor();
      root.classList.remove("sidebar-open");
      setToggleIcon();
    }
  });

  window.addEventListener("resize", applyDesktopPreference);
  applyDesktopPreference();
})();

// Keep the sidebar scrolled where the user left it between page loads.
(function () {
  const sidebar = document.querySelector(".sidebar-inner");
  if (!sidebar) return;

  const STORAGE_KEY = "ecotrack_sidebar_scroll_top";

  const restoreScroll = () => {
    const saved = Number(localStorage.getItem(STORAGE_KEY) || "0");
    if (Number.isFinite(saved) && saved > 0) {
      sidebar.scrollTop = saved;
    }
  };

  const saveScroll = () => {
    localStorage.setItem(STORAGE_KEY, String(Math.max(0, Math.round(sidebar.scrollTop || 0))));
  };

  const centerActiveItem = () => {
    const activeItem = sidebar.querySelector(".nav-item.active");
    if (!activeItem) return;

    const targetTop = Math.max(
      0,
      activeItem.offsetTop - sidebar.clientHeight / 2 + activeItem.offsetHeight / 2
    );
    sidebar.scrollTop = targetTop;
  };

  sidebar.addEventListener("scroll", saveScroll, { passive: true });
  window.addEventListener("beforeunload", saveScroll);
  window.requestAnimationFrame(() => {
    window.requestAnimationFrame(() => {
      restoreScroll();
      centerActiveItem();
    });
  });
})();

// Chatbot demo responder
function sendChat(form) {
  form.preventDefault?.();
  const input = form.querySelector("input");
  const body = document.querySelector(".chat-body");
  if (!input || !body || !input.value.trim()) return false;

  const userMsg = document.createElement("div");
  userMsg.className = "msg user";
  userMsg.textContent = input.value;
  body.appendChild(userMsg);

  input.value = "";
  body.scrollTop = body.scrollHeight;
  setTimeout(() => {
    const botMsg = document.createElement("div");
    botMsg.className = "msg bot";
    botMsg.innerHTML =
      "<span class='badge badge-ai'>AI Estimate</span>" +
      "<div class='mt-2'>Switching 2 commute days to metro can save <b>~14.2 kg CO₂</b> this week.</div>";
    body.appendChild(botMsg);
    body.scrollTop = body.scrollHeight;
  }, 550);
  return false;
}

// Dashboard chart hover interaction
(function () {
  const chartStage = document.querySelector("[data-chart='last-30-days']");
  if (!chartStage) return;

  const chartSvg = chartStage.querySelector(".line-chart");
  const chartFocus = chartStage.querySelector(".chart-focus");
  const focusDate = chartStage.querySelector("[data-focus-date]");
  const focusTotal = chartStage.querySelector("[data-focus-total]");

  if (!chartSvg || !chartFocus || !focusDate || !focusTotal) return;

  const labels = [
    "Mar 27", "Mar 28", "Mar 29", "Mar 31", "Apr 2", "Apr 4", "Apr 6", "Apr 8", "Apr 10",
    "Apr 12", "Apr 14", "Apr 16", "Apr 18", "Apr 20", "Apr 22", "Apr 23", "Apr 25",
  ];
  const values = [17.0, 17.35, 16.3, 17.2, 18.1, 16.5, 16.4, 14.2, 15.6, 14.1, 13.0, 12.0, 13.8, 11.2, 12.9, 11.1, 10.4];
  const xs = [0, 50, 100, 150, 200, 250, 300, 350, 400, 450, 500, 550, 600, 650, 700, 730, 760];
  const ys = [180, 165, 154, 160, 140, 128, 132, 118, 110, 100, 112, 95, 82, 74, 68, 65, 62];

  const updateFocus = (index) => {
    const i = Math.max(0, Math.min(index, labels.length - 1));
    const xRatio = xs[i] / 760;
    const yRatio = ys[i] / 240;
    const left = 10 + xRatio * (chartSvg.clientWidth - 20);
    const top = 10 + yRatio * (chartSvg.clientHeight - 20);

    chartFocus.style.left = `${left - 16}px`;
    chartFocus.style.top = `${Math.max(12, top - 52)}px`;
    chartFocus.classList.toggle("edge-right", left > chartSvg.clientWidth - 150);
    focusDate.textContent = labels[i];
    focusTotal.textContent = `total : ${values[i].toFixed(2)}`;
  };

  const getIndexFromEvent = (event) => {
    const rect = chartSvg.getBoundingClientRect();
    const x = Math.max(0, Math.min(event.clientX - rect.left, rect.width));
    const ratio = rect.width > 0 ? x / rect.width : 0;
    return Math.round(ratio * (labels.length - 1));
  };

  chartStage.addEventListener("mousemove", (event) => updateFocus(getIndexFromEvent(event)));
  chartStage.addEventListener("mouseenter", (event) => updateFocus(getIndexFromEvent(event)));
  window.addEventListener("resize", () => updateFocus(1));
  updateFocus(1);
})();

// Forecast point interaction (show details only on hovered points)
(function () {
  const stage = document.querySelector("[data-chart='forecast-6m']");
  if (!stage) return;

  const svg = stage.querySelector(".forecast-chart");
  const points = Array.from(stage.querySelectorAll(".forecast-point"));
  const overlay = stage.querySelector(".forecast-overlay");
  const tooltip = stage.querySelector("[data-forecast-tooltip]");
  const monthEl = stage.querySelector("[data-fc-month]");
  const lowerEl = stage.querySelector("[data-fc-lower]");
  const predictedEl = stage.querySelector("[data-fc-predicted]");
  const upperEl = stage.querySelector("[data-fc-upper]");
  if (!svg || !points.length || !overlay || !tooltip || !monthEl || !lowerEl || !predictedEl || !upperEl) return;

  const data = [
    { month: "May", lower: 302, predicted: 320, upper: 342 },
    { month: "Jun", lower: 300, predicted: 321, upper: 341 },
    { month: "Jul", lower: 295, predicted: 316, upper: 336 },
    { month: "Aug", lower: 286, predicted: 304, upper: 324 },
    { month: "Sep", lower: 278, predicted: 289, upper: 310 },
    { month: "Oct", lower: 271, predicted: 278, upper: 298 },
    { month: "Nov", lower: 266, predicted: 271, upper: 291 },
  ];

  const clearActive = () => {
    points.forEach((p) => p.classList.remove("active"));
  };

  const hideOverlay = () => {
    overlay.classList.remove("active");
    clearActive();
  };

  const showAt = (index) => {
    const point = points[index];
    const row = data[index];
    if (!point || !row) return;
    clearActive();
    point.classList.add("active");

    const xRatio = Number(point.getAttribute("cx")) / 760;
    const yRatio = Number(point.getAttribute("cy")) / 240;
    const x = xRatio * (svg.clientWidth - 20) + 10;
    const y = yRatio * (svg.clientHeight - 20) + 10;
    overlay.style.setProperty("--fx", `${x}px`);
    overlay.style.setProperty("--fy", `${y}px`);
    overlay.classList.toggle("edge-right", x > svg.clientWidth - 145);

    monthEl.textContent = row.month;
    lowerEl.textContent = String(row.lower);
    predictedEl.textContent = String(row.predicted);
    upperEl.textContent = String(row.upper);
    overlay.classList.add("active");
  };

  const indexFromClientX = (clientX) => {
    const rect = svg.getBoundingClientRect();
    const x = Math.max(0, Math.min(clientX - rect.left, rect.width));
    const ratio = rect.width > 0 ? x / rect.width : 0;
    return Math.round(ratio * (points.length - 1));
  };

  stage.addEventListener("mousemove", (event) => showAt(indexFromClientX(event.clientX)));
  stage.addEventListener("mouseenter", (event) => showAt(indexFromClientX(event.clientX)));

  points.forEach((point, index) => {
    point.addEventListener("mouseenter", () => showAt(index));
    point.addEventListener("focus", () => showAt(index));
  });

  stage.addEventListener("mouseleave", hideOverlay);
  hideOverlay();
})();

// Donut tooltip (show only hovered item)
(function () {
  const legend = document.querySelector("[data-donut-legend]");
  const tooltip = document.querySelector("[data-donut-tooltip]");
  if (!legend || !tooltip) return;

  const items = Array.from(legend.querySelectorAll("li[data-donut-label]"));
  const clear = () => {
    items.forEach((it) => it.classList.remove("active"));
    tooltip.hidden = true;
  };

  items.forEach((item) => {
    item.addEventListener("mouseenter", () => {
      items.forEach((it) => it.classList.remove("active"));
      item.classList.add("active");
      const label = item.getAttribute("data-donut-label") || "";
      const value = item.getAttribute("data-donut-value") || "";
      const color = item.getAttribute("data-donut-color") || "#22e59e";
      tooltip.textContent = `${label} : ${value}%`;
      tooltip.style.color = color;
      tooltip.hidden = false;
    });
  });

  legend.addEventListener("mouseleave", clear);
  clear();
})();

window.openAIChat = window.openAIChat || function openAIChatFallback() {
  window.location.href = "/chatbot#message-section";
};
