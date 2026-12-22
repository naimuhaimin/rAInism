/* Interactive rain behind the page (login and every page inside the system).
   <canvas id="rain" data-intensity="strong|soft"> : strong on the login page, soft inside so data stays readable.
   Mouse left/right of centre steers the wind; the cursor is an umbrella (drops that reach it splash);
   a click on the background makes a splash with ripples. prefers-reduced-motion: one still frame. */
(function () {
  "use strict";
  const cv = document.getElementById("rain");
  if (!cv) return;
  const ctx = cv.getContext("2d");
  const soft = cv.dataset.intensity === "soft";
  const DENSITY = soft ? 9000 : 4200, MAX = soft ? 180 : 420, ALPHA = soft ? 0.55 : 1;
  const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  let W = 0, H = 0, drops = [], splashes = [], ripples = [];
  const mouse = { x: -999, y: -999, on: false };
  let wind = 0, windTarget = 0;
  const UMBRELLA = soft ? 55 : 70;

  function resize() {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    W = window.innerWidth; H = window.innerHeight;
    cv.width = W * dpr; cv.height = H * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    drops = Array.from({ length: Math.round(Math.min(MAX, W * H / DENSITY)) }, () => newDrop(true));
  }
  function newDrop(anywhere) {
    const z = Math.random();
    return { x: Math.random() * (W + 200) - 100, y: anywhere ? Math.random() * H : -20 - Math.random() * 120,
             len: 10 + z * 18, v: 7 + z * 11, w: 0.6 + z * 1.2, a: (0.25 + z * 0.5) * ALPHA, z };
  }
  function splash(x, y, n, power) {
    for (let i = 0; i < n; i++) {
      const ang = -Math.PI * (0.1 + 0.8 * Math.random()), sp = (1.5 + Math.random() * 3) * power;
      splashes.push({ x, y, vx: Math.cos(ang) * sp, vy: Math.sin(ang) * sp, life: 1 });
    }
  }
  function step() {
    wind += (windTarget - wind) * 0.05;
    ctx.clearRect(0, 0, W, H);
    ctx.lineCap = "round";
    for (const d of drops) {
      d.x += wind * (0.4 + d.z); d.y += d.v;
      if (mouse.on) {
        const dx = d.x - mouse.x, dy = d.y - mouse.y;
        if (dy < 0 && dx * dx + dy * dy < UMBRELLA * UMBRELLA && d.z > 0.3) {
          splash(d.x, d.y, 2, 0.7); Object.assign(d, newDrop(false)); continue;
        }
      }
      if (d.y > H - 4) {
        if (d.z > 0.55 && Math.random() < 0.35) ripples.push({ x: d.x, y: H - 6 - Math.random() * 18, r: 1, life: 1 });
        Object.assign(d, newDrop(false));
      }
      if (d.x < -120) d.x += W + 200; else if (d.x > W + 120) d.x -= W + 200;
      ctx.strokeStyle = `rgba(200, 225, 255, ${d.a})`;
      ctx.lineWidth = d.w;
      ctx.beginPath(); ctx.moveTo(d.x, d.y); ctx.lineTo(d.x - wind * (0.4 + d.z) * 1.6, d.y - d.len); ctx.stroke();
    }
    ctx.fillStyle = "rgba(220, 236, 255, 0.85)";
    splashes = splashes.filter((s) => (s.life -= 0.035) > 0);
    for (const s of splashes) {
      s.x += s.vx; s.y += s.vy; s.vy += 0.18;
      ctx.globalAlpha = s.life * ALPHA;
      ctx.beginPath(); ctx.arc(s.x, s.y, 1.4, 0, Math.PI * 2); ctx.fill();
    }
    ctx.globalAlpha = 1;
    ripples = ripples.filter((r) => (r.life -= 0.02) > 0);
    for (const r of ripples) {
      r.r += 0.8;
      ctx.strokeStyle = `rgba(200, 225, 255, ${0.5 * r.life * ALPHA})`;
      ctx.lineWidth = 1;
      ctx.beginPath(); ctx.ellipse(r.x, r.y, r.r * 2.2, r.r * 0.6, 0, 0, Math.PI * 2); ctx.stroke();
    }
    if (mouse.on) {
      ctx.strokeStyle = `rgba(255, 255, 255, ${0.18 * ALPHA})`;
      ctx.lineWidth = 2;
      ctx.beginPath(); ctx.arc(mouse.x, mouse.y, UMBRELLA, Math.PI, 2 * Math.PI); ctx.stroke();
    }
    requestAnimationFrame(step);
  }
  window.addEventListener("resize", resize);
  window.addEventListener("mousemove", (e) => {
    mouse.x = e.clientX; mouse.y = e.clientY; mouse.on = true;
    windTarget = ((e.clientX / W) - 0.5) * 8;
  });
  document.addEventListener("mouseleave", () => { mouse.on = false; windTarget = 0; });
  cv.addEventListener("click", (e) => {
    splash(e.clientX, e.clientY, 26, 1.6);
    for (let i = 0; i < 3; i++) ripples.push({ x: e.clientX, y: e.clientY, r: 2 + i * 6, life: 1 });
  });
  resize();
  if (still) {
    for (const d of drops) {
      ctx.strokeStyle = `rgba(200,225,255,${d.a * 0.6})`; ctx.lineWidth = d.w;
      ctx.beginPath(); ctx.moveTo(d.x, d.y); ctx.lineTo(d.x, d.y - d.len); ctx.stroke();
    }
  } else {
    requestAnimationFrame(step);
  }
})();
