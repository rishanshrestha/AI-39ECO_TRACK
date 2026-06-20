(function () {
  const sunIcon = '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><circle cx="12" cy="12" r="4"></circle><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41"></path></svg>';
  const moonIcon = '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M21 12.8A9 9 0 1111.2 3a7 7 0 009.8 9.8z"></path></svg>';

  const passwordInput = document.getElementById("password");
  const confirmInput = document.getElementById("confirm-password");
  const strengthLabel = document.getElementById("password-strength-label");
  const strengthFill = document.getElementById("password-strength-fill");
  const strengthTrack = document.getElementById("password-strength-track");
  const signupForm = document.getElementById("signup-form");
  const signupSubmit = document.getElementById("signup-submit");
  const googleBtn = document.querySelector(".auth-google-btn");
  const themeToggle = document.getElementById("theme-toggle");

  const renderThemeIcon = (theme) => (theme === "light" ? moonIcon : sunIcon);

  const applyTheme = (theme) => {
    document.documentElement.setAttribute("data-theme", theme);
    if (document.body) {
      document.body.classList.toggle("light-mode", theme === "light");
    }
    try {
      localStorage.setItem("theme", theme);
    } catch (error) {
      // no-op fallback for restricted storage environments
    }
    if (themeToggle) {
      themeToggle.innerHTML = renderThemeIcon(theme);
    }
  };

  const levels = [
    { label: "Weak", width: 33, className: "is-weak" },
    { label: "Good", width: 66, className: "is-good" },
    { label: "Strong", width: 100, className: "is-strong" },
  ];

  const clearStrengthClasses = () => {
    if (!strengthFill) return;
    strengthFill.classList.remove("is-weak", "is-fair", "is-good", "is-strong", "is-very-strong");
  };

  const ruleState = (password) => ({
    length: password.length >= 8,
    uppercase: /[A-Z]/.test(password),
    number: /\d/.test(password),
    special: /[^A-Za-z0-9]/.test(password),
  });

  const getLevelIndex = (password) => {
    if (!password) return 0;
    const passedRules = Object.values(ruleState(password)).filter(Boolean).length;
    if (passedRules <= 1) return 0;
    if (passedRules <= 3) return 1;
    return 2;
  };

  const updateStrength = () => {
    if (!passwordInput || !strengthFill || !strengthLabel || !strengthTrack) return;
    const passwordValue = passwordInput.value || "";
    if (!passwordValue) {
      clearStrengthClasses();
      strengthFill.style.width = "0%";
      strengthLabel.textContent = "";
      strengthTrack.setAttribute("aria-valuenow", "0");
      return;
    }

    const idx = getLevelIndex(passwordValue);
    const level = levels[idx];

    clearStrengthClasses();
    strengthFill.classList.add(level.className);
    strengthFill.style.width = `${level.width}%`;
    strengthLabel.textContent = level.label;
    strengthTrack.setAttribute("aria-valuenow", String(level.width));
  };

  const bindClientValidation = () => {
    if (!signupForm || !passwordInput || !confirmInput) return;
    signupForm.addEventListener("submit", (event) => {
      if (passwordInput.value !== confirmInput.value) {
        event.preventDefault();
        confirmInput.setCustomValidity("Passwords do not match.");
        confirmInput.reportValidity();
        return;
      }
      confirmInput.setCustomValidity("");
      if (signupSubmit) {
        signupSubmit.classList.add("is-loading");
        signupSubmit.disabled = true;
      }
    });
  };

  if (window.lucide) {
    window.lucide.createIcons();
  }

  if (themeToggle) {
    const initialTheme = (() => {
      try {
        return localStorage.getItem("theme") || document.documentElement.getAttribute("data-theme") || "dark";
      } catch (error) {
        return document.documentElement.getAttribute("data-theme") || "dark";
      }
    })();
    applyTheme(initialTheme);
    themeToggle.addEventListener("click", () => {
      const current = document.documentElement.getAttribute("data-theme") || "dark";
      applyTheme(current === "light" ? "dark" : "light");
    });
  }

  if (passwordInput) {
    passwordInput.addEventListener("input", updateStrength);
    updateStrength();
  }

  if (confirmInput) {
    confirmInput.addEventListener("input", () => {
      if (confirmInput.value === passwordInput.value) {
        confirmInput.setCustomValidity("");
      }
    });
  }

  if (googleBtn) {
    googleBtn.addEventListener("click", () => {
      window.location.href = "/login/google";
    });
  }

  bindClientValidation();
})();
