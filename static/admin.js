/* GadgetMY admin panel. All text is rendered with textContent / DOM APIs, never as HTML. */
(function () {
  "use strict";

  var $ = function (id) { return document.getElementById(id); };
  var main = $("main");

  // h("div", {className: "x", onclick: fn}, "text", childNode, ...)
  function h(tag, props) {
    var node = document.createElement(tag);
    Object.keys(props || {}).forEach(function (k) { node[k] = props[k]; });
    for (var i = 2; i < arguments.length; i++) {
      var c = arguments[i];
      if (c === null || c === undefined || c === false) continue;
      node.appendChild(typeof c === "string" || typeof c === "number" ? document.createTextNode(String(c)) : c);
    }
    return node;
  }

  function clear(node) { while (node.firstChild) node.removeChild(node.firstChild); }

  function fmtDate(iso) {
    if (!iso) return "";
    return new Date(iso + "Z").toLocaleString("en-MY", { dateStyle: "medium", timeStyle: "short" });
  }

  function api(method, path, body) {
    var opts = { method: method, headers: {}, credentials: "same-origin" };
    if (body !== undefined) {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
    return fetch(path, opts).then(function (res) {
      if (res.status === 401 && path !== "/api/admin/login") {
        showLogin();
        throw new Error("unauthorized");
      }
      if (res.status === 204) return { status: 204, ok: true, data: null };
      return res.json().catch(function () { return {}; }).then(function (data) {
        return { status: res.status, ok: res.ok, data: data };
      });
    });
  }

  function errorText(r) {
    var d = r.data && r.data.detail;
    if (typeof d === "string") return d;
    if (Array.isArray(d) && d.length) return d.map(function (e) { return (e.loc || []).slice(-1)[0] + ": " + e.msg; }).join("; ");
    return "Request failed (" + r.status + ")";
  }

  // ---------- auth ----------
  function showLogin() {
    $("app-view").hidden = true;
    $("login-view").hidden = false;
    $("login-email").focus();
  }

  function showApp(email) {
    $("login-view").hidden = true;
    $("app-view").hidden = false;
    $("who").textContent = email;
    openTab("dashboard");
  }

  $("login-form").addEventListener("submit", function (e) {
    e.preventDefault();
    $("login-error").textContent = "";
    api("POST", "/api/admin/login", { email: $("login-email").value, password: $("login-password").value })
      .then(function (r) {
        $("login-password").value = "";
        if (r.ok) return showApp(r.data.email);
        $("login-error").textContent = r.status === 429 ? "Too many attempts. Wait a minute." : "Invalid email or password.";
      });
  });

  $("logout").addEventListener("click", function () {
    api("POST", "/api/admin/logout").then(showLogin);
  });

  // ---------- tabs ----------
  var TABS = { dashboard: renderDashboard, articles: renderArticles, conversations: renderConversations, tickets: renderTickets };

  function openTab(name) {
    Array.prototype.forEach.call(document.querySelectorAll("#tabs button"), function (b) {
      b.classList.toggle("active", b.dataset.tab === name);
    });
    clear(main);
    main.appendChild(h("p", { className: "muted" }, "Loading…"));
    TABS[name]().catch(function (err) { if (err.message !== "unauthorized") console.error(err); });
  }

  Array.prototype.forEach.call(document.querySelectorAll("#tabs button"), function (b) {
    b.addEventListener("click", function () { openTab(b.dataset.tab); });
  });

  // ---------- dashboard ----------
  function stat(num, label) {
    return h("div", { className: "card stat" }, h("div", { className: "num" }, num), h("div", { className: "lbl" }, label));
  }

  function renderDashboard() {
    return api("GET", "/api/admin/dashboard").then(function (r) {
      var d = r.data;
      clear(main);
      main.appendChild(h("div", { className: "stats" },
        stat(d.conversations_today, "Conversations today"),
        stat(Math.round(d.handoff_rate * 100) + "%", "Handoff rate today"),
        stat(d.open_tickets, "Open tickets"),
        stat("👍 " + d.feedback_7d.up + "  👎 " + d.feedback_7d.down, "Feedback (7 days)")
      ));
      var list = h("ul", { className: "top-list" });
      d.top_questions.forEach(function (q) { list.appendChild(h("li", {}, q.title + " — " + q.count)); });
      if (!d.top_questions.length) list.appendChild(h("li", { className: "muted" }, "No questions yet."));
      main.appendChild(h("div", { className: "card" },
        h("h3", {}, "Top questions (by KB article, 7 days)"), list,
        h("p", { className: "muted" }, "Unanswered (no KB match, handoff suggested): " + d.unanswered_7d)));
    });
  }

  // ---------- knowledge base ----------
  function renderArticles() {
    return api("GET", "/api/admin/articles").then(function (r) {
      clear(main);
      main.appendChild(h("div", { className: "toolbar" }, h("h2", {}, "Knowledge base"),
        h("button", { type: "button", onclick: function () { editArticle(null); } }, "New article")));
      var tbody = h("tbody");
      r.data.forEach(function (a) {
        tbody.appendChild(h("tr", { className: "click", onclick: function () { editArticle(a); } },
          h("td", {}, a.title),
          h("td", {}, h("span", { className: "badge " + (a.published ? "no" : "yes") }, a.published ? "published" : "draft")),
          h("td", { className: "muted" }, fmtDate(a.updated_at))));
      });
      main.appendChild(h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "Title"), h("th", {}, "Status"), h("th", {}, "Updated"))), tbody));
    });
  }

  function editArticle(a) {
    clear(main);
    var title = h("input", { value: a ? a.title : "", maxLength: 200, required: true });
    var keywords = h("input", { value: a ? a.keywords : "", maxLength: 1000 });
    var content = h("textarea", { value: a ? a.content : "", maxLength: 10000, required: true });
    var published = h("input", { type: "checkbox", checked: a ? a.published : true });
    published.style.width = "auto";
    var error = h("p", { className: "error", role: "alert" });
    var form = h("form", { className: "card" },
      h("h2", {}, a ? "Edit article" : "New article"),
      h("label", {}, "Title", title),
      h("label", {}, "Keywords (space-separated, any language — helps the bot find this article)", keywords),
      h("label", {}, "Content (the bot answers only from this text)", content),
      h("label", {}, published, " Published"),
      h("div", { className: "row" },
        h("button", { type: "submit" }, "Save"),
        h("button", { type: "button", className: "secondary", onclick: function () { openTab("articles"); } }, "Cancel"),
        a ? h("button", { type: "button", className: "danger", onclick: function () {
          if (!window.confirm("Delete \"" + a.title + "\"?")) return;
          api("DELETE", "/api/admin/articles/" + a.id).then(function () { openTab("articles"); });
        } }, "Delete") : null),
      error);
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var body = { title: title.value, keywords: keywords.value, content: content.value, published: published.checked };
      api(a ? "PUT" : "POST", "/api/admin/articles" + (a ? "/" + a.id : ""), body).then(function (r) {
        if (r.ok) return openTab("articles");
        error.textContent = r.status === 409 ? "An article with this title already exists." : errorText(r);
      });
    });
    main.appendChild(form);
    title.focus();
  }

  // ---------- conversations ----------
  function renderConversations() {
    return api("GET", "/api/admin/conversations").then(function (r) {
      clear(main);
      main.appendChild(h("div", { className: "toolbar" }, h("h2", {}, "Conversations (latest 50)")));
      var tbody = h("tbody");
      r.data.forEach(function (c) {
        tbody.appendChild(h("tr", { className: "click", onclick: function () { showConversation(c.id); } },
          h("td", { className: "muted" }, fmtDate(c.created_at)),
          h("td", {}, c.first_message),
          h("td", {}, c.language),
          h("td", {}, c.message_count),
          h("td", {}, c.handoff_suggested ? h("span", { className: "badge yes" }, "handoff") : "")));
      });
      if (!r.data.length) tbody.appendChild(h("tr", {}, h("td", { colSpan: 5, className: "muted" }, "No conversations yet.")));
      main.appendChild(h("table", {}, h("thead", {}, h("tr", {},
        h("th", {}, "Started"), h("th", {}, "First message"), h("th", {}, "Lang"), h("th", {}, "Msgs"), h("th", {}, ""))), tbody));
    });
  }

  function showConversation(id) {
    return api("GET", "/api/admin/conversations/" + encodeURIComponent(id)).then(function (r) {
      clear(main);
      var c = r.data;
      main.appendChild(h("div", { className: "toolbar" },
        h("h2", {}, "Conversation " + c.id.slice(0, 8)),
        h("button", { type: "button", className: "secondary", onclick: function () { openTab("conversations"); } }, "Back")));
      var msgs = h("div", { className: "msgs card" });
      c.messages.forEach(function (m) {
        var meta = [m.role === "user" ? "Customer" : "Bot", fmtDate(m.created_at)];
        if (m.feedback) meta.push(m.feedback === "up" ? "👍" : "👎");
        if (m.handoff_suggested) meta.push("handoff suggested");
        msgs.appendChild(h("div", { className: "msg " + m.role }, m.content, h("div", { className: "meta" }, meta.join(" · "))));
      });
      main.appendChild(msgs);
      c.tickets.forEach(function (t) {
        main.appendChild(h("p", {}, "Ticket #" + t.id + " (" + t.status + ") — " + t.email + (t.note ? " — " + t.note : "")));
      });
    });
  }

  // ---------- tickets ----------
  var ticketFilter = "open";

  function renderTickets() {
    return api("GET", "/api/admin/tickets?status=" + ticketFilter).then(function (r) {
      clear(main);
      var select = h("select", { onchange: function () { ticketFilter = select.value; openTab("tickets"); } },
        h("option", { value: "open" }, "Open"), h("option", { value: "closed" }, "Closed"), h("option", { value: "all" }, "All"));
      select.value = ticketFilter;
      main.appendChild(h("div", { className: "toolbar" }, h("h2", {}, "Handoff tickets"), select));
      var tbody = h("tbody");
      r.data.forEach(function (t) {
        var closeBtn = t.status === "open" ? h("button", { type: "button", onclick: function () {
          closeBtn.disabled = true;
          api("POST", "/api/admin/tickets/" + t.id + "/close").then(function () { openTab("tickets"); });
        } }, "Close") : null;
        tbody.appendChild(h("tr", {},
          h("td", {}, "#" + t.id),
          h("td", { className: "muted" }, fmtDate(t.created_at)),
          h("td", {}, t.email),
          h("td", {}, t.note),
          h("td", {}, h("span", { className: "badge " + t.status }, t.status)),
          h("td", {}, h("div", { className: "row" },
            h("button", { type: "button", className: "secondary", onclick: function () { showConversation(t.conversation_id); } }, "View chat"),
            closeBtn))));
      });
      if (!r.data.length) tbody.appendChild(h("tr", {}, h("td", { colSpan: 6, className: "muted" }, "No tickets.")));
      main.appendChild(h("table", {}, h("thead", {}, h("tr", {},
        h("th", {}, "ID"), h("th", {}, "Created"), h("th", {}, "Customer"), h("th", {}, "Note"), h("th", {}, "Status"), h("th", {}, ""))), tbody));
    });
  }

  // ---------- start ----------
  api("GET", "/api/admin/me").then(function (r) { showApp(r.data.email); }).catch(function () {});
})();
