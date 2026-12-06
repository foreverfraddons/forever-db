// Animated backgrounds: small, quiet particle scenes drawn on one canvas behind the pages.
// Original drawings (dots and glows) - no game art. Paused when the window is hidden; a single still
// frame when the system asks for reduced motion.
"use strict";
(function () {
  const canvas = document.getElementById("fx");
  const ctx = canvas.getContext("2d");
  let kind = "none", parts = [], raf = 0, last = 0, W = 0, H = 0;
  const still = window.matchMedia("(prefers-reduced-motion: reduce)");
  const rnd = (a, b) => a + Math.random() * (b - a);
  const accent = () => getComputedStyle(document.documentElement).getPropertyValue("--mint").trim() || "#7ef0cf";

  const SCENES = {
    embers: { n: 70, make: (first) => ({ x: rnd(0, W), y: first ? rnd(0, H) : H + 10, r: rnd(0.8, 2.4), vx: rnd(-8, 8), vy: rnd(-46, -16), life: rnd(0, 6.3), hue: rnd(14, 42) }),
      step: (p, dt) => { p.x += (p.vx + Math.sin(p.life * 1.7) * 10) * dt; p.y += p.vy * dt; p.life += dt; return p.y > -12; },
      draw: (p) => { const a = 0.35 + 0.3 * Math.sin(p.life * 5); glow(p.x, p.y, p.r * 3.2, `hsla(${p.hue}, 100%, 60%, ${a * 0.35})`); dot(p.x, p.y, p.r, `hsla(${p.hue}, 100%, 70%, ${a + 0.2})`); } },
    snow: { n: 110, make: (first) => ({ x: rnd(0, W), y: first ? rnd(0, H) : -10, r: rnd(0.8, 2.6), vy: rnd(14, 44), sway: rnd(6, 22), life: rnd(0, 6.3) }),
      step: (p, dt) => { p.life += dt; p.y += p.vy * dt; p.x += Math.sin(p.life * 0.9) * p.sway * dt; return p.y < H + 12; },
      draw: (p) => dot(p.x, p.y, p.r, `rgba(235, 244, 255, ${0.25 + p.r * 0.16})`) },
    fireflies: { n: 34, make: () => ({ x: rnd(0, W), y: rnd(0, H), r: rnd(1.2, 2.4), a: rnd(0, 6.3), sp: rnd(6, 16), life: rnd(0, 6.3), ttl: 1e9 }),
      step: (p, dt) => { p.life += dt; p.a += rnd(-0.6, 0.6) * dt * 3; p.x += Math.cos(p.a) * p.sp * dt; p.y += Math.sin(p.a) * p.sp * dt;
        if (p.x < -20) p.x = W + 20; if (p.x > W + 20) p.x = -20; if (p.y < -20) p.y = H + 20; if (p.y > H + 20) p.y = -20; return true; },
      draw: (p, c) => { const a = 0.5 + 0.5 * Math.sin(p.life * 1.6); ctx.globalAlpha = 0.12 + a * 0.28; glow(p.x, p.y, p.r * 7, c); ctx.globalAlpha = 0.35 + a * 0.6; dot(p.x, p.y, p.r, c); ctx.globalAlpha = 1; } },
    starlight: { n: 150, make: () => ({ x: rnd(0, W), y: rnd(0, H), r: rnd(0.5, 1.6), life: rnd(0, 6.3), tw: rnd(0.5, 2.2), vx: rnd(1, 4) }),
      step: (p, dt) => { p.life += dt; p.x -= p.vx * dt; if (p.x < -5) p.x = W + 5; return true; },
      draw: (p) => dot(p.x, p.y, p.r, `rgba(226, 236, 255, ${0.18 + 0.5 * Math.abs(Math.sin(p.life * p.tw))})`) },
  };
  function dot(x, y, r, color) { ctx.fillStyle = color; ctx.beginPath(); ctx.arc(x, y, r, 0, 6.283); ctx.fill(); }
  function glow(x, y, r, color) { const g = ctx.createRadialGradient(x, y, 0, x, y, r); g.addColorStop(0, color); g.addColorStop(1, "transparent"); ctx.fillStyle = g; ctx.beginPath(); ctx.arc(x, y, r, 0, 6.283); ctx.fill(); }

  function size() {
    const d = Math.min(2, window.devicePixelRatio || 1);
    W = canvas.clientWidth; H = canvas.clientHeight;
    canvas.width = Math.round(W * d); canvas.height = Math.round(H * d);
    ctx.setTransform(d, 0, 0, d, 0, 0);
  }
  function frame(t) {
    const scene = SCENES[kind];
    if (!scene) return;
    const dt = Math.min(0.05, (t - last) / 1000 || 0.016); last = t;
    ctx.clearRect(0, 0, W, H);
    const c = accent();
    for (let i = 0; i < parts.length; i++) {
      if (!scene.step(parts[i], dt)) parts[i] = scene.make(false);
      scene.draw(parts[i], c);
    }
    if (!still.matches && !document.hidden) raf = requestAnimationFrame(frame);
  }
  function start() {
    cancelAnimationFrame(raf);
    size();
    ctx.clearRect(0, 0, W, H);
    const scene = SCENES[kind];
    canvas.hidden = !scene;
    if (!scene) return;
    parts = Array.from({ length: Math.round(scene.n * Math.min(1.6, (W * H) / 900000)) }, () => scene.make(true));
    last = performance.now();
    raf = requestAnimationFrame(frame);
  }
  window.addEventListener("resize", () => { if (SCENES[kind]) start(); });
  document.addEventListener("visibilitychange", () => { if (!document.hidden && SCENES[kind]) { last = performance.now(); cancelAnimationFrame(raf); raf = requestAnimationFrame(frame); } });
  window.FX = { set(name) { name = SCENES[name] ? name : "none"; if (name !== kind) { kind = name; start(); } }, names: Object.keys(SCENES), running: () => kind };
})();
