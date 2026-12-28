"use strict";
// Hearts, comments and shares that float up around the last post. Decoration only.
const effects = (() => {
  const canvas = document.querySelector("#sky"), draw = canvas.getContext("2d");
  const calm = matchMedia("(prefers-reduced-motion: reduce)");
  const heart = new Path2D("M12 21C5 15.5 2 12 2 8.2 2 5.3 4.2 3 7 3c2 0 3.8 1.1 5 3 1.2-1.9 3-3 5-3 2.8 0 5 2.3 5 5.2 0 3.8-3 7.3-10 12.8z");
  const bubble = new Path2D("M21 11.5a8.5 8.5 0 0 1-12.6 7.4L3 20.500l1.7-5A8.5 8.5 0 1 1 21 11.5z");
  const plane = new Path2D("M22 2 11 13 2 9zM22 2l-7 20-4-9z");
  const reds = ["#ff3b26", "#d92a18", "#ff7a68"];
  const pick = (list) => list[Math.floor(Math.random() * list.length)];
  const between = (low, high) => low + Math.random() * (high - low);
  let bits = [], source = null, last = 0, nextBit = 0, frame = 0;

  function add(x, y, fast) {
    const kind = Math.random();
    const angle = between(0, Math.PI * 2), speed = between(120, 520);
    bits.push({
      x, y, age: 0, life: fast ? between(1, 1.9) : between(2.6, 4.2),
      vx: fast ? Math.cos(angle) * speed : between(-14, 14),
      vy: fast ? Math.sin(angle) * speed - 220 : between(-130, -75),
      pull: fast ? 620 : 0, sway: fast ? 0 : between(12, 34), phase: between(0, 6),
      size: between(14, fast ? 34 : 28), turn: between(-.5, .5), spin: fast ? between(-4, 4) : between(-.4, .4),
      shape: kind < .7 ? heart : kind < .86 ? bubble : plane, color: kind < .7 ? pick(reds) : "#fff",
    });
  }

  function step(now) {
    const time = Math.min((now - last) / 1000, .05);
    last = now;
    const scale = Math.min(window.devicePixelRatio || 1, 2), wide = Math.round(innerWidth * scale), high = Math.round(innerHeight * scale);
    if (canvas.width !== wide || canvas.height !== high) { canvas.width = wide; canvas.height = high; }
    draw.setTransform(scale, 0, 0, scale, 0, 0);
    draw.clearRect(0, 0, innerWidth, innerHeight);
    const live = source && !source.closest("[hidden]");
    if (live && now > nextBit) {
      const box = source.getBoundingClientRect();
      add(between(box.left, box.right), box.bottom, false);
      nextBit = now + between(140, 420);
    }
    bits = bits.filter((b) => (b.age += time) < b.life);
    for (const b of bits) {
      b.vy += b.pull * time;
      b.x += b.vx * time;
      b.y += b.vy * time;
      b.turn += b.spin * time;
      const part = b.age / b.life, size = b.size * Math.min(1, b.age * 6) / 24;
      draw.save();
      draw.globalAlpha = part < .6 ? 1 : (1 - part) / .4;
      draw.translate(b.x + Math.sin(b.phase + b.age * 2.4) * b.sway, b.y);
      draw.rotate(b.turn);
      draw.scale(size, size);
      draw.translate(-12, -12);
      draw.fillStyle = b.color;
      draw.fill(b.shape);
      draw.restore();
    }
    frame = live || bits.length ? requestAnimationFrame(step) : 0;
  }

  function run() {
    if (frame || calm.matches) return;
    last = performance.now();
    frame = requestAnimationFrame(step);
  }

  return {
    float(element) { source = element; run(); },
    burst(x, y, amount = 34) {
      if (calm.matches) return;
      for (let n = 0; n < amount; n++) add(x, y, true);
      run();
    },
  };
})();
