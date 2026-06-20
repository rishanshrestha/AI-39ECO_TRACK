(function () {
  const sunIcon = '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><circle cx="12" cy="12" r="4"></circle><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41"></path></svg>';
  const moonIcon = '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M21 12.8A9 9 0 1111.2 3a7 7 0 009.8 9.8z"></path></svg>';

  const renderThemeIcon = (theme) => (theme === "light" ? moonIcon : sunIcon);

  const applyTheme = (theme) => {
    document.documentElement.setAttribute("data-theme", theme);
    if (document.body) {
      document.body.classList.toggle("light-mode", theme === "light");
    }
    localStorage.setItem("theme", theme);
    const toggle = document.getElementById("theme-toggle");
    if (toggle) toggle.innerHTML = renderThemeIcon(theme);
  };

  const toggleTheme = () => {
    const current = document.documentElement.getAttribute("data-theme") || "dark";
    const next = current === "light" ? "dark" : "light";
    applyTheme(next);
  };

  window.toggleTheme = toggleTheme;

  const textOf = (el) => (el && el.textContent ? el.textContent.trim().toLowerCase() : "");

  const removeSocialAuthBlocks = () => {
    const selectors = [
      ".social-auth",
      ".social-login",
      ".oauth-buttons",
      ".oauth-section",
      ".auth-social",
      ".social-divider",
      ".divider-or",
      ".social-btn",
      ".oauth-btn",
      ".google-btn",
      ".microsoft-btn",
    ];

    selectors.forEach((sel) => {
      document.querySelectorAll(sel).forEach((el) => {
        const txt = textOf(el);
        if (
          txt.includes("continue with") ||
          txt.includes("google") ||
          txt.includes("microsoft") ||
          txt.includes("or continue with")
        ) {
          el.remove();
        }
      });
    });

    document.querySelectorAll("a,button,div,p,span").forEach((el) => {
      const txt = textOf(el);
      if (
        txt === "continue with microsoft" ||
        txt === "continue with google" ||
        txt === "or continue with"
      ) {
        const block =
          el.closest("a,button,.btn,.social-btn,.oauth-btn,.auth-row,.auth-footer,.divider,.separator") || el;
        block.remove();
      }
    });
  };

  const resolveToggleTarget = (toggle) => {
    const explicit = toggle.getAttribute("data-toggle-password")
      || toggle.getAttribute("data-target")
      || toggle.getAttribute("aria-controls");
    if (explicit) {
      const el = document.getElementById(explicit);
      if (el) return el;
    }

    const wrap = toggle.closest(".auth-input-wrap,.input-group,.password-field,.field,.form-group");
    if (!wrap) return null;
    return wrap.querySelector("input[type='password'],input[type='text']");
  };

  const bindToggle = (toggle) => {
    if (!toggle || toggle.dataset.boundPasswordToggle === "1") return;
    toggle.dataset.boundPasswordToggle = "1";

    toggle.addEventListener("click", (event) => {
      event.preventDefault();
      const input = resolveToggleTarget(toggle);
      if (!input) return;
      const reveal = input.type === "password";
      input.type = reveal ? "text" : "password";
      toggle.classList.toggle("is-revealed", reveal);
      toggle.setAttribute("aria-pressed", reveal ? "true" : "false");
      toggle.setAttribute("aria-label", reveal ? "Hide password" : "Show password");

      const t = (toggle.textContent || "").trim().toLowerCase();
      if (t === "show" || t === "hide") {
        toggle.textContent = reveal ? "Hide" : "Show";
      }

      const icon = toggle.querySelector("i,svg,span");
      if (icon) {
        icon.classList.toggle("is-visible", reveal);
      }
    });
  };

  const bindPasswordToggles = () => {
    const selectors = [
      "#password-toggle",
      "[data-toggle-password]",
      ".password-toggle",
      ".toggle-password",
      "[data-password-toggle]",
      ".show-password",
      ".hide-password",
      "[aria-label='Show password']",
      "[aria-label='Hide password']",
    ];
    document.querySelectorAll(selectors.join(",")).forEach(bindToggle);
  };

  document.addEventListener("DOMContentLoaded", () => {
    const saved = localStorage.getItem("theme") || "dark";
    applyTheme(saved);

    const themeToggle = document.getElementById("theme-toggle");
    if (themeToggle) {
      themeToggle.addEventListener("click", toggleTheme);
    }

    bindPasswordToggles();
  });
})();
