/* Checked chat about a run's design (run page). Answers come from /api/runs/<id>/chat: every number in an answer has
   been checked against the run's GA output by the server; a failed answer is replaced by a safe reply.
   <div id="chatbot" data-run="12" data-csrf="..." data-models='{"M1":{"id":..},..}' data-default="M2"></div> */
(function () {
  "use strict";
  const host = document.getElementById("chatbot");
  if (!host) return;
  const RUN = host.dataset.run, CSRF = host.dataset.csrf, MODELS = JSON.parse(host.dataset.models || "{}");
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const SUGGEST = ["What does this design cost?", "Does it meet the supply target?", "Which roofs are not connected, and why might that be?",
                   "Why is so much water overflowing?", "What are the main limits of this result?"];

  host.innerHTML = `
    <button type="button" class="cb-launch" aria-expanded="false" aria-controls="cbPanel">
      <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path d="M4 5h16v11H9l-5 4z" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/><circle cx="9" cy="10.5" r="1.1" fill="currentColor"/><circle cx="12" cy="10.5" r="1.1" fill="currentColor"/><circle cx="15" cy="10.5" r="1.1" fill="currentColor"/></svg>
      <span>Ask about this design</span></button>
    <section class="cb-panel" id="cbPanel" role="dialog" aria-label="Chat about this design" hidden>
      <div class="cb-head">
        <div><b>Design assistant</b><small>Every number is checked against this run</small></div>
        <div class="cb-tools">
          <select id="cbModel" aria-label="Language model">${Object.entries(MODELS).map(([k, v]) =>
            `<option value="${k}" ${k === host.dataset.default ? "selected" : ""}>${esc(v.id)}</option>`).join("")}</select>
          <button type="button" id="cbClear" title="New conversation" aria-label="New conversation">↺</button>
          <button type="button" id="cbClose" title="Close" aria-label="Close">✕</button>
        </div>
      </div>
      <div class="cb-log" id="cbLog" aria-live="polite"></div>
      <div class="cb-suggest" id="cbSuggest">${SUGGEST.map((q) => `<button type="button">${esc(q)}</button>`).join("")}</div>
      <form class="cb-form" id="cbForm">
        <textarea id="cbInput" rows="1" maxlength="500" placeholder="Ask about cost, supply, tanks, roofs, limits..." aria-label="Your question"></textarea>
        <button type="submit" class="primary" id="cbSend" aria-label="Send">➤</button>
      </form>
      <p class="cb-foot">Answers use only this run's results (assumed layout, illustrative prices, JPS 2024 rainfall). It cannot do what-ifs: start a new run for those.</p>
    </section>`;
  const $ = (id) => document.getElementById(id);
  const panel = $("cbPanel"), log = $("cbLog"), input = $("cbInput"), launch = host.querySelector(".cb-launch");
  let busy = false, loaded = false;

  function highlight(text, matched) {
    let html = esc(text);
    if (matched && matched.length) {
      const re = new RegExp("(?<![\\w,.])(" + matched.map((s) => esc(s).replace(/[.*+?^${}()|[\]\\]/g, "\\$&")
        .replace(/%$/, "[\\u202f\\u00a0 ]?%").replace(/(\d),(\d{3})/g, "$1[,\\u202f\\u00a0]$2")).join("|") + ")(?![\\w]|[,.]\\d)", "gi");
      html = html.replace(re, "<mark>$1</mark>");
    }
    return html.split(/\n\s*\n/).map((p) => `<p>${p.replace(/\n/g, "<br>")}</p>`).join("");
  }
  function badge(m) {
    if (m.source === "unreachable") return `<span class="cb-badge warn">Model not reached</span>`;
    if (m.fallback) return `<span class="cb-badge warn">Safe reply: the model's answer failed the number check</span>`;
    const n = m.matched.length;
    return `<span class="cb-badge">✓ ${n ? `${n} number${n > 1 ? "s" : ""} checked` : "checked: no numbers used"}${m.attempts > 1 ? " (after one retry)" : ""}</span>`;
  }
  function add(m) {
    const d = document.createElement("div");
    d.className = "cb-msg " + (m.role === "user" ? "me" : "bot");
    d.innerHTML = m.role === "user" ? `<div class="cb-bubble">${esc(m.text)}</div>`
      : `<div class="cb-bubble">${highlight(m.text, m.matched)}</div><div class="cb-meta">${badge(m)} · ${esc(m.model_id)}</div>`;
    log.appendChild(d);
    log.scrollTop = log.scrollHeight;
    return d;
  }
  function intro() {
    log.innerHTML = "";
    add({ role: "assistant", text: "Hi! Ask me anything about this run's best design: what it costs, whether it meets the target, which roofs and tanks it uses, or what the results rest on. I only use this run's checked numbers.",
          matched: [], source: "intro", model_id: "rAInism", fallback: false });
    log.lastChild.querySelector(".cb-meta").textContent = "";
  }
  async function api(method, body) {
    const r = await fetch(`/api/runs/${RUN}/chat`, { method, credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRF-Token": CSRF }, body: body ? JSON.stringify(body) : undefined });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.description || j.error || `Request failed (${r.status})`);
    return j;
  }
  async function load() {
    loaded = true; intro();
    try { (await api("GET")).messages.forEach(add); } catch (e) { /* keep the intro */ }
    $("cbSuggest").hidden = log.children.length > 1;
  }
  function setOpen(open) {
    panel.hidden = !open; launch.setAttribute("aria-expanded", String(open)); host.classList.toggle("open", open);
    if (open) { if (!loaded) load(); setTimeout(() => input.focus(), 50); }
  }
  async function send(q) {
    q = (q || "").trim();
    if (!q || busy) return;
    busy = true; $("cbSend").disabled = true; $("cbSuggest").hidden = true;
    input.value = ""; input.style.height = "";
    const mine = add({ role: "user", text: q });
    const typing = document.createElement("div");
    typing.className = "cb-msg bot"; typing.innerHTML = `<div class="cb-bubble cb-typing"><i></i><i></i><i></i><span>checking numbers…</span></div>`;
    log.appendChild(typing); log.scrollTop = log.scrollHeight;
    try {
      const j = await api("POST", { message: q, model: $("cbModel").value });
      typing.remove(); mine.remove();
      j.messages.forEach(add);
    } catch (e) {
      typing.remove();
      const d = add({ role: "assistant", text: e.message, matched: [], source: "error", model_id: "", fallback: false });
      d.classList.add("err"); d.querySelector(".cb-meta").textContent = "";
    } finally { busy = false; $("cbSend").disabled = false; input.focus(); }
  }

  launch.onclick = () => setOpen(panel.hidden);
  $("cbClose").onclick = () => setOpen(false);
  $("cbClear").onclick = async () => { try { await api("DELETE"); } catch (e) { /* ignore */ } intro(); $("cbSuggest").hidden = false; };
  $("cbSuggest").onclick = (e) => { if (e.target.tagName === "BUTTON") send(e.target.textContent); };
  $("cbForm").onsubmit = (e) => { e.preventDefault(); send(input.value); };
  input.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(input.value); } });
  input.addEventListener("input", () => { input.style.height = ""; input.style.height = Math.min(110, input.scrollHeight) + "px"; });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !panel.hidden) setOpen(false); });
})();
