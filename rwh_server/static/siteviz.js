/* Interactive picture of a run's best design: roofs, pipes and tanks, replaying the day-by-day water balance.
   Two views of the same day: a 3D model (scene3d.js; plan positions sketched from the distance table) and the
   2D schematic. Both read only engine numbers; the 3D rain, flow dots and spills follow that day's values.
   Data: window.RWH_VIS (from engine_bridge.design_visual; every number computed by the Python engine).
   The picture is a schematic, not to scale: the site has only a roof-to-tank distance table (assumed layout). */
(function () {
  "use strict";
  const V = window.RWH_VIS, host = document.getElementById("siteViz");
  if (!V || !host) return;
  const NS = "http://www.w3.org/2000/svg";
  const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const COLORS = ["#1B6FC2", "#0F8A6A", "#C2571B", "#7A4FC2", "#B8326E", "#4E7A16", "#8A6D0F", "#2A8C9E"];
  const T = V.rain.length, M = V.tanks.length, N = V.roofs.length;
  const fmt = (v, d = 1) => Number(v).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
  const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const niceDate = (s) => { const [y, m, d] = s.split("-").map(Number); return `${d} ${MONTHS[m - 1]} ${y}`; };

  function el(tag, attrs, parent, text) {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs || {}) e.setAttribute(k, attrs[k]);
    if (text != null) e.textContent = text;
    if (parent) parent.appendChild(e);
    return e;
  }
  function tip(node, text) { el("title", {}, node, text); return node; }

  /* ---------- controls ---------- */
  host.innerHTML = `
    <div class="viz-controls">
      <button type="button" id="vzPlay" class="primary">▶ Play 2024</button>
      <input type="range" id="vzDay" min="0" max="${T - 1}" value="0" aria-label="Day of the year">
      <label class="viz-speed">Speed <select id="vzSpeed"><option value="3">slow</option><option value="8" selected>normal</option><option value="25">fast</option></select></label>
      <button type="button" id="vzWet">Wettest day</button>
    </div>
    <div class="viz-day" id="vzInfo" role="status" aria-live="polite"></div>
    <div class="btnrow seg viz-views" id="vzViews"><button type="button" data-v="3d">3D view</button><button type="button" data-v="2d">Schematic</button></div>
    <div class="stage3d viz3d" id="vz3dStage"><canvas id="vz3d" role="img" aria-label="3D model of the best design: roofs, pipes and tanks; water levels follow the selected day"></canvas>
      <div class="tip3d" hidden></div>
      <span class="stage-tag tl" id="vz3dTag"></span><span class="stage-tag tr">Drag to turn · hover for numbers</span></div>
    <div class="viz-stage" id="vzStage"></div>
    <div class="viz-chart" id="vzChart"></div>
    <div class="viz-legend" id="vzLegend"></div>`;
  const $ = (id) => document.getElementById(id);

  /* ---------- site picture ---------- */
  const W = 1000, H = 560, SKY = 92, ROOF_TOP = 108, ROOF_BOT = 205, TANK_BOT = 505;
  const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, width: "100%", role: "img",
    "aria-label": "Schematic of the best design: roofs, pipes and rainwater tanks" }, $("vzStage"));
  const defs = el("defs", {}, svg);
  const sky = el("linearGradient", { id: "vzSky", x1: 0, y1: 0, x2: 0, y2: 1 }, defs);
  el("stop", { offset: "0", "stop-color": "#DCE8F7" }, sky); el("stop", { offset: "1", "stop-color": "#F7FAFE" }, sky);
  const wat = el("linearGradient", { id: "vzWater", x1: 0, y1: 0, x2: 0, y2: 1 }, defs);
  el("stop", { offset: "0", "stop-color": "#5AA6EC" }, wat); el("stop", { offset: "1", "stop-color": "#1B5FB0" }, wat);
  el("rect", { x: 0, y: 0, width: W, height: H, fill: "url(#vzSky)", rx: 10 }, svg);
  el("rect", { x: 0, y: TANK_BOT + 6, width: W, height: H - TANK_BOT - 6, fill: "#E4E9DD" }, svg);   // ground
  const cloudG = el("g", {}, svg), dropsG = el("g", {}, svg), pipesG = el("g", {}, svg), roofsG = el("g", {}, svg), tanksG = el("g", {}, svg);
  for (const [cx, s] of [[150, 1], [470, 1.3], [800, 1.1]]) {
    const c = el("g", { transform: `translate(${cx},34) scale(${s})`, class: "vz-cloud" }, cloudG);
    for (const [x, y, r] of [[-28, 6, 18], [0, -4, 24], [28, 6, 18], [10, 10, 18], [-12, 10, 16]]) el("circle", { cx: x, cy: y, r }, c);
  }

  // tank positions: evenly spaced; roofs grouped above the tank they feed (unconnected: above their closest site)
  const tx = V.tanks.map((_, j) => W * (j + 0.5) / M);
  const order = V.roofs.map((r, i) => i).sort((a, b) => V.roofs[a].tank - V.roofs[b].tank || a - b);
  const slot = (W - 40) / N, maxA = Math.max(...V.roofs.map((r) => r.area));
  const rx = new Array(N);
  order.forEach((i, k) => { rx[i] = 20 + slot * (k + 0.5); });
  const maxV = Math.max(1, ...V.tanks.map((t) => t.volume));

  const pipeFlow = [], tankParts = [];
  V.roofs.forEach((r, i) => {
    if (!r.connected) return;
    const x0 = rx[i], x1 = tx[r.tank], y0 = ROOF_BOT, h = 70 + 80 * (V.tanks[r.tank].volume / maxV), y1 = TANK_BOT - h - 6;
    const d = `M${x0},${y0} C${x0},${y0 + 90} ${x1},${y1 - 80} ${x1},${y1}`;
    tip(el("path", { d, class: "vz-pipe" }, pipesG), `${r.id} → ${V.tanks[r.tank].id}: ${fmt(r.dist_m, 0)} m of pipe`);
    pipeFlow.push({ node: el("path", { d, class: "vz-flow" }, pipesG), tank: r.tank, area: r.area });
    const lbl = el("text", { x: x0, y: y0 + 26, class: "vz-pipe-lbl", "text-anchor": "middle" }, pipesG, `${fmt(r.dist_m, 0)} m`);
    lbl.setAttribute("paint-order", "stroke");
  });

  V.roofs.forEach((r, i) => {
    const w = Math.min(slot - 12, 46 + 64 * Math.sqrt(r.area / maxA)), x = rx[i], on = r.connected;
    const g = tip(el("g", { class: on ? "vz-roof" : "vz-roof off" }, roofsG),
      on ? `${r.id}: ${fmt(r.area, 0)} m² roof, piped to ${V.tanks[r.tank].id} (${fmt(r.dist_m, 0)} m)`
         : `${r.id}: ${fmt(r.area, 0)} m² roof, not connected in this design`);
    el("rect", { x: x - w / 2, y: ROOF_TOP + 26, width: w, height: ROOF_BOT - ROOF_TOP - 26, class: "vz-wall" }, g);
    el("path", { d: `M${x - w / 2 - 6},${ROOF_TOP + 28} L${x},${ROOF_TOP} L${x + w / 2 + 6},${ROOF_TOP + 28} Z`, class: "vz-top" }, g);
    el("text", { x, y: ROOF_TOP + 54, "text-anchor": "middle", class: "vz-id" }, g, r.id);
    el("text", { x, y: ROOF_TOP + 72, "text-anchor": "middle", class: "vz-sub" }, g, `${fmt(r.area, 0)} m²`);
    if (!on) el("text", { x, y: ROOF_TOP + 88, "text-anchor": "middle", class: "vz-sub" }, g, "not connected");
    if (on) el("rect", { x: x - 3, y: ROOF_BOT - 4, width: 6, height: 8, class: "vz-gutter" }, g);
  });

  V.tanks.forEach((t, j) => {
    const x = tx[j], col = COLORS[j % COLORS.length];
    if (!t.built) {
      const g = tip(el("g", { class: "vz-tank off" }, tanksG), `${t.id}: candidate tank site, not built in this design`);
      el("rect", { x: x - 55, y: TANK_BOT - 70, width: 110, height: 70, rx: 8 }, g);
      el("text", { x, y: TANK_BOT - 38, "text-anchor": "middle", class: "vz-id" }, g, t.id);
      el("text", { x, y: TANK_BOT - 20, "text-anchor": "middle", class: "vz-sub" }, g, "not built");
      tankParts.push(null);
      return;
    }
    const w = 120, h = 70 + 80 * (t.volume / maxV), top = TANK_BOT - h, ry = 12;
    const g = tip(el("g", { class: "vz-tank" }, tanksG), `${t.id}: ${fmt(t.volume, 0)} m³ tank fed by ${fmt(t.area, 0)} m² of roof`);
    const clip = el("clipPath", { id: `vzClip${j}` }, defs);
    el("path", { d: `M${x - w / 2},${top} L${x - w / 2},${TANK_BOT} A${w / 2},${ry} 0 0 0 ${x + w / 2},${TANK_BOT} L${x + w / 2},${top} Z` }, clip);
    el("path", { d: `M${x - w / 2},${top} L${x - w / 2},${TANK_BOT} A${w / 2},${ry} 0 0 0 ${x + w / 2},${TANK_BOT} L${x + w / 2},${top}`, class: "vz-shell" }, g);
    const fill = el("rect", { x: x - w / 2, y: top, width: w, height: h + ry, fill: "url(#vzWater)", "clip-path": `url(#vzClip${j})`, class: "vz-fill" }, g);
    const surf = el("ellipse", { cx: x, cy: TANK_BOT, rx: w / 2, ry, class: "vz-surface" }, g);
    el("ellipse", { cx: x, cy: top, rx: w / 2, ry, class: "vz-lid" }, g);
    el("rect", { x: x - w / 2 - 6, y: top + 14, width: 6, height: 6, fill: col }, g);
    el("text", { x, y: TANK_BOT + 28, "text-anchor": "middle", class: "vz-id" }, g, `${t.id} · ${fmt(t.volume, 0)} m³ tank`);
    const pct = el("text", { x, y: top + h / 2 + 6, "text-anchor": "middle", class: "vz-pct" }, g, "");
    const spill = el("g", { class: "vz-spill" }, g);
    for (let k = 0; k < 4; k++) el("circle", { cx: x + w / 2 + 6, cy: top + 6, r: 2.6, style: `animation-delay:${k * 0.18}s` }, spill);
    const spillTxt = el("text", { x: x + w / 2 + 12, y: top + 2, class: "vz-spill-txt" }, g, "");
    const use = el("text", { x, y: TANK_BOT + 45, "text-anchor": "middle", class: "vz-sub" }, g, "");
    // tap: water leaving the tank for the factory (toilets + garden)
    const tap = el("path", { d: `M${x + w / 2},${TANK_BOT - 14} h18 v10`, class: "vz-tap" }, g);
    tankParts.push({ fill, surf, pct, spill, spillTxt, use, tap, top, h, ry, x, w });
  });

  /* ---------- falling rain in the sky band ---------- */
  const DROPS = 90, drops = [];
  for (let k = 0; k < DROPS; k++) {
    const d = el("line", { class: "vz-drop" }, dropsG);
    drops.push({ node: d, x: Math.random() * W, y: SKY * Math.random() + 40, v: 2 + Math.random() * 2.5 });
  }

  /* ---------- timeline chart: daily rainfall bars + storage (% full) per tank ---------- */
  const CW = 1000, CH = 210, PL = 44, PR = 12, RT = 10, RB = 70, ST = 86, SB = 180;
  const cs = el("svg", { viewBox: `0 0 ${CW} ${CH}`, width: "100%", role: "img",
    "aria-label": "Daily rainfall and how full each tank was through the year; click to jump to a day" }, $("vzChart"));
  const xd = (k) => PL + (CW - PL - PR) * (k + 0.5) / T;
  const maxR = Math.max(1, ...V.rain);
  el("text", { x: PL - 6, y: RT + 8, "text-anchor": "end", class: "vz-axis" }, cs, `${fmt(maxR, 0)} mm`);
  el("text", { x: PL - 6, y: RB, "text-anchor": "end", class: "vz-axis" }, cs, "0");
  el("line", { x1: PL, x2: CW - PR, y1: RB, y2: RB, class: "vz-grid" }, cs);
  const bw = Math.max(1, (CW - PL - PR) / T - 0.4);
  V.rain.forEach((r, k) => { if (r > 0) el("rect", { x: xd(k) - bw / 2, y: RB - (RB - RT) * r / maxR, width: bw, height: (RB - RT) * r / maxR, class: r > V.first_flush_mm ? "vz-rbar" : "vz-rbar small" }, cs); });
  for (const p of [0, 50, 100]) {
    const y = SB - (SB - ST) * p / 100;
    el("line", { x1: PL, x2: CW - PR, y1: y, y2: y, class: "vz-grid" }, cs);
    el("text", { x: PL - 6, y: y + 4, "text-anchor": "end", class: "vz-axis" }, cs, `${p}%`);
  }
  V.tanks.forEach((t, j) => {
    if (!t.built) return;
    const pts = t.storage.map((s, k) => `${xd(k).toFixed(1)},${(SB - (SB - ST) * s / t.volume).toFixed(1)}`).join(" ");
    el("polyline", { points: pts, fill: "none", stroke: COLORS[j % COLORS.length], "stroke-width": 1.4 }, cs);
  });
  let lastM = "";
  V.dates.forEach((d, k) => {
    const m = d.slice(5, 7);
    if (m !== lastM) { lastM = m; el("text", { x: xd(k), y: CH - 8, class: "vz-axis" }, cs, MONTHS[Number(m) - 1]); }
  });
  const cursor = el("line", { y1: RT - 4, y2: SB + 4, class: "vz-cursor" }, cs);
  const hit = el("rect", { x: PL, y: 0, width: CW - PL - PR, height: CH, fill: "transparent", style: "cursor:pointer" }, cs);
  function seekFromEvent(e) {
    const b = cs.getBoundingClientRect(), xv = (e.clientX - b.left) * CW / b.width;
    setDay(Math.max(0, Math.min(T - 1, Math.round((xv - PL) / (CW - PL - PR) * T - 0.5))));
  }
  let dragging = false;
  hit.addEventListener("pointerdown", (e) => { dragging = true; stop(); seekFromEvent(e); });
  window.addEventListener("pointermove", (e) => { if (dragging) seekFromEvent(e); });
  window.addEventListener("pointerup", () => { dragging = false; });

  $("vzLegend").innerHTML = V.tanks.map((t, j) => t.built ? `<span><i style="background:${COLORS[j % COLORS.length]}"></i>${t.id} (${fmt(t.volume, 0)} m³): % full at the end of each day</span>` : "").join("")
    + `<span><i class="rb"></i>daily rain (pale: at most ${fmt(V.first_flush_mm, 0)} mm, all lost to first flush and losses)</span>`;

  /* ---------- 3D view ---------- */
  let scene3d = null;
  const mix = (h, w) => { const c = [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16)); return c.map((v) => Math.round(v + (255 - v) * w)); };
  const toHex = (c) => "#" + c.map((v) => v.toString(16).padStart(2, "0")).join("");
  if (window.RWH3D && V.dist_table && $("vz3d").getContext) {
    const L = RWH3D.layout(V.roofs.map((r) => r.area), V.dist_table), ease = RWH3D.ease;
    const maxVol = Math.max(1, ...V.tanks.map((t) => t.volume));
    L.tanks.forEach((tk, j) => { tk.shown = 0; tk.rad = 3.8 + 3.2 * Math.sqrt(V.tanks[j].volume / maxVol); });
    const built = V.tanks.filter((t) => t.built).length, conn = V.roofs.filter((r) => r.connected).length;
    $("vz3dTag").textContent = `${conn} of ${N} roofs connected · ${built} of ${M} tanks built`;
    scene3d = RWH3D.scene($("vz3d"), {
      layout: L, tip: $("vz3dStage").querySelector(".tip3d"), zoom: 2.3, yaw: -0.5, cy: 0.52,
      draw(S, t, dt, intro) {
        const k = day, h = S.hover;
        S.slab(ease(intro / 0.5));
        L.tanks.forEach((tk, j) => {                                       // levels glide to the day's storage
          const vt = V.tanks[j], goal = vt.built && vt.volume > 0 ? vt.storage[k] / vt.volume : 0;
          tk.shown += (goal - tk.shown) * (S.still ? 1 : Math.min(1, dt * 8));
        });
        V.roofs.forEach((r, i) => {
          const rf = L.roofs[i], col = COLORS[r.tank % COLORS.length];
          S.building(rf, { rise: Math.max(0.02, ease((intro - 0.2 - i * 0.07) / 0.7)), off: !r.connected,
                           roof: r.connected ? mix(col, 0.45) : null, hot: h && h.roof === i, tag: { roof: i } });
        });
        V.tanks.forEach((vt, j) => {
          const tk = L.tanks[j], p = ease((intro - 0.9 - j * 0.1) / 0.5);
          if (!vt.built) { S.tank(tk, { ghost: true }); return; }
          if (p > 0.02) S.tank(tk, { pop: p, r: tk.rad, level: tk.shown, band: COLORS[j % COLORS.length], hot: h && h.tank === j, tag: { tank: j } });
        });
        V.roofs.forEach((r, i) => {
          if (!r.connected) return;
          const vt = V.tanks[r.tank];
          L.roofs[i].mid = S.pipe(L.roofs[i], L.tanks[r.tank], { grow: ease((intro - 1.3) / 0.7), flow: vt.inflow[k] > 0 ? 1 : 0, t,
                                                                color: toHex(mix(COLORS[r.tank % COLORS.length], 0.35)), tag: { pipe: i } });
        });
        if (!S.still) {
          V.tanks.forEach((vt, j) => { if (vt.built) S.spill(L.tanks[j], vt.overflow[k], t); });
          const rain = V.rain[k];
          S.rain(rain > 0 ? 0.08 + 0.92 * Math.min(1, rain / 40) : 0, dt);
        }
        S.sketch(ease((intro - 1.6) / 0.6));
        const lab = ease((intro - 1.8) / 0.5);
        if (lab > 0.01) {
          V.roofs.forEach((r, i) => L.roofs[i].ridgeTop && S.label(L.roofs[i].ridgeTop, r.id, { alpha: r.connected ? lab : lab * 0.7, color: r.connected ? "#fff" : "#C9D3E3" }));
          V.tanks.forEach((vt, j) => {
            const tk = L.tanks[j];
            if (!tk.top) return;
            S.label(tk.top, vt.built ? `${vt.id} · ${fmt(vt.volume, 0)} m³\n${Math.round(100 * tk.shown)}% full` : `${vt.id}\nnot built`,
                    { alpha: lab, color: vt.built ? "#BFE3FF" : "#C9D3E3" });
          });
        }
      },
      tipFor(hv) {
        const k = day;
        if (hv.roof != null) {
          const r = V.roofs[hv.roof];
          return { at: L.roofs[hv.roof].ridgeTop, html: r.connected
            ? `<b>${r.id}</b> · roof ${fmt(r.area, 0)} m²<br>piped to ${V.tanks[r.tank].id} (${fmt(r.dist_m, 0)} m)`
            : `<b>${r.id}</b> · roof ${fmt(r.area, 0)} m²<br>not connected in this design` };
        }
        if (hv.pipe != null) {
          const r = V.roofs[hv.pipe];
          return { at: L.roofs[hv.pipe].mid || L.roofs[hv.pipe].ridgeTop, html: `<b>${r.id} → ${V.tanks[r.tank].id}</b><br>${fmt(r.dist_m, 0)} m of pipe` };
        }
        const t = V.tanks[hv.tank];
        return { at: L.tanks[hv.tank].top, html: `<b>${t.id}</b> · ${fmt(t.volume, 0)} m³ tank, ${fmt(t.area, 0)} m² of roof<br>`
          + `${niceDate(V.dates[k])}: ${fmt(t.storage[k])} m³ stored · in ${fmt(t.inflow[k])} · used ${fmt(t.supply[k])} of ${fmt(t.demand_m3d)}`
          + (t.overflow[k] > 0 ? ` · <span class="vz-warn">spill ${fmt(t.overflow[k])}</span>` : "") + " m³" };
      },
    });
  }
  function setView(v) {
    if (!scene3d) v = "2d";
    $("vz3dStage").hidden = v !== "3d"; $("vzStage").hidden = v !== "2d";
    document.querySelectorAll("#vzViews button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.v === v)));
    if (v === "3d" && scene3d) scene3d.resize();
  }
  document.querySelectorAll("#vzViews button").forEach((b) => { b.onclick = () => setView(b.dataset.v); });
  if (!scene3d) $("vzViews").hidden = true;

  /* ---------- state ---------- */
  let day = 0, playing = false, acc = 0, lastT = 0;
  const sum = (key, k) => V.tanks.reduce((s, t) => s + (t.built ? t[key][k] : 0), 0);
  function setDay(k) {
    day = k;
    $("vzDay").value = k;
    const rain = V.rain[k], inflow = sum("inflow", k), supply = sum("supply", k), over = sum("overflow", k);
    $("vzInfo").innerHTML = `<b>${niceDate(V.dates[k])}</b> · rain ${fmt(rain)} mm`
      + ` · into tanks ${fmt(inflow)} m³ · used ${fmt(supply)} of ${fmt(V.demand_m3d)} m³ demand`
      + (over > 0 ? ` · <span class="vz-warn">overflow ${fmt(over)} m³</span>` : "");
    V.tanks.forEach((t, j) => {
      const p = tankParts[j];
      if (!p) return;
      const f = t.volume > 0 ? t.storage[k] / t.volume : 0;
      const wy = p.top + (p.h) * (1 - f);
      p.fill.setAttribute("y", wy);
      p.surf.setAttribute("cy", wy);
      p.surf.style.opacity = f > 0.005 ? 1 : 0;
      p.pct.textContent = `${Math.round(f * 100)}% · ${fmt(t.storage[k])} m³`;
      p.pct.setAttribute("class", f > 0.45 ? "vz-pct light" : "vz-pct");
      const o = t.overflow[k];
      p.spill.style.display = o > 0 ? "" : "none";
      p.spillTxt.textContent = o > 0 ? `spill ${fmt(o)} m³` : "";
      p.use.textContent = `used ${fmt(t.supply[k])} / ${fmt(t.demand_m3d)} m³ today`;
      p.tap.setAttribute("class", t.supply[k] > 0 ? "vz-tap on" : "vz-tap");
    });
    for (const pf of pipeFlow) pf.node.setAttribute("class", V.tanks[pf.tank].inflow[k] > 0 ? "vz-flow on" : "vz-flow");
    cursor.setAttribute("x1", xd(k)); cursor.setAttribute("x2", xd(k));
    if (scene3d && still) scene3d.redraw();
    const intensity = Math.min(1, Math.max(0, rain - 0) / 30);
    drops.forEach((d, i) => { d.node.style.display = i < Math.round(DROPS * intensity) + (rain > 0 ? 6 : 0) ? "" : "none"; });
    if (still) drops.forEach((d) => { d.node.setAttribute("x1", d.x); d.node.setAttribute("x2", d.x - 2); d.node.setAttribute("y1", d.y); d.node.setAttribute("y2", d.y + 9); });
  }
  function stop() { playing = false; $("vzPlay").textContent = "▶ Play 2024"; }
  function frame(t) {
    const dt = lastT ? (t - lastT) / 1000 : 0; lastT = t;
    if (playing) {
      acc += dt * Number($("vzSpeed").value);
      if (acc >= 1) { const n = Math.floor(acc); acc -= n; if (day + n >= T) { setDay(T - 1); stop(); } else setDay(day + n); }
    }
    if (!still) for (const d of drops) {
      if (d.node.style.display === "none") continue;
      d.y += d.v * 3; d.x -= 0.6;
      if (d.y > ROOF_TOP + 10) { d.y = 52 + Math.random() * 10; d.x = Math.random() * W; }
      d.node.setAttribute("x1", d.x); d.node.setAttribute("y1", d.y); d.node.setAttribute("x2", d.x - 2); d.node.setAttribute("y2", d.y + 9);
    }
    requestAnimationFrame(frame);
  }
  $("vzPlay").onclick = () => {
    if (playing) { stop(); return; }
    if (day >= T - 1) setDay(0);
    playing = true; acc = 0; $("vzPlay").textContent = "❚❚ Pause";
  };
  $("vzDay").oninput = (e) => { stop(); setDay(Number(e.target.value)); };
  $("vzWet").onclick = () => { stop(); setDay(V.rain.indexOf(Math.max(...V.rain))); };
  setDay(V.rain.findIndex((r) => r > 10) >= 0 ? V.rain.findIndex((r) => r > 10) : 0);   // open on the first clearly rainy day
  setView("3d");
  requestAnimationFrame(frame);
})();
