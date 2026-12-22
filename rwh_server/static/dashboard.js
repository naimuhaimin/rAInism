/* Dashboard: small 3D sketch per site (scene3d.js), run filters, live progress for active runs (events from app.js),
   and rotating tips. Numbers shown come from the server; nothing is computed here except percentages for display. */
(function () {
  "use strict";
  const fmt = (n) => Math.round(n).toLocaleString("en-US");

  /* ---------- small 3D site sketches ---------- */
  if (window.RWH3D) document.querySelectorAll(".mini3d canvas[data-site]").forEach((cv, k) => {
    let s;
    try { s = JSON.parse(cv.dataset.site); } catch (e) { return; }
    const L = RWH3D.layout(s.area, s.dist);
    RWH3D.scene(cv, { layout: L, zoom: 2.1, yaw: -0.6 + k * 0.7, cy: 0.55, spin: 0.08,
      draw(S, t, dt, intro) {
        const e = RWH3D.ease;
        S.slab(e(intro / 0.5));
        L.roofs.forEach((rf, i) => S.building(rf, { rise: Math.max(0.02, e((intro - 0.2 - i * 0.06) / 0.6)) }));
        L.tanks.forEach((tk, j) => { const p = e((intro - 0.8 - j * 0.1) / 0.5); if (p > 0.02) S.tank(tk, { pop: p, level: 0.55 }); });
        S.sketch(e((intro - 1.2) / 0.5));
      } });
  });

  /* ---------- run filters ---------- */
  const rows = () => [...document.querySelectorAll(".runs-table tbody tr")];
  const group = (st) => (st === "done" ? "done" : st === "queued" || st === "running" ? "active" : "other");
  let filter = "all";
  function applyFilter() {
    let shown = 0;
    rows().forEach((tr) => { const on = filter === "all" || group(tr.dataset.status) === filter; tr.hidden = !on; shown += on; });
    const e = document.querySelector(".empty-filter"); if (e) e.hidden = shown > 0;
    document.querySelectorAll(".chip").forEach((c) => c.setAttribute("aria-pressed", String(c.dataset.f === filter)));
  }
  document.querySelectorAll(".chip").forEach((c) => { c.onclick = () => { filter = c.dataset.f; applyFilter(); }; });

  /* ---------- live progress (app.js polls /api/runs while something is active) ---------- */
  document.addEventListener("rwh:runs", async (ev) => {
    const list = ev.detail;
    const ac = document.getElementById("activeCount");
    if (ac) ac.textContent = list.filter((r) => r.status === "queued" || r.status === "running").length;
    const dc = document.getElementById("doneCount");
    if (dc) dc.textContent = list.filter((r) => r.status === "done").length;
    for (const r of list) {
      const tr = document.querySelector(`.runs-table tr[data-id="${r.id}"]`);
      if (!tr) continue;
      const st = tr.querySelector(".st"), was = tr.dataset.status;
      if (r.status === "queued" || r.status === "running") {
        const bar = st.querySelector(".progress div");
        if (bar) bar.style.width = Math.round(100 * r.progress) + "%";
        const pill = st.querySelector(".status"); pill.className = `status ${r.status}`; pill.textContent = r.status;
        st.title = r.message || "";
      } else if (was !== r.status) {
        tr.dataset.status = r.status;
        st.innerHTML = `<span class="status ${r.status}">${r.status}</span>`;
        tr.classList.add("flash-row");
        if (r.status === "done") {
          try {
            const j = await (await fetch(`/api/runs/${r.id}`, { credentials: "same-origin" })).json();
            const e = j.results.evaluation, c = tr.children;
            c[4].innerHTML = `<b>RM${fmt(e.cost_breakdown.total)}</b>`; c[5].textContent = fmt(e.supply_m3yr);
            c[6].innerHTML = `<span class="meter" style="--v:${e.reliability}"><i></i></span>${Math.round(e.reliability * 100)}%`;
            c[7].textContent = `${Math.round(e.overflow_share * 100)}%`;
            c[8].innerHTML = `<a class="btn small" href="/runs/${r.id}">View</a> <a class="btn small" href="/runs/${r.id}/report.pdf" ${document.body.dataset.pdf === "file" ? "download" : 'target="_blank" rel="noopener"'}>PDF</a>`;
          } catch (e) { /* the row keeps its status; a reload shows the rest */ }
        }
      }
    }
    applyFilter();
  });

  /* ---------- tips ---------- */
  const TIPS = [
    "Every number in an AI explanation or assistant answer is checked against the GA's output before you see it.",
    "The GA is run with several seeds: compare the best, median and worst cost to see how stable the answer is.",
    "Reliability is the share of the year's demand that rainwater actually supplied, for the whole site.",
    "Overflow is rain that reached a full tank and spilled. A high share can mean a tank is small for its roofs, or that a bigger tank would not pay off at these prices.",
    "Open a run and press Play to replay 2024 day by day in 3D: the tanks fill and empty with the real rain.",
    "Download a PDF report from any finished run, ready to attach to an email.",
    "The water balance is yield after spillage: water used today comes from yesterday's storage, a conservative choice.",
    "The first 1 mm of each day's rain is treated as lost (first flush and losses, MSMA 2012).",
  ];
  let tip = 0;
  const tt = document.getElementById("tipText"), tn = document.getElementById("tipNext");
  if (tt && tn) tn.onclick = () => { tip = (tip + 1) % TIPS.length; tt.classList.remove("fade"); void tt.offsetWidth; tt.classList.add("fade"); tt.textContent = TIPS[tip]; };
})();
