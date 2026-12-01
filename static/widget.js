/* GadgetMY support chat widget.
 * Embed: <script src="https://YOUR-HOST/widget.js" defer></script>
 * Security: every piece of user/model text is rendered with textContent, never as HTML.
 */
(function () {
  "use strict";
  if (window.__gmyWidgetLoaded) return;
  window.__gmyWidgetLoaded = true;

  var script = document.currentScript;
  var BASE = script && script.src ? new URL(script.src).origin : window.location.origin;
  var STORE_KEY = "gmy_conversation_id";
  var conversationId = sessionStorage.getItem(STORE_KEY);

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function api(path, body) {
    return fetch(BASE + path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }).then(function (res) {
      return res.json().catch(function () { return {}; }).then(function (data) {
        return { status: res.status, ok: res.ok, data: data };
      });
    });
  }

  // ---- styles ----
  var css = document.createElement("link");
  css.rel = "stylesheet";
  css.href = BASE + "/static/widget.css";
  document.head.appendChild(css);

  // ---- layout ----
  var launcher = el("button", "gmyw-launcher", "Chat with us");
  launcher.type = "button";
  launcher.setAttribute("aria-label", "Open GadgetMY support chat");

  var panel = el("section", "gmyw-panel");
  panel.hidden = true;
  panel.setAttribute("aria-label", "GadgetMY support chat");

  var header = el("header", "gmyw-header");
  header.appendChild(el("strong", "", "GadgetMY Support"));
  header.appendChild(el("span", "gmyw-sub", "English · Bahasa Melayu · 中文"));
  var closeBtn = el("button", "gmyw-close", "×");
  closeBtn.type = "button";
  closeBtn.setAttribute("aria-label", "Close chat");
  header.appendChild(closeBtn);

  var log = el("div", "gmyw-log");
  log.setAttribute("role", "log");
  log.setAttribute("aria-live", "polite");

  var chips = el("div", "gmyw-chips");
  ["How long is shipping?", "Warranty policy", "Return policy", "Check my order"].forEach(function (q) {
    var chip = el("button", "gmyw-chip", q);
    chip.type = "button";
    chip.addEventListener("click", function () { send(q); });
    chips.appendChild(chip);
  });

  var form = el("form", "gmyw-form");
  var input = el("input", "gmyw-input");
  input.type = "text";
  input.maxLength = 1000;
  input.placeholder = "Type your question…";
  input.setAttribute("aria-label", "Your message");
  var sendBtn = el("button", "gmyw-send", "Send");
  sendBtn.type = "submit";
  form.appendChild(input);
  form.appendChild(sendBtn);

  var humanLink = el("button", "gmyw-human", "Talk to a human");
  humanLink.type = "button";

  panel.appendChild(header);
  panel.appendChild(log);
  panel.appendChild(chips);
  panel.appendChild(form);
  panel.appendChild(humanLink);
  document.body.appendChild(launcher);
  document.body.appendChild(panel);

  function scrollDown() { log.scrollTop = log.scrollHeight; }

  function addBubble(role, text) {
    var bubble = el("div", "gmyw-msg gmyw-" + role);
    bubble.appendChild(el("div", "gmyw-text", text));
    log.appendChild(bubble);
    scrollDown();
    return bubble;
  }

  function addFeedback(bubble, messageId) {
    var row = el("div", "gmyw-feedback");
    [["up", "👍", "Helpful"], ["down", "👎", "Not helpful"]].forEach(function (f) {
      var b = el("button", "gmyw-thumb", f[1]);
      b.type = "button";
      b.setAttribute("aria-label", f[2]);
      b.addEventListener("click", function () {
        api("/api/chat/" + conversationId + "/messages/" + messageId + "/feedback", { value: f[0] })
          .then(function (r) {
            if (!r.ok) return;
            row.textContent = "";
            row.appendChild(el("span", "gmyw-thanks", "Thanks for the feedback!"));
          });
      });
      row.appendChild(b);
    });
    bubble.appendChild(row);
  }

  function showHandoffForm() {
    if (!conversationId) {
      addBubble("system", "Send us a message first, then we can pass the conversation to our team.");
      return;
    }
    if (log.querySelector(".gmyw-handoff")) return;
    var box = el("form", "gmyw-handoff");
    box.appendChild(el("p", "", "Leave your email and our team will reply within 1 working day."));
    var email = el("input", "gmyw-input");
    email.type = "email";
    email.required = true;
    email.maxLength = 254;
    email.placeholder = "you@example.com";
    email.setAttribute("aria-label", "Your email");
    var note = el("input", "gmyw-input");
    note.type = "text";
    note.maxLength = 1000;
    note.placeholder = "Anything to add? (optional)";
    note.setAttribute("aria-label", "Note");
    var submit = el("button", "gmyw-send", "Send to a human");
    submit.type = "submit";
    box.appendChild(email);
    box.appendChild(note);
    box.appendChild(submit);
    box.addEventListener("submit", function (e) {
      e.preventDefault();
      submit.disabled = true;
      api("/api/chat/" + conversationId + "/handoff", { email: email.value, note: note.value })
        .then(function (r) {
          box.remove();
          if (r.status === 201) addBubble("system", "Done! Ticket #" + r.data.ticket_id + " created. Our team will email you.");
          else if (r.status === 409) addBubble("system", "Our team already has this conversation. We'll email you soon.");
          else if (r.status === 422) addBubble("system", "Please enter a valid email address.");
          else addBubble("system", "Sorry, something went wrong. Please try again.");
        })
        .catch(function () { submit.disabled = false; });
    });
    log.appendChild(box);
    scrollDown();
    email.focus();
  }

  var busy = false;
  function send(text) {
    text = (text || "").trim();
    if (!text || busy) return;
    busy = true;
    sendBtn.disabled = true;
    chips.hidden = true;
    addBubble("user", text);
    var typing = addBubble("bot", "…");
    var body = { message: text };
    if (conversationId) body.conversation_id = conversationId;
    api("/api/chat", body)
      .then(function (r) {
        typing.remove();
        if (r.status === 404) {
          // Conversation no longer exists on the server: start a new one.
          conversationId = null;
          sessionStorage.removeItem(STORE_KEY);
          addBubble("system", "Your previous chat has expired. Please send your message again.");
          return;
        }
        if (!r.ok) {
          var msg = r.status === 429 ? "You're sending messages too fast. Please wait a minute."
            : r.status === 422 ? "That message is too long (max 1000 characters)."
            : "Sorry, something went wrong. Please try again.";
          addBubble("system", msg);
          return;
        }
        conversationId = r.data.conversation_id;
        sessionStorage.setItem(STORE_KEY, conversationId);
        var bubble = addBubble("bot", r.data.reply);
        if (r.data.sources && r.data.sources.length) {
          bubble.appendChild(el("div", "gmyw-source", "Source: " + r.data.sources.join(", ")));
        }
        addFeedback(bubble, r.data.message_id);
        if (r.data.handoff_suggested) showHandoffForm();
      })
      .catch(function () {
        typing.remove();
        addBubble("system", "Network error. Please check your connection.");
      })
      .finally(function () {
        busy = false;
        sendBtn.disabled = false;
        input.focus();
      });
  }

  form.addEventListener("submit", function (e) {
    e.preventDefault();
    var text = input.value;
    input.value = "";
    send(text);
  });
  humanLink.addEventListener("click", showHandoffForm);
  launcher.addEventListener("click", function () {
    panel.hidden = false;
    launcher.hidden = true;
    if (!log.childNodes.length) {
      addBubble("bot", "Hi! I'm the GadgetMY assistant. Ask me about shipping, warranty, returns or your order. " +
        "Boleh tanya dalam Bahasa Melayu · 也可以用中文提问。");
    }
    input.focus();
  });
  closeBtn.addEventListener("click", function () {
    panel.hidden = true;
    launcher.hidden = false;
  });
})();
