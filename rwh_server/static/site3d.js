/* Landing page: 3D model of the case-study site (needs scene3d.js).
   <canvas id="site3d" data-site='{"roof_ids":[...],"tank_ids":[...],"area":[...],"dist":[[...]]}'>
   The site is the ASSUMED case-study layout (configs/case_study.yaml). Positions are sketched from the pipe-distance
   table and buildings are not to scale. Each roof is piped to its NEAREST tank site for illustration only (the GA
   chooses the real connections). Rain, flow and tank levels are decorative animation. */
(function () {
  "use strict";
  const cv = document.getElementById("site3d");
  if (!cv || !window.RWH3D) return;
  let site;
  try { site = JSON.parse(cv.dataset.site); } catch (e) { return; }
  const L = RWH3D.layout(site.area, site.dist), ease = RWH3D.ease;
  L.roofs.forEach((r, i) => { r.id = site.roof_ids[i]; r.pipe = site.dist[i][r.nearest]; });
  L.tanks.forEach((t, j) => { t.id = site.tank_ids[j]; t.level = 0.35; });
  const fmt = (n) => Math.round(n).toLocaleString("en-MY");

  RWH3D.scene(cv, {
    layout: L, tip: cv.parentElement.querySelector(".tip3d"),
    draw(S, t, dt, intro) {
      const wet = S.still ? 0 : 0.5 + 0.5 * Math.sin(t * 0.35);           // rain comes and goes (decorative)
      L.tanks.forEach((tk, j) => { tk.level = Math.max(0.12, Math.min(0.92, tk.level + (wet - 0.45) * dt * 0.05 * (1 + j * 0.2))); });
      const h = S.hover;
      S.slab(ease(intro / 0.6));
      L.roofs.forEach((rf, i) => S.building(rf, { rise: Math.max(0.02, ease((intro - 0.4 - i * 0.1) / 0.9)), hot: h && h.roof === rf, tag: { roof: rf } }));
      L.tanks.forEach((tk, j) => {
        const p = ease((intro - 1.3 - j * 0.12) / 0.6);
        if (p > 0.02) S.tank(tk, { pop: p, level: tk.level, hot: h && h.tank === tk, tag: { tank: tk } });
      });
      L.roofs.forEach((rf) => S.pipe(rf, L.tanks[rf.nearest], { grow: ease((intro - 1.9) / 0.9), flow: wet, t }));
      const sk = ease((intro - 2.2) / 0.8);
      S.sketch(sk);
      if (sk > 0.01) L.tanks.forEach((tk, j) => {
        S.ring(tk.x, RWH3D.TANK_H + 1.5, tk.z, RWH3D.TANK_R + 2, `rgba(235,245,255,${0.5 * sk})`, 1, t * 0.3 + j, true);
        S.ring(tk.x, RWH3D.TANK_H + 3.7, tk.z, RWH3D.TANK_R + 4.5, `rgba(235,245,255,${0.5 * sk})`, 1, -t * 0.4 + j, true);
      });
      if (!S.still) S.rain(0.25 + 0.75 * wet, dt);
      const lab = ease((intro - 2.4) / 0.6);
      if (lab > 0.01) {
        L.roofs.forEach((rf) => rf.ridgeTop && S.label(rf.ridgeTop, rf.id, { alpha: lab }));
        L.tanks.forEach((tk) => tk.top && S.label(tk.top, tk.id, { alpha: lab, color: "#BFE3FF" }));
      }
    },
    tipFor(h) {
      if (h.roof) {
        const rf = h.roof;
        return { at: rf.ridgeTop, html: `<b>${rf.id}</b> · roof ${fmt(rf.area)} m²<br>nearest tank site ${L.tanks[rf.nearest].id}: ${fmt(rf.pipe)} m of pipe` };
      }
      const served = L.roofs.filter((r) => L.tanks[r.nearest] === h.tank).map((r) => r.id);
      return { at: h.tank.top, html: `<b>${h.tank.id}</b> · candidate tank site<br>nearest site for ${served.length ? served.join(", ") : "no roof"}` };
    },
  });
})();
