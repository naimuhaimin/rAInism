/* Site-wide behaviour: toasts, the user menu, the page-load progress bar, and (when signed in) a quiet run watcher
   that polls /api/runs only while a run is queued or running and announces when it finishes.
   window.RWH.toast(text, kind = "ok"|"error"|"info", link = {href, text}); "rwh:runs" event carries each poll. */
(function () {
  "use strict";
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const box = document.getElementById("toasts");

  /* ---------- toasts ---------- */
  function arm(t) {
    const kill = () => { t.classList.add("bye"); setTimeout(() => t.remove(), 250); };
    t.querySelector(".toast-x")?.addEventListener("click", kill);
    if (!t.classList.contains("error")) setTimeout(kill, 6500);
  }
  function toast(text, kind, link) {
    if (!box) return;
    const t = document.createElement("div");
    t.className = `toast ${kind || "ok"}`; t.setAttribute("role", "status");
    t.innerHTML = `<span class="toast-ic" aria-hidden="true">${kind === "error" ? "!" : kind === "info" ? "i" : "✓"}</span>`
      + `<span>${esc(text)}${link ? ` <a href="${esc(link.href)}">${esc(link.text)}</a>` : ""}</span>`
      + `<button type="button" class="toast-x" aria-label="Dismiss">✕</button>`;
    box.appendChild(t); arm(t);
  }
  box?.querySelectorAll(".toast").forEach(arm);

  /* ---------- user menu ---------- */
  const um = document.getElementById("userMenu");
  if (um) {
    const btn = um.querySelector(".avatar-btn"), menu = um.querySelector(".menu");
    const set = (open) => { menu.hidden = !open; btn.setAttribute("aria-expanded", String(open)); um.classList.toggle("open", open); };
    btn.addEventListener("click", (e) => { e.stopPropagation(); set(menu.hidden); });
    document.addEventListener("click", (e) => { if (!um.contains(e.target)) set(false); });
    document.addEventListener("keydown", (e) => { if (e.key === "Escape") set(false); });
  }

  /* ---------- top progress bar while the next page loads ---------- */
  const bar = document.getElementById("navProgress");
  function start() { if (bar) { bar.className = "navbar-progress go"; } }
  document.addEventListener("click", (e) => {
    const a = e.target.closest("a");
    if (!a || e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || a.target || a.hasAttribute("download")) return;
    const u = new URL(a.href, location.href);
    if (u.origin !== location.origin || (u.pathname === location.pathname && u.hash) || /\.(pdf|csv|json)$/.test(u.pathname)) return;
    start();
  });
  document.addEventListener("submit", (e) => { if (!e.defaultPrevented && !e.target.closest("#cbForm")) start(); });
  window.addEventListener("pageshow", () => { if (bar) bar.className = "navbar-progress"; });

  /* ---------- run watcher (signed in only) ---------- */
  const me = document.currentScript;
  window.RWH = { toast };
  if (!me || !me.dataset.signedIn) return;
  const ACTIVE = ["queued", "running"];
  let known = null, timer = 0;
  async function poll() {
    timer = 0;
    let list;
    try {
      const r = await fetch("/api/runs", { credentials: "same-origin" });
      if (!r.ok) return;
      list = await r.json();
    } catch (e) { return; }
    const now = {};
    list.forEach((r) => { now[r.id] = r; });
    if (known) for (const id in known) {
      const was = known[id], is = now[id];
      if (is && ACTIVE.includes(was.status) && !ACTIVE.includes(is.status)) {
        const here = location.pathname === `/runs/${id}`;
        if (is.status === "done") toast(`Run #${id} finished.`, "ok", here ? null : { href: `/runs/${id}`, text: "View results →" });
        else toast(`Run #${id} ${is.status}.`, "error", here ? null : { href: `/runs/${id}`, text: "Open" });
      }
    }
    known = now;
    document.dispatchEvent(new CustomEvent("rwh:runs", { detail: list }));
    if (list.some((r) => ACTIVE.includes(r.status))) timer = setTimeout(poll, document.hidden ? 8000 : 2500);
  }
  window.RWH.watchRuns = () => { if (!timer) poll(); };
  poll();
})();
