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

  const quickReplies = [
    "What's my biggest emission source?",
    "How do I reduce my transport CO2?",
    "Am I above the global average?",
  ];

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
      avatar.textContent = "ME";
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
