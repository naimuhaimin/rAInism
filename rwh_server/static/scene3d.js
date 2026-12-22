/* Shared 3D core for rAInism pages (no libraries; the CSP allows only same-origin scripts).
   A small flat-shaded polygon renderer on a 2D canvas: painter's algorithm + back-face culling.

   RWH3D.layout(area, dist)  plan positions SKETCHED from the roof-to-tank distance table (the site has no
                             coordinates; assumed layout). Deterministic spring layout; buildings not to scale.
   RWH3D.scene(canvas, opt)  camera, drag to orbit, hover picking, render loop (only while visible).
                             opt.draw(S, t, dt) adds the frame's objects through S.building / S.tank / S.pipe / ...
   Used by site3d.js (landing page) and siteviz.js (3D view of a run's best design). */
window.RWH3D = (function () {
  "use strict";
  const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const norm = (a) => { const l = Math.hypot(a[0], a[1], a[2]) || 1; return [a[0] / l, a[1] / l, a[2] / l]; };
  const ease = (x) => { x = Math.max(0, Math.min(1, x)); return 1 - Math.pow(1 - x, 3); };
  function rng(seed) { return () => { seed |= 0; seed = seed + 0x6D2B79F5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed);
    t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
  const TANK_R = 6, TANK_H = 11;

  /* ---------------- layout ---------------- */
  function layout(area, dist) {
    const N = area.length, M = dist[0].length;
    const roofs = area.map((a) => { const s = Math.sqrt(a) * 0.52; return { area: a, w: s * 1.25, d: s * 0.8, h: 7 + Math.sqrt(a) / 9, x: 0, z: 0 }; });
    const tanks = Array.from({ length: M }, () => ({ x: 0, z: 0 }));
    const r = rng(7), nodes = roofs.concat(tanks);
    nodes.forEach((n) => { n.x = (r() - 0.5) * 120; n.z = (r() - 0.5) * 80; });
    const radius = (n) => (n.w ? Math.hypot(n.w, n.d) / 2 : TANK_R + 1);
    for (let it = 0; it < 2500; it++) {
      const lr = 0.08 * (1 - it / 2500) + 0.01;
      for (let i = 0; i < N; i++) for (let j = 0; j < M; j++) {
        const a = roofs[i], b = tanks[j], dx = b.x - a.x, dz = b.z - a.z, L = Math.hypot(dx, dz) || 1e-6;
        const f = (L - (dist[i][j] + radius(a) * 0.6)) / L * lr * 0.5;
        a.x += dx * f; a.z += dz * f; b.x -= dx * f; b.z -= dz * f;
      }
      for (let i = 0; i < nodes.length; i++) for (let j = i + 1; j < nodes.length; j++) {
        const a = nodes[i], b = nodes[j], dx = b.x - a.x, dz = b.z - a.z, L = Math.hypot(dx, dz) || 1e-6;
        const min = radius(a) + radius(b) + 3;
        if (L < min) { const f = (min - L) / L * 0.5; a.x -= dx * f; a.z -= dz * f; b.x += dx * f; b.z += dz * f; }
      }
    }
    const cx = nodes.reduce((s, n) => s + n.x, 0) / nodes.length, cz = nodes.reduce((s, n) => s + n.z, 0) / nodes.length;
    let sxx = 0, sxz = 0, szz = 0;
    nodes.forEach((n) => { n.x -= cx; n.z -= cz; sxx += n.x * n.x; sxz += n.x * n.z; szz += n.z * n.z; });
    const ang = 0.5 * Math.atan2(2 * sxz, sxx - szz), c = Math.cos(-ang), s = Math.sin(-ang);
    nodes.forEach((n) => { const x = n.x * c - n.z * s, z = n.x * s + n.z * c; n.x = x; n.z = z; });
    roofs.forEach((rf, i) => { let b = 0; for (let j = 1; j < M; j++) if (dist[i][j] < dist[i][b]) b = j; rf.nearest = b; });
    const minX = Math.min(...roofs.map((q) => q.x - q.w / 2), ...tanks.map((t) => t.x - TANK_R)) - 8;
    const maxX = Math.max(...roofs.map((q) => q.x + q.w / 2), ...tanks.map((t) => t.x + TANK_R)) + 8;
    const minZ = Math.min(...roofs.map((q) => q.z - q.d / 2), ...tanks.map((t) => t.z - TANK_R)) - 8;
    const maxZ = Math.max(...roofs.map((q) => q.z + q.d / 2), ...tanks.map((t) => t.z + TANK_R)) + 8;
    return { roofs, tanks, minX, maxX, minZ, maxZ, R: Math.hypot(maxX - minX, maxZ - minZ) / 2 };
  }

  /* ---------------- scene ---------------- */
  const LIGHT = norm([0.45, 0.9, 0.35]);
  const C = { WALL: [246, 249, 255], ROOF: [178, 204, 240], HOT: [255, 214, 120], TANK: [246, 249, 255], WATER: [92, 168, 240],
              PIPE: [150, 196, 240], SLAB: [222, 232, 246], OFF_WALL: [196, 204, 218], OFF_ROOF: [170, 178, 194] };
  const hex = (h) => [parseInt(h.slice(1, 3), 16), parseInt(h.slice(3, 5), 16), parseInt(h.slice(5, 7), 16)];

  function scene(cv, opt) {
    const ctx = cv.getContext("2d"), stage = cv.parentElement, tip = opt.tip;
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const L = opt.layout;
    let W = 0, H = 0, F = 1, yaw = opt.yaw == null ? -0.6 : opt.yaw, pitch = opt.pitch || 0.62, cam, rx, ux, fx;
    let items = [], labels = [], hover = null, mouse = null, dragging = false, lastX = 0, lastY = 0, idleSince = 0;
    const zoom = opt.zoom || 2.4;
    function resize() {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      W = stage.clientWidth; H = stage.clientHeight;
      cv.width = W * dpr; cv.height = H * dpr; ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      F = Math.min(W * 1.05, H * 1.7);
    }
    function setCamera() {
      const D = L.R * zoom, t = [0, 3, 0];
      cam = [D * Math.cos(pitch) * Math.sin(yaw), t[1] + D * Math.sin(pitch), D * Math.cos(pitch) * Math.cos(yaw)];
      fx = norm(sub(t, cam)); rx = norm(cross(fx, [0, 1, 0])); ux = cross(rx, fx);
    }
    function proj(p) { const v = sub(p, cam), z = dot(v, fx); return [W / 2 + dot(v, rx) * F / z, H * (opt.cy || 0.56) - dot(v, ux) * F / z, z]; }

    function face(pts, rgb, centre, o) {
      o = o || {};
      let n = norm(cross(sub(pts[1], pts[0]), sub(pts[2], pts[0])));
      const fc = pts.reduce((s, p) => [s[0] + p[0] / pts.length, s[1] + p[1] / pts.length, s[2] + p[2] / pts.length], [0, 0, 0]);
      if (dot(n, sub(fc, centre)) < 0) n = [-n[0], -n[1], -n[2]];
      if (!o.twoSided && dot(n, sub(cam, fc)) <= 0) return;
      const k = 0.8 + 0.22 * Math.max(0, dot(n, LIGHT)), sky = Math.max(0, -n[1]) * 0.2;
      const P = pts.map(proj);
      items.push({ kind: "f", P, z: P.reduce((s, p) => s + p[2], 0) / P.length + (o.bias || 0),
        fill: `rgb(${Math.min(255, Math.round(rgb[0] * k))},${Math.min(255, Math.round(rgb[1] * k + sky * 30))},${Math.min(255, Math.round(rgb[2] * k + sky * 60))})`,
        stroke: o.stroke || "rgba(20,60,120,.35)", alpha: o.alpha == null ? 1 : o.alpha, tag: o.tag });
    }
    function box(x0, y0, z0, x1, y1, z1, rgb, o) {
      const c = [(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2];
      [[[x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0]], [[x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]],
       [[x0, y0, z0], [x0, y0, z1], [x0, y1, z1], [x0, y1, z0]], [[x1, y0, z0], [x1, y0, z1], [x1, y1, z1], [x1, y1, z0]],
       [[x0, y1, z0], [x1, y1, z0], [x1, y1, z1], [x0, y1, z1]], [[x0, y0, z0], [x1, y0, z0], [x1, y0, z1], [x0, y0, z1]]]
        .forEach((p) => face(p, rgb, c, o));
    }
    function line(a, b, color, width, dash) {
      const A = proj(a), B = proj(b);
      if (A[2] > 1 && B[2] > 1) items.push({ kind: "l", A, B, z: (A[2] + B[2]) / 2, color, width, dash });
    }
    function dotAt(p, r, color) { const P = proj(p); if (P[2] > 1) items.push({ kind: "d", P, z: P[2] - 0.5, r: r * F / P[2], color }); }
    function label(p, text, o) { labels.push({ p, text, o: o || {} }); }
    function ring(x, y, z, rad, color, width, spin, dashed) {
      const S = 32;
      for (let k = 0; k < S; k += dashed ? 2 : 1) {
        const a0 = spin + k / S * 2 * Math.PI, a1 = spin + (k + 1) / S * 2 * Math.PI;
        line([x + rad * Math.cos(a0), y, z + rad * Math.sin(a0)], [x + rad * Math.cos(a1), y, z + rad * Math.sin(a1)], color, width);
      }
    }

    /* objects */
    function building(rf, o) {
      o = o || {};
      const rise = o.rise == null ? 1 : o.rise, off = !!o.off;
      const x0 = rf.x - rf.w / 2, x1 = rf.x + rf.w / 2, z0 = rf.z - rf.d / 2, z1 = rf.z + rf.d / 2;
      const h = rf.h * rise, ridge = h + rf.d * 0.18 * rise, tag = o.tag;
      const wall = off ? C.OFF_WALL : C.WALL, roofC = o.hot ? C.HOT : o.roof ? o.roof : off ? C.OFF_ROOF : C.ROOF;
      const fo = { tag };
      box(x0, 0, z0, x1, h, z1, wall, fo);
      const c = [rf.x, h + (ridge - h) / 3, rf.z];
      face([[x0, h, z0], [x1, h, z0], [x1, ridge, rf.z], [x0, ridge, rf.z]], roofC, c, Object.assign({ bias: -0.3 }, fo));
      face([[x0, h, z1], [x1, h, z1], [x1, ridge, rf.z], [x0, ridge, rf.z]], roofC, c, Object.assign({ bias: -0.3 }, fo));
      face([[x0, h, z0], [x0, h, z1], [x0, ridge, rf.z]], wall, c, fo);
      face([[x1, h, z0], [x1, h, z1], [x1, ridge, rf.z]], wall, c, fo);
      for (let k = 1; k < 5; k++) {
        const x = x0 + (x1 - x0) * k / 5, sc = off ? "rgba(60,70,90,.25)" : "rgba(40,80,150,.35)";
        line([x, h + 0.05, z0], [x, ridge + 0.05, rf.z], sc, 0.8);
        line([x, h + 0.05, z1], [x, ridge + 0.05, rf.z], sc, 0.8);
      }
      rf.ridgeTop = [rf.x, ridge + 2.5, rf.z];
    }
    function groundAt(x, z, tankR, tankH) {
      for (const rf of L.roofs) if (Math.abs(x - rf.x) < rf.w / 2 && Math.abs(z - rf.z) < rf.d / 2) return rf.h + rf.d * 0.18 * (1 - Math.abs(z - rf.z) / (rf.d / 2));
      for (let j = 0; j < L.tanks.length; j++) { const t = L.tanks[j]; if (t.r && Math.hypot(x - t.x, z - t.z) < t.r) return t.h || TANK_H; }
      return 0;
    }
    function tank(t, o) {
      o = o || {};
      const pop = o.pop == null ? 1 : o.pop, r = (o.r || TANK_R) * pop, h = (o.h || TANK_H) * pop, lv = h * Math.max(0, Math.min(1, o.level || 0));
      t.r = r; t.h = h;
      if (o.ghost) {                                                           // candidate site, not built
        ring(t.x, 0.15, t.z, r, "rgba(235,245,255,.75)", 1.4, 0, true);
        ring(t.x, 0.15, t.z, r * 0.55, "rgba(235,245,255,.35)", 1, 0, true);
        t.r = 0; t.top = [t.x, 3, t.z]; return;
      }
      const S = 20, c = [t.x, h / 2, t.z], tag = o.tag, band = o.band ? hex(o.band) : null;
      const at = (k, y) => [t.x + r * Math.cos(k / S * 2 * Math.PI), y, t.z + r * Math.sin(k / S * 2 * Math.PI)];
      for (let k = 0; k < S; k++) {
        if (lv > 0.01) face([at(k, 0), at(k + 1, 0), at(k + 1, lv), at(k, lv)], C.WATER, c, { tag, stroke: "rgba(30,90,170,.25)" });
        face([at(k, lv), at(k + 1, lv), at(k + 1, h), at(k, h)], o.hot ? [255, 236, 190] : C.TANK, c, { tag, stroke: "rgba(30,90,170,.18)" });
        if (band) face([at(k, h * 0.9), at(k + 1, h * 0.9), at(k + 1, h), at(k, h)], band, c, { tag, stroke: "rgba(0,0,0,0)", bias: -0.05 });
      }
      const top = []; for (let k = 0; k < S; k++) top.push(at(k, h));
      face(top, [214, 228, 246], c, { tag });
      if (lv > 0.01) for (let k = 0; k < S; k += 2) line(at(k, lv), at(k + 1, lv), "rgba(255,255,255,.9)", 1.2);
      t.top = [t.x, h + 3, t.z];
    }
    function edgePoint(rf, tx, tz) {
      const dx = tx - rf.x, dz = tz - rf.z, s = Math.min(Math.abs((rf.w / 2) / (dx || 1e-6)), Math.abs((rf.d / 2) / (dz || 1e-6)));
      return [rf.x + dx * s, rf.z + dz * s];
    }
    function pipe(rf, tk, o) {
      o = o || {};
      const grow = o.grow == null ? 1 : o.grow, tr = tk.r || TANK_R, [sx, sz] = edgePoint(rf, tk.x, tk.z);
      const dx = tk.x - sx, dz = tk.z - sz, Lh = Math.hypot(dx, dz) || 1, ux_ = dx / Lh, uz = dz / Lh;
      const len = Math.max(0, Lh - tr) * grow;
      if (len < 0.5) return null;
      const px = -uz * 0.45, pz = ux_ * 0.45, bx = sx + ux_ * len, bz = sz + uz * len, c = [(sx + bx) / 2, 0.5, (sz + bz) / 2];
      const col = o.color ? hex(o.color) : C.PIPE, p = (x, z, y) => [x, y, z];
      [[p(sx + px, sz + pz, 0.1), p(bx + px, bz + pz, 0.1), p(bx + px, bz + pz, 0.9), p(sx + px, sz + pz, 0.9)],
       [p(sx - px, sz - pz, 0.1), p(bx - px, bz - pz, 0.1), p(bx - px, bz - pz, 0.9), p(sx - px, sz - pz, 0.9)],
       [p(sx + px, sz + pz, 0.9), p(bx + px, bz + pz, 0.9), p(bx - px, bz - pz, 0.9), p(sx - px, sz - pz, 0.9)]]
        .forEach((q) => face(q, col, c, { stroke: "rgba(30,90,170,.3)", tag: o.tag }));
      if (o.flow > 0.02 && grow >= 1) for (let k = 0; k < 3; k++) {
        const f = ((o.t * 0.35 + k / 3 + rf.area * 0.001) % 1);
        dotAt([sx + ux_ * len * f, 1.15, sz + uz * len * f], 0.55, `rgba(225,242,255,${Math.min(1, o.flow)})`);
      }
      return [(sx + bx) / 2, 1.2, (sz + bz) / 2];
    }
    function slab(grow) {
      grow = grow == null ? 1 : grow;
      box(L.minX, -1.5 * grow, L.minZ, L.maxX, 0, L.maxZ, C.SLAB, { stroke: "rgba(255,255,255,.55)", bias: 1e4 });
    }
    function sketch(a) {                                                       // blueprint corner brackets + dimension line
      if (a <= 0.01) return;
      const wc = `rgba(235,245,255,${0.55 * a})`;
      [[L.minX, L.minZ], [L.maxX, L.minZ], [L.maxX, L.maxZ], [L.minX, L.maxZ]].forEach(([x, z]) => {
        line([x, 0, z], [x, 14 * a, z], wc, 1);
        line([x, 14 * a, z], [x + Math.sign(-x) * 4, 14 * a, z], wc, 1);
        line([x, 14 * a, z], [x, 14 * a, z + Math.sign(-z) * 4], wc, 1);
      });
      const dz = L.maxZ + 6;
      line([L.minX, 0, dz], [L.maxX, 0, dz], wc, 1);
      line([L.minX, 0, dz - 2], [L.minX, 0, dz + 2], wc, 1); line([L.maxX, 0, dz - 2], [L.maxX, 0, dz + 2], wc, 1);
    }

    /* rain particles */
    const drops = [], splashes = [], rr = rng(11);
    for (let i = 0; i < 300; i++) drops.push({ x: L.minX + rr() * (L.maxX - L.minX), y: rr() * 60, z: L.minZ + rr() * (L.maxZ - L.minZ), v: 0.6 + rr() * 0.5 });
    function rain(intensity, dt) {
      const active = Math.round(drops.length * Math.max(0, Math.min(1, intensity)));
      for (let i = 0; i < active; i++) {
        const d = drops[i];
        d.y -= d.v * dt * 60;
        const gy = groundAt(d.x, d.z);
        if (d.y < gy) {
          if (splashes.length < 140 && Math.random() < 0.5) splashes.push({ x: d.x, y: gy + 0.2, z: d.z, life: 1 });
          d.y = 45 + Math.random() * 20; d.x = L.minX + Math.random() * (L.maxX - L.minX); d.z = L.minZ + Math.random() * (L.maxZ - L.minZ);
        }
        line([d.x, d.y, d.z], [d.x - 0.3, d.y + 2.6, d.z], "rgba(215,235,255,.7)", 1);
      }
      for (let i = splashes.length - 1; i >= 0; i--) {
        const s = splashes[i]; s.life -= dt * 3;
        if (s.life <= 0) { splashes.splice(i, 1); continue; }
        dotAt([s.x, s.y, s.z], 0.35 * (1.6 - s.life), `rgba(230,244,255,${s.life * 0.8})`);
      }
    }
    function spill(t, amount, time) {                                          // overflow running down a tank
      if (!t.r || amount <= 0) return;
      for (let k = 0; k < 6; k++) {
        const f = (time * 1.2 + k / 6) % 1, a = 0.6 + k * 0.9;
        dotAt([t.x + (t.r + 0.4 + f * 2) * Math.cos(a), t.h * (1 - f), t.z + (t.r + 0.4 + f * 2) * Math.sin(a)], 0.5, `rgba(200,232,255,${1 - f})`);
      }
    }

    /* interaction */
    cv.addEventListener("pointerdown", (e) => { dragging = true; lastX = e.clientX; lastY = e.clientY; cv.setPointerCapture(e.pointerId); });
    cv.addEventListener("pointermove", (e) => {
      const b = cv.getBoundingClientRect(); mouse = [e.clientX - b.left, e.clientY - b.top];
      if (dragging) {
        yaw -= (e.clientX - lastX) * 0.008; pitch = Math.max(0.22, Math.min(1.25, pitch + (e.clientY - lastY) * 0.005));
        lastX = e.clientX; lastY = e.clientY; idleSince = performance.now();
      }
      if (!running()) render(performance.now());
    });
    const end = () => { dragging = false; idleSince = performance.now(); };
    cv.addEventListener("pointerup", end); cv.addEventListener("pointercancel", end);
    cv.addEventListener("pointerleave", () => { mouse = null; if (!running()) render(performance.now()); });
    function inPoly(pt, P) {
      let c = false;
      for (let i = 0, j = P.length - 1; i < P.length; j = i++)
        if ((P[i][1] > pt[1]) !== (P[j][1] > pt[1]) && pt[0] < (P[j][0] - P[i][0]) * (pt[1] - P[i][1]) / (P[j][1] - P[i][1]) + P[i][0]) c = !c;
      return c;
    }
    function pick() {
      if (!mouse || dragging) return null;
      let best = null, bz = Infinity;
      for (const it of items) if (it.kind === "f" && it.tag && it.z < bz && inPoly(mouse, it.P)) { best = it.tag; bz = it.z; }
      return best;
    }

    /* frame */
    const t0 = performance.now();
    let lastT = t0;
    const S = { proj, face, box, line, dot: dotAt, label, ring, building, tank, pipe, slab, sketch, rain, spill, ease, still,
                get hover() { return hover; }, get W() { return W; }, get H() { return H; } };
    function render(now) {
      const t = (now - t0) / 1000, dt = Math.min(0.05, Math.max(0, (now - lastT) / 1000)); lastT = now;
      if (opt.autoSpin !== false && !still && !dragging && now - idleSince > 2500) yaw += dt * (opt.spin || 0.12);
      setCamera();
      ctx.clearRect(0, 0, W, H);
      const intro = still || opt.noIntro ? 99 : t;
      const g = proj([0, 0, 0]), gl = ctx.createRadialGradient(g[0], g[1], 10, g[0], g[1], Math.min(W, H) * 0.75);
      gl.addColorStop(0, "rgba(120,180,255,.3)"); gl.addColorStop(1, "rgba(120,180,255,0)");
      ctx.fillStyle = gl; ctx.fillRect(0, 0, W, H);
      ctx.lineWidth = 1;
      const step = 10, gx = Math.ceil(L.R * 1.6 / step) * step;
      for (let v = -gx; v <= gx; v += step) {
        ctx.strokeStyle = `rgba(190,220,255,${Math.max(0, 1 - Math.abs(v) / gx) * 0.22 * ease(intro / 0.8)})`;
        let A = proj([v, -1.6, -gx]), B = proj([v, -1.6, gx]);
        ctx.beginPath(); ctx.moveTo(A[0], A[1]); ctx.lineTo(B[0], B[1]); ctx.stroke();
        A = proj([-gx, -1.6, v]); B = proj([gx, -1.6, v]);
        ctx.beginPath(); ctx.moveTo(A[0], A[1]); ctx.lineTo(B[0], B[1]); ctx.stroke();
      }
      items = []; labels = [];
      opt.draw(S, t, dt, intro);
      items.sort((a, b) => b.z - a.z);
      ctx.lineJoin = "round";
      for (const it of items) {
        if (it.kind === "f") {
          ctx.globalAlpha = it.alpha;
          ctx.beginPath(); ctx.moveTo(it.P[0][0], it.P[0][1]);
          for (let k = 1; k < it.P.length; k++) ctx.lineTo(it.P[k][0], it.P[k][1]);
          ctx.closePath(); ctx.fillStyle = it.fill; ctx.fill();
          ctx.strokeStyle = it.stroke; ctx.lineWidth = 0.8; ctx.stroke();
          ctx.globalAlpha = 1;
        } else if (it.kind === "l") {
          ctx.strokeStyle = it.color; ctx.lineWidth = it.width;
          ctx.beginPath(); ctx.moveTo(it.A[0], it.A[1]); ctx.lineTo(it.B[0], it.B[1]); ctx.stroke();
        } else {
          ctx.fillStyle = it.color; ctx.beginPath(); ctx.arc(it.P[0], it.P[1], Math.max(0.6, it.r), 0, 2 * Math.PI); ctx.fill();
        }
      }
      ctx.textAlign = "center";
      for (const lb of labels) {
        const p = proj(lb.p);
        ctx.globalAlpha = lb.o.alpha == null ? 1 : lb.o.alpha;
        ctx.font = lb.o.font || "600 11px system-ui, -apple-system, 'Segoe UI', sans-serif";
        const lines = String(lb.text).split("\n");
        lines.forEach((tx, i) => {
          const y = p[1] + (i - lines.length + 1) * 13;
          ctx.lineWidth = 3; ctx.strokeStyle = "rgba(10,40,90,.8)"; ctx.strokeText(tx, p[0], y);
          ctx.fillStyle = i === 0 ? (lb.o.color || "#FFFFFF") : "#D6E8FF"; ctx.fillText(tx, p[0], y);
        });
        ctx.globalAlpha = 1;
      }
      hover = pick();
      cv.style.cursor = dragging ? "grabbing" : hover ? "pointer" : "grab";
      if (tip) {
        const info = hover && opt.tipFor ? opt.tipFor(hover) : null;
        if (!info) tip.hidden = true;
        else {
          tip.innerHTML = info.html; tip.hidden = false;
          const at = proj(info.at);
          tip.style.left = Math.max(8, Math.min(W - tip.offsetWidth - 8, at[0] - tip.offsetWidth / 2)) + "px";
          tip.style.top = Math.max(8, at[1] - tip.offsetHeight - 14) + "px";
        }
      }
    }
    let visible = true, raf = 0;
    const running = () => !still;
    function loop(now) { raf = 0; render(now); if (!still && visible && !document.hidden) raf = requestAnimationFrame(loop); }
    function kick() { if (!still && !raf && visible && !document.hidden) { lastT = performance.now(); raf = requestAnimationFrame(loop); } }
    if ("IntersectionObserver" in window) new IntersectionObserver((es) => { visible = es[0].isIntersecting; kick(); }).observe(stage);
    document.addEventListener("visibilitychange", kick);
    window.addEventListener("resize", () => { resize(); if (still) render(performance.now()); });
    resize();
    if (still) render(performance.now()); else kick();
    return { redraw: () => { if (still || !raf) render(performance.now()); }, resize: () => { resize(); render(performance.now()); } };
  }

  return { layout, scene, ease, TANK_R, TANK_H };
})();
