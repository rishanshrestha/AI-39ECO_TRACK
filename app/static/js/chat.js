(() => {
  const chatWindow = document.getElementById("chat-window");
  const chatFab = document.getElementById("chat-fab");
  const chatClose = document.getElementById("chat-close");
  const chatMessages = document.getElementById("chat-messages");
  const chatInput = document.getElementById("chat-input");
  const chatSend = document.getElementById("chat-send");
  const quickActionRow = document.querySelector("[data-quick-actions]");
  const suggestionsContainer = document.querySelector("[data-suggestions]");
  const dateLabel = document.getElementById("chat-date");
  const isNewLayout = Boolean(document.querySelector(".eco-chatbot"));

  if (!chatMessages || !chatInput || !chatSend) {
    return;
  }

  const isWidgetMode = Boolean(chatWindow && chatFab);

  const conversationHistory = [];
  let typingIndicator = null;
  let isStreaming = false;

  const getThemePreference = () => {
    const themeValues = [];
    const root = document.documentElement;
    const body = document.body;

    if (root?.dataset?.theme) themeValues.push(String(root.dataset.theme));
    if (body?.dataset?.theme) themeValues.push(String(body.dataset.theme));
    if (root?.dataset?.bsTheme) themeValues.push(String(root.dataset.bsTheme));
    if (body?.dataset?.bsTheme) themeValues.push(String(body.dataset.bsTheme));

    const classNames = [
      ...(root?.classList ? Array.from(root.classList) : []),
      ...(body?.classList ? Array.from(body.classList) : []),
    ].map((value) => String(value).toLowerCase());

    themeValues.push(...classNames);

    try {
      const storedTheme =
        window.localStorage.getItem("theme") ||
        window.localStorage.getItem("color-theme") ||
        window.localStorage.getItem("site-theme") ||
        window.localStorage.getItem("bs-theme");
      if (storedTheme) themeValues.push(String(storedTheme));
    } catch (error) {
      // Ignore storage access failures and fall back to DOM/media queries.
    }

    if (themeValues.some((value) => /(?:^|[-_])dark(?:$|[-_])/.test(value) || value === "dark")) {
      return "dark";
    }
    if (themeValues.some((value) => /(?:^|[-_])light(?:$|[-_])/.test(value) || value === "light")) {
      return "light";
    }

    return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  };

  const quickReplies = [
    "What's my biggest emission source?",
    "How do I reduce my transport CO2?",
    "Am I above the global average?",
  ];

  const getUserDisplayName = () => {
    const selectors = [
      "[data-user-name]",
      "[data-username]",
      "[data-display-name]",
      ".user-name",
      ".profile-name",
      ".account-name",
      ".sidebar .name",
      ".navbar .name",
      ".header .name",
      ".user-info .name",
      ".profile strong",
      ".user strong",
    ];

    for (const selector of selectors) {
      const node = document.querySelector(selector);
      const value =
        node?.getAttribute("data-user-name") ||
        node?.getAttribute("data-username") ||
        node?.getAttribute("data-display-name") ||
        node?.textContent ||
        "";
      const cleaned = String(value).replace(/\s+/g, " ").trim();
      if (cleaned && cleaned.length <= 40 && /[A-Za-z]/.test(cleaned)) {
        return cleaned;
      }
    }

    const stopwords = /^(ecoTrack|ecotrack|chat|summary|actions|footprint|today|month|dashboard|overview|transport|electricity|food|goals?|alerts?|reports?)$/i;
    for (const node of document.querySelectorAll("body *")) {
      const cleaned = String(node.textContent || "").replace(/\s+/g, " ").trim();
      if (
        cleaned &&
        cleaned.length <= 40 &&
        /^[A-Z][a-z]+(?:\s+[A-Z][a-z]+)+$/.test(cleaned) &&
        !stopwords.test(cleaned)
      ) {
        return cleaned;
      }
    }

    const headings = document.querySelectorAll(".eco-chatbot h1, .eco-chatbot h2, .eco-chatbot h3, .eco-chatbot [class*='title']");
    for (const node of headings) {
      const cleaned = String(node.textContent || "").replace(/\s+/g, " ").trim();
      if (
        cleaned &&
        cleaned.length <= 40 &&
        /[A-Za-z]/.test(cleaned) &&
        !/ecotrack|chat|summary|actions|footprint|today|month/i.test(cleaned)
      ) {
        return cleaned;
      }
    }

    return "";
  };

  const getUserInitials = () => {
    const rawName = getUserDisplayName();
    const parts = rawName.split(/\s+/).filter(Boolean);
    if (parts.length === 0) return "ME";
    if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
    return `${parts[0][0] || ""}${parts[1][0] || ""}`.toUpperCase();
  };

  const injectLightModeStyles = () => {
    if (!isNewLayout || getThemePreference() !== "light") return;
    if (document.getElementById("eco-chatbot-light-theme")) return;

    const style = document.createElement("style");
    style.id = "eco-chatbot-light-theme";
    style.textContent = `
      html,
      body,
      .eco-chatbot,
      .eco-chatbot * {
        color-scheme: light;
      }
      html,
      body,
      .eco-chatbot {
        background: linear-gradient(180deg, #f8fbfa 0%, #eef5f1 100%) !important;
        color: #163028;
      }
      .eco-chatbot .eco-shell,
      .eco-chatbot .eco-layout,
      .eco-chatbot .eco-grid,
      .eco-chatbot .eco-content,
      .eco-chatbot .eco-sidebar,
      .eco-chatbot .eco-main,
      .eco-chatbot .eco-chat-panel,
      .eco-chatbot .eco-card,
      .eco-chatbot .eco-summary-card,
      .eco-chatbot .chat-window,
      .eco-chatbot .chat-panel,
      .eco-chatbot .chatbot-shell,
      .eco-chatbot .chatbot-panel,
      .eco-chatbot .chatbot-content,
      .eco-chatbot .chatbot-card,
      .eco-chatbot .chatbot-surface,
      .eco-chatbot .chatbot-sheet,
      .eco-chatbot main > *,
      .eco-chatbot .eco-main > *,
      .eco-chatbot .eco-content > *,
      .eco-chatbot .eco-layout > *,
      .eco-chatbot [class*="card"],
      .eco-chatbot [class*="panel"],
      .eco-chatbot [class*="sheet"],
      .eco-chatbot [class*="surface"],
      .eco-chatbot main,
      .eco-chatbot aside,
      .eco-chatbot section,
      .eco-chatbot .eco-shell,
      .eco-chatbot .eco-sidebar,
      .eco-chatbot .eco-main,
      .eco-chatbot .eco-chat-panel {
        background: rgba(255, 255, 255, 0.92) !important;
        color: #163028 !important;
        border-color: rgba(20, 54, 46, 0.12) !important;
        box-shadow: 0 18px 45px rgba(12, 43, 36, 0.08) !important;
        backdrop-filter: blur(16px);
      }
      .eco-chatbot .eco-content,
      .eco-chatbot .eco-grid,
      .eco-chatbot .eco-layout {
        background: transparent !important;
      }
      .eco-chatbot .eco-shell {
        border: 1px solid rgba(20, 54, 46, 0.08);
      }
      .eco-chatbot,
      .eco-chatbot body,
      .eco-chatbot .eco-app,
      .eco-chatbot .eco-page,
      .eco-chatbot .eco-dashboard,
      .eco-chatbot .eco-content,
      .eco-chatbot .eco-workspace {
        background-color: #eef5f1 !important;
      }
      .eco-chatbot .eco-sidebar,
      .eco-chatbot .eco-main,
      .eco-chatbot .eco-chat-panel {
        background-image: linear-gradient(180deg, rgba(255,255,255,0.95), rgba(248,252,250,0.94)) !important;
      }
      .eco-chatbot .eco-sidebar * ,
      .eco-chatbot .eco-main * ,
      .eco-chatbot .eco-chat-panel * {
        color: inherit;
      }
      .eco-chatbot h1,
      .eco-chatbot h2,
      .eco-chatbot h3,
      .eco-chatbot h4,
      .eco-chatbot p,
      .eco-chatbot span,
      .eco-chatbot li,
      .eco-chatbot label {
        color: inherit;
      }
      .eco-chatbot .eco-bubble {
        background: linear-gradient(180deg, rgba(255, 255, 255, 0.99), rgba(243, 250, 247, 0.98)) !important;
        color: #18312a !important;
        border: 1px solid rgba(20, 54, 46, 0.08);
        box-shadow: 0 10px 24px rgba(12, 43, 36, 0.05);
      }
      .eco-chatbot .eco-message.user .eco-bubble {
        background: linear-gradient(135deg, rgba(214, 244, 237, 0.99), rgba(194, 234, 225, 0.99)) !important;
        color: #103229 !important;
      }
      .eco-chatbot .eco-avatar {
        color: #f7fffb !important;
        border: 1px solid rgba(255, 255, 255, 0.18);
      }
      .eco-chatbot .eco-avatar.user {
        background: linear-gradient(135deg, #237865, #49b79c) !important;
      }
      .eco-chatbot .eco-avatar.bot {
        background: linear-gradient(135deg, #24463d, #2b5a4d) !important;
      }
      .eco-chatbot .eco-chip,
      .eco-chatbot .chat-chip,
      .eco-chatbot [data-prompt],
      .eco-chatbot button:not(.eco-avatar):not(.chat-send):not(.chat-close) {
        border-color: rgba(20, 54, 46, 0.12) !important;
      }
      .eco-chatbot .eco-chip,
      .eco-chatbot .chat-chip,
      .eco-chatbot [data-prompt] {
        background: rgba(255, 255, 255, 0.94) !important;
        color: #163028 !important;
        box-shadow: 0 8px 18px rgba(12, 43, 36, 0.05);
      }
      .eco-chatbot input,
      .eco-chatbot textarea {
        background: rgba(255, 255, 255, 0.96) !important;
        color: #163028 !important;
        border-color: rgba(20, 54, 46, 0.16) !important;
      }
      .eco-chatbot .eco-timestamp {
        color: rgba(22, 48, 40, 0.62) !important;
      }
      .eco-chatbot .eco-suggestions,
      .eco-chatbot .chat-quick-replies {
        gap: 0.65rem;
      }
      .eco-chatbot .eco-message {
        align-items: flex-start;
      }
    `;
    document.head.appendChild(style);
  };

  injectLightModeStyles();

  const scrollToBottom = () => {
    chatMessages.scrollTop = chatMessages.scrollHeight;
  };

  const formatTime = () => {
    const now = new Date();
    return now.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  };

  const formatDateLabel = () => {
    if (!dateLabel) return;
    const now = new Date();
    const label = now.toLocaleDateString([], { month: "short", day: "numeric" });
    dateLabel.textContent = `Today · ${label}`;
  };

  const toggleChat = () => {
    if (!isWidgetMode) return;
    const isOpen = chatWindow.classList.toggle("open");
    chatWindow.setAttribute("aria-hidden", (!isOpen).toString());
    if (isOpen) {
      chatInput.focus();
      injectQuickReplies();
      scrollToBottom();
    }
  };

  const injectQuickReplies = () => {
    if (conversationHistory.length > 0) return;
    if (chatMessages.querySelector(".chat-quick-replies")) return;

    const wrapper = document.createElement("div");
    wrapper.className = "chat-quick-replies";
    quickReplies.forEach((text) => {
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = "chat-chip";
      chip.textContent = text;
      chip.addEventListener("click", () => sendMessage(text));
      wrapper.appendChild(chip);
    });
    chatMessages.appendChild(wrapper);
  };

  const botIconSvg = "<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\" aria-hidden=\"true\"><path d=\"M12 3c2.8 2 4.7 5 4.7 8.4 0 4.6-3.5 7.6-7.7 7.6-2.7 0-4.9-1-6-2.8 2.3-.2 4.5-1.4 5.7-3.2 1.4-2.2 1.2-5 .3-7.5 1.2-.6 2.2-1.4 3-2.5z\"/></svg>";

  const createBubble = (role, text = "") => {
    if (!isNewLayout) {
      const bubble = document.createElement("div");
      bubble.className = `chat-bubble ${role}`;
      bubble.textContent = text;
      chatMessages.appendChild(bubble);
      scrollToBottom();
      return bubble;
    }

    const roleClass = role === "assistant" ? "bot" : "user";
    const message = document.createElement("div");
    message.className = `eco-message ${roleClass}`;

    const avatar = document.createElement("div");
    avatar.className = `eco-avatar ${roleClass}`;
    if (role === "assistant") {
      avatar.innerHTML = botIconSvg;
    } else {
      avatar.textContent = getUserInitials();
      avatar.title = getUserDisplayName() || "You";
    }

    const contentWrap = document.createElement("div");
    const bubble = document.createElement("div");
    bubble.className = "eco-bubble";
    bubble.textContent = text;
    const timestamp = document.createElement("div");
    timestamp.className = "eco-timestamp";
    timestamp.textContent = formatTime();

    contentWrap.appendChild(bubble);
    contentWrap.appendChild(timestamp);

    message.appendChild(avatar);
    message.appendChild(contentWrap);
    chatMessages.appendChild(message);
    scrollToBottom();
    return bubble;
  };

  const showTypingIndicator = () => {
    if (typingIndicator) return;
    if (isNewLayout) {
      typingIndicator = document.createElement("div");
      typingIndicator.className = "eco-message bot";
      const avatar = document.createElement("div");
      avatar.className = "eco-avatar";
      avatar.innerHTML = botIconSvg;
      const wrap = document.createElement("div");
      const bubble = document.createElement("div");
      bubble.className = "eco-bubble";
      bubble.innerHTML = "<span class=\"eco-typing\"><span></span><span></span><span></span></span>";
      wrap.appendChild(bubble);
      typingIndicator.appendChild(avatar);
      typingIndicator.appendChild(wrap);
    } else {
      typingIndicator = document.createElement("div");
      typingIndicator.className = "chat-typing";
      typingIndicator.innerHTML = "<span></span><span></span><span></span>";
    }
    chatMessages.appendChild(typingIndicator);
    scrollToBottom();
  };

  const hideTypingIndicator = () => {
    if (!typingIndicator) return;
    typingIndicator.remove();
    typingIndicator = null;
  };

  const queueTypewriter = (target, text, onDone) => {
    let index = 0;
    const step = () => {
      if (index >= text.length) {
        if (onDone) onDone();
        return;
      }
      target.textContent += text[index];
      index += 1;
      scrollToBottom();
      setTimeout(step, 18);
    };
    step();
  };

  const streamChat = async (onToken, onDone) => {
    const payload = {
      messages: conversationHistory.slice(-12),
    };

    const response = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });

    if (!response.ok || !response.body) {
      throw new Error("Chat request failed");
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buffer = "";

    const parseLine = (line, onToken, onDone) => {
      if (!line.startsWith("data:")) return;
      const data = line.replace(/^data:\s*/, "");
      if (data === "[DONE]") {
        onDone();
        return;
      }
      try {
        const payload = JSON.parse(data);
        if (payload.token) onToken(payload.token);
      } catch (err) {
        return;
      }
    };

    return new Promise((resolve, reject) => {
      let doneSignaled = false;
      const safeDone = () => {
        if (doneSignaled) return;
        doneSignaled = true;
        onDone();
      };
      const read = () => {
        reader.read().then(({ done, value }) => {
          if (done) {
            safeDone();
            resolve();
            return;
          }
          buffer += decoder.decode(value, { stream: true });
          const parts = buffer.split("\n\n");
          buffer = parts.pop() || "";
          parts.forEach((part) => {
            const lines = part.split("\n");
            lines.forEach((line) => parseLine(line.trim(), onToken, safeDone));
          });
          read();
        }).catch(reject);
      };
      read();
    });
  };

  const tokenQueue = [];
  const startTypingLoop = (bubble, doneRef, onComplete) => {
    if (bubble.dataset.typing === "true") return;
    bubble.dataset.typing = "true";

    const pump = () => {
      if (tokenQueue.length === 0) {
        bubble.dataset.typing = "false";
        if (doneRef.done) onComplete();
        return;
      }
      const token = tokenQueue.shift();
      queueTypewriter(bubble, token, () => {
        if (tokenQueue.length === 0 && doneRef.done) {
          bubble.dataset.typing = "false";
          onComplete();
          return;
        }
        pump();
      });
    };

    pump();
  };

  const removeSuggestions = () => {
    if (!isNewLayout) return;
    const existing = chatMessages.querySelectorAll(".eco-suggestions");
    existing.forEach((node) => node.remove());
  };

  const appendSuggestions = (items) => {
    if (!isNewLayout || !items.length) return;
    const wrapper = document.createElement("div");
    wrapper.className = "eco-suggestions";
    items.forEach((text) => {
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = "eco-chip";
      chip.textContent = text;
      chip.addEventListener("click", () => sendMessage(text));
      wrapper.appendChild(chip);
    });
    chatMessages.appendChild(wrapper);
    scrollToBottom();
  };

  const sendMessage = async (presetText) => {
    if (isStreaming) return;
    const text = (presetText ?? chatInput.value).trim();
    if (!text) return;

    const quickReplyWrapper = chatMessages.querySelector(".chat-quick-replies");
    if (quickReplyWrapper) quickReplyWrapper.remove();
    removeSuggestions();

    createBubble("user", text);
    conversationHistory.push({ role: "user", content: text });
    chatInput.value = "";
    resizeInput();

    tokenQueue.length = 0;
    showTypingIndicator();
    isStreaming = true;

    const assistantBubble = createBubble("assistant", "");
    try {
      const doneRef = { done: false };
      let finished = false;
      const finalize = () => {
        if (finished) return;
        finished = true;
        const fullText = assistantBubble.textContent || "";
        if (fullText.trim()) {
          conversationHistory.push({ role: "assistant", content: fullText.trim() });
        }
        isStreaming = false;
        appendSuggestions(quickReplies);
      };
      const onToken = (token) => {
        tokenQueue.push(token);
        startTypingLoop(assistantBubble, doneRef, finalize);
      };
      const onDone = () => {
        doneRef.done = true;
        hideTypingIndicator();
        startTypingLoop(assistantBubble, doneRef, finalize);
      };

      await streamChat(onToken, onDone);
    } catch (error) {
      hideTypingIndicator();
      assistantBubble.textContent = "Sorry, I couldn't reach EcoBot right now.";
      conversationHistory.push({ role: "assistant", content: assistantBubble.textContent });
      isStreaming = false;
    }
  };

  const resizeInput = () => {
    if (!chatInput || chatInput.tagName !== "TEXTAREA") return;
    chatInput.style.height = "auto";
    const next = Math.min(chatInput.scrollHeight, 96);
    chatInput.style.height = `${Math.max(next, 38)}px`;
  };

  const attachSuggestionHandlers = () => {
    if (!suggestionsContainer) return;
    const chips = suggestionsContainer.querySelectorAll(".eco-chip");
    chips.forEach((chip) => {
      chip.addEventListener("click", () => sendMessage(chip.textContent));
    });
  };

  if (isWidgetMode) {
    chatFab.addEventListener("click", toggleChat);
    if (chatClose) chatClose.addEventListener("click", toggleChat);
  } else {
    injectQuickReplies();
  }

  if (quickActionRow) {
    quickActionRow.querySelectorAll("[data-prompt]").forEach((btn) => {
      btn.addEventListener("click", () => {
        chatInput.value = btn.getAttribute("data-prompt") || "";
        resizeInput();
        chatInput.focus();
      });
    });
  }

  if (chatInput && chatInput.tagName === "TEXTAREA") {
    chatInput.addEventListener("input", resizeInput);
    resizeInput();
  }

  formatDateLabel();
  attachSuggestionHandlers();

  chatSend.addEventListener("click", () => sendMessage());
  chatInput.addEventListener("keydown", (event) => {
    const isEnter = event.key === "Enter";
    if (!isEnter) return;
    if (chatInput.tagName === "TEXTAREA") {
      if (event.shiftKey) return;
      event.preventDefault();
      sendMessage();
      return;
    }
    event.preventDefault();
    sendMessage();
  });

  window.toggleChat = toggleChat;
  window.sendMessage = sendMessage;
})();
