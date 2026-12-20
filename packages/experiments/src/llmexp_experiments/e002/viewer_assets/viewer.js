(() => {
  "use strict";
  const D = JSON.parse(document.getElementById("data").textContent);
  const $ = (id) => document.getElementById(id);
  const RM = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const STEP_S = 1.6, GLIDE = 0.7, PATH_DEPTH = 24, PATH_SHOWN = 6;
  const ICON = {
    first: '<circle cx="8" cy="8" r="4.2"/>', better: '<path class="fill" d="M8 3l5 8H3z"/>', worse: '<path class="fill" d="M8 13L3 5h10z"/>',
    same: '<path d="M3.5 6h9M3.5 10h9"/>', rule: '<path d="M8 2.5l6 10.5H2z"/><path d="M8 6.5v3.2M8 11.4v.4"/>',
    none: '<path d="M4 4l8 8M12 4l-8 8"/>', end: '<rect class="fill" x="4" y="4" width="8" height="8" rx="1"/>',
    talk: '<circle class="fill" cx="4" cy="8" r="1.3"/><circle class="fill" cx="8" cy="8" r="1.3"/><circle class="fill" cx="12" cy="8" r="1.3"/>',
    summary: '<rect x="3.5" y="2.5" width="9" height="11" rx="1"/><path d="M5.5 6h5M5.5 8.5h5M5.5 11h3"/>'
  };
  const WORD = { first: "First result", better: "Better", worse: "Worse", same: "Same", rule: "Broke a rule", none: "No result", end: "Ended", talk: "Replied",
    summary: "Framework summary" };
  const S = { ep: null, t: 1, playing: false, speed: 1, active: -2, code: false, layers: { curve: true, paths: true }, ghosts: { before: 3 },
    view: { cx: 0, cy: 0, z: 1 }, hover: -1, dirty: true, drag: null, last: 0 };
  let C = {};

  const clamp = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v));
  const ease = (u) => (u < 0.5 ? 4 * u * u * u : 1 - Math.pow(-2 * u + 2, 3) / 2);
  const hex = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
  const mix = (a, b, u) => { const x = hex(a), y = hex(b); return `rgb(${x.map((v, i) => Math.round(v + (y[i] - v) * u)).join(",")})`; };
  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; };
  const svg = (o) => `<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">${ICON[o]}</svg>`;

  function chip(o, word) {
    const c = el("span", "chip " + o); c.dataset.o = o; c.innerHTML = svg(o); c.append(document.createTextNode(word || WORD[o])); return c;
  }
  function readColors() {
    const cs = getComputedStyle(document.documentElement), g = (n) => cs.getPropertyValue(n).trim();
    C = { pt: g("--pt"), old: g("--trail-old"), neu: g("--trail-new"), path: g("--path"), curve: g("--curve"), dom: g("--domain"),
      domFill: g("--domain-fill"), surf: g("--surface"), warn: g("--warn"), crit: g("--crit"), accent: g("--accent-ink"), ink2: g("--ink-2"),
      ink3: g("--ink-3"), line: g("--line"), line2: g("--line-2"), o: { better: g("--good"), worse: g("--serious"), same: g("--slate"),
      first: g("--accent"), rule: g("--warn"), none: g("--crit"), end: g("--end"), talk: g("--slate"), summary: g("--summary") } };
    S.dirty = true;
  }

  // ---------- episode preparation ----------
  function stepOutcome(s) {
    if (s.summary) return "summary";
    if (s.calls.length) return s.calls[s.calls.length - 1].outcome;
    return s.end ? "end" : "talk";
  }
  function action(s) {
    if (s.summary) return s.summary.discarded ? "Summary reply discarded" : "Wrote a summary for the framework";
    if (!s.calls.length) return s.end || "Replied without using the tool";
    if (s.calls.length > 1) return `Made ${s.calls.length} tool calls in one reply`;
    return s.calls[0].code ? "Submitted code" : "Made a tool call that could not run";
  }
  function prep(e) {
    if (e._p) return e;
    e.steps.forEach((s) => { s.o = stepOutcome(s); s.best = s.calls.some((c) => c.best); s.newCloud = s.calls.some((c) => c.cloud != null);
      s.cloud0 = s.newCloud ? Math.min(...s.calls.filter((c) => c.cloud != null).map((c) => c.cloud)) : -1; });
    e.lossPts = [];
    e.steps.forEach((s, k) => { const c = [...s.calls].reverse().find((x) => x.loss != null); if (c) e.lossPts.push({ k, loss: c.loss, o: c.outcome }); });
    let x0 = -1, x1 = 1, y0 = -1, y1 = 1;
    e.clouds.forEach((c) => c.p.forEach(([x, y]) => { if (Math.abs(x) < 3 && Math.abs(y) < 3) { x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); } }));
    e.box = { cx: (x0 + x1) / 2, cy: (y0 + y1) / 2, ext: Math.max(x1 - x0, y1 - y0) * 1.08 };
    e.gone = e.clouds.map((c, i) => { if (!i) return []; const used = new Set(e.match[i]); return e.clouds[i - 1].p.map((_, j) => j).filter((j) => !used.has(j)); });
    e._p = true;
    return e;
  }

  // ---------- geometry ----------
  const cv = $("cv"), ctx = cv.getContext("2d");
  let W = 0, H = 0, DPR = 1;
  function resize() {
    const r = cv.getBoundingClientRect(); DPR = window.devicePixelRatio || 1; W = r.width; H = r.height;
    cv.width = Math.max(1, Math.round(W * DPR)); cv.height = Math.max(1, Math.round(H * DPR));
    if (S.ep) draw(); S.dirty = true; // a resized canvas is blank: repaint in the same task
  }
  new ResizeObserver(resize).observe(cv);
  const TOP = 44; let BOTTOM = 14;
  function scale() { return (Math.min(W - 40, H - TOP - BOTTOM) / S.ep.box.ext) * S.view.z; }
  function P(x, y, sc) { return [W / 2 + (x - S.view.cx) * sc, TOP + (H - TOP - BOTTOM) / 2 - (y - S.view.cy) * sc]; }
  function resetView() { S.view = { cx: S.ep.box.cx, cy: S.ep.box.cy, z: 1 }; S.dirty = true; }

  // ---------- time ----------
  function frameState() {
    const e = S.ep, k = Math.min(e.steps.length - 1, Math.ceil(S.t - 1e-9) - 1);
    const B = k >= 0 ? e.steps[k].cloud : -1, A = k >= 1 ? e.steps[k - 1].cloud : -1;
    if (B < 0 || B === A) return { k, A, B, g: 1, moving: false };
    const raw = RM ? 1 : clamp((S.t - k) / GLIDE);
    const s0 = A >= 0 ? A : e.steps[k].cloud0, n = B - s0;
    if (n <= 0) return { k, A: -1, B, g: ease(raw), moving: true }; // first cloud appears
    // several clouds in one reply: glide through each in submission order (matching pairs consecutive clouds)
    const pos = raw * n, seg = Math.min(n - 1, Math.floor(pos));
    return { k, A: s0 + seg, B: s0 + seg + 1, g: ease(pos - seg), moving: true };
  }
  function posAt(fr, j) {
    const e = S.ep, b = e.clouds[fr.B].p[j];
    if (!fr.moving || fr.A < 0 || fr.g >= 1) return b; // settled: the submitted coordinates, exactly
    const m = e.match[fr.B][j];
    if (m < 0) return b;
    const a = e.clouds[fr.A].p[m];
    return [a[0] + (b[0] - a[0]) * fr.g, a[1] + (b[1] - a[1]) * fr.g];
  }
  function chain(fr, j) {
    const e = S.ep, out = [posAt(fr, j)];
    let c = fr.B, i = j;
    for (let d = 0; d < PATH_DEPTH && c > 0; d++) {
      const m = e.match[c][i];
      if (m < 0) break;
      c -= 1; i = m;
      out.push(e.clouds[c].p[i]);
    }
    return out; // newest first
  }

  // ---------- drawing ----------
  function dots(list, r, color, alpha) {
    if (!list.length) return;
    ctx.globalAlpha = alpha; ctx.fillStyle = color; ctx.beginPath();
    for (const [X, Y] of list) { ctx.moveTo(X + r, Y); ctx.arc(X, Y, r, 0, 6.2832); }
    ctx.fill(); ctx.globalAlpha = 1;
  }
  const BG = { key: null, c: document.createElement("canvas") };
  function draw() {
    const e = S.ep; if (!W || !H) return;
    const sc = scale();
    const key = [W, H, DPR, S.view.cx, S.view.cy, S.view.z, BOTTOM, C.curve, C.domFill, S.layers.curve, e.id].join("|");
    if (BG.key !== key) {
      BG.key = key; BG.c.width = cv.width; BG.c.height = cv.height;
      const b = BG.c.getContext("2d"); b.setTransform(DPR, 0, 0, DPR, 0, 0);
      const [dx0, dy0] = P(-1, 1, sc), [dx1, dy1] = P(1, -1, sc);
      b.fillStyle = C.domFill; b.fillRect(dx0, dy0, dx1 - dx0, dy1 - dy0);
      b.strokeStyle = C.dom; b.lineWidth = 1; b.strokeRect(Math.round(dx0) + .5, Math.round(dy0) + .5, Math.round(dx1 - dx0), Math.round(dy1 - dy0));
      if (S.layers.curve) {
        b.strokeStyle = C.curve; b.lineWidth = 2; b.lineJoin = "round"; b.globalAlpha = .85;
        for (const line of e.contour) { b.beginPath(); line.forEach(([x, y], i) => { const [X, Y] = P(x, y, sc); i ? b.lineTo(X, Y) : b.moveTo(X, Y); }); b.stroke(); }
      }
    }
    ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.clearRect(0, 0, cv.width, cv.height); ctx.drawImage(BG.c, 0, 0);
    ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
    const fr = frameState();
    if (fr.B < 0) return fr;
    const step = fr.k >= 0 ? e.steps[fr.k] : null;
    const dim = step && step.calls.length && !step.newCloud ? 0.35 : 1;
    // ghosts: earlier submissions as soft dots, fainter the more submissions back (d)
    const ghostA = (d) => Math.max(.16, .55 * Math.pow(.72, d - 1));
    const nb = S.ghosts.before < 0 ? fr.B : Math.min(S.ghosts.before, fr.B);
    for (let d = nb; d >= 1; d--) {
      const c = fr.B - d; let a = ghostA(d); if (c === fr.A && fr.moving) a *= fr.g;
      dots(e.clouds[c].p.map(([x, y]) => P(x, y, sc)), 3.4, mix(C.neu, C.old, nb > 1 ? (d - 1) / (nb - 1) : 0), a * dim);
    }
    // paths: each point's matched history, brighter toward the present
    const cur = e.clouds[fr.B];
    if (S.layers.paths || fr.moving) {
      const buckets = [];
      cur.p.forEach((_, j) => {
        const ch = chain(fr, j).slice(0, S.layers.paths ? PATH_SHOWN + 1 : 2);
        for (let a = 0; a + 1 < ch.length; a++) (buckets[a] = buckets[a] || []).push(P(...ch[a], sc), P(...ch[a + 1], sc));
      });
      ctx.lineCap = "round"; ctx.strokeStyle = C.path;
      buckets.forEach((segs, age) => {
        ctx.globalAlpha = Math.max(.06, .62 * Math.pow(.55, age)) * dim; ctx.lineWidth = age ? 1.3 : 1.8; ctx.beginPath();
        for (let i = 0; i < segs.length; i += 2) { ctx.moveTo(...segs[i]); ctx.lineTo(...segs[i + 1]); }
        ctx.stroke();
      });
      ctx.globalAlpha = 1;
    }
    // departing points that have no partner in the new cloud
    if (fr.moving && fr.A >= 0) dots(e.gone[fr.B].map((j) => P(...e.clouds[fr.A].p[j], sc)), 4, C.pt, (1 - fr.g) * .8);
    // current cloud
    const solid = [], fade = [], dom = [], exc = [];
    cur.p.forEach((_, j) => {
      const q = P(...posAt(fr, j), sc), born = fr.moving && (fr.A < 0 || e.match[fr.B][j] < 0);
      (born ? fade : solid).push(q);
      if (cur.f[j] & 1) dom.push(q);
      if (cur.f[j] & 2) exc.push(q);
    });
    dots(solid, 6, C.surf, dim); dots(solid, 4.4, C.pt, dim);
    dots(fade, 4.4, C.pt, fr.g * dim);
    const fa = (fr.moving ? fr.g : 1) * dim;
    if (exc.length) { ctx.globalAlpha = fa; ctx.strokeStyle = C.warn; ctx.lineWidth = 2; ctx.beginPath(); for (const [X, Y] of exc) { ctx.moveTo(X + 8.5, Y); ctx.arc(X, Y, 8.5, 0, 6.2832); } ctx.stroke(); }
    if (dom.length) { ctx.globalAlpha = fa; ctx.strokeStyle = C.crit; ctx.fillStyle = C.crit; ctx.lineWidth = 2.2; for (const [X, Y] of dom) { ctx.strokeRect(X - 7, Y - 7, 14, 14); ctx.beginPath(); ctx.arc(X, Y, 4.4, 0, 6.2832); ctx.fill(); } }
    ctx.globalAlpha = 1;
    // hovered point: its whole path
    if (S.hover >= 0 && S.hover < cur.p.length) {
      const ch = chain(fr, S.hover).map((p) => P(...p, sc));
      ctx.strokeStyle = C.accent; ctx.lineWidth = 3; ctx.beginPath(); ch.forEach((q, i) => (i ? ctx.lineTo(...q) : ctx.moveTo(...q))); ctx.stroke();
      dots(ch.slice(1), 3.4, C.accent, 1); dots([ch[0]], 8, C.surf, 1); dots([ch[0]], 6, C.accent, 1);
    }
    return fr;
  }

  // ---------- loss sparkline, drawn in the timeline above the step bar ----------
  const lc = $("lc"), lx = lc.getContext("2d"), scrub = $("scrub");
  let LW = 0, LH = 0, LG = null;
  function sizeLoss() { const r = lc.getBoundingClientRect(); LW = r.width; LH = r.height;
    lc.width = Math.max(1, Math.round(LW * DPR)); lc.height = Math.max(1, Math.round(LH * DPR)); }
  new ResizeObserver(() => { sizeLoss(); if (S.ep) drawLoss(); }).observe(lc);
  const lossFmt = (v) => (v === 0 ? "0" : Math.abs(v) >= 1e4 || Math.abs(v) < 1e-3 ? v.toExponential(2) : v.toPrecision(3));
  function drawLoss() {
    const e = S.ep; if (!LW || !LH) return;
    lx.setTransform(DPR, 0, 0, DPR, 0, 0); lx.clearRect(0, 0, LW, LH);
    const T = Math.max(1, e.steps.length), X = (tt) => (tt / T) * LW, xh = clamp(X(S.t), 1, LW - 1), pts = e.lossPts;
    LG = null;
    if (pts.length) {
      const ys = pts.map((p) => Math.log10(Math.max(p.loss, 1e-16)));
      let y0 = Math.min(...ys), y1 = Math.max(...ys); if (y1 - y0 < 1e-9) { y0 -= 1; y1 += 1; }
      const Y = (v) => 4 + (1 - (v - y0) / (y1 - y0)) * (LH - 8), xy = pts.map((p, i) => [X(p.k + 1), Y(ys[i])]);
      LG = { xy, pts };
      const line = (a) => { lx.globalAlpha = a; lx.strokeStyle = C.ink2; lx.lineWidth = 1.5; lx.lineJoin = "round"; lx.beginPath();
        xy.forEach(([x, y], i) => (i ? lx.lineTo(x, y) : lx.moveTo(x, y))); lx.stroke(); lx.globalAlpha = 1; };
      line(.22); lx.save(); lx.beginPath(); lx.rect(0, 0, xh, LH); lx.clip(); line(.85); lx.restore();
      pts.forEach((p, i) => { const [x, y] = xy[i]; lx.globalAlpha = x <= xh + .5 ? 1 : .3; lx.beginPath(); lx.arc(x, y, 2.6, 0, 6.2832);
        if (p.o === "rule") { lx.fillStyle = C.surf; lx.fill(); lx.strokeStyle = C.o.rule; lx.lineWidth = 1.5; lx.stroke(); }
        else { lx.fillStyle = C.o[p.o] || C.o.same; lx.fill(); } });
      lx.globalAlpha = 1;
      const cur = [...pts.keys()].reverse().find((i) => pts[i].k <= S.active);
      if (cur != null) { const [x, y] = xy[cur]; lx.strokeStyle = C.accent; lx.lineWidth = 1.5; lx.beginPath(); lx.arc(x, y, 4.6, 0, 6.2832); lx.stroke(); }
    } else { lx.fillStyle = C.ink3; lx.font = "11px system-ui, 'Segoe UI', sans-serif"; lx.fillText("No scored submissions", 4, LH / 2 + 4); }
    lx.strokeStyle = C.ink2; lx.globalAlpha = .7; lx.lineWidth = 1; lx.beginPath(); lx.moveTo(xh, 0); lx.lineTo(xh, LH); lx.stroke(); lx.globalAlpha = 1;
  }
  scrub.addEventListener("pointermove", (ev) => {
    const e = S.ep, tip = $("ltip"), mx = ev.clientX - lc.getBoundingClientRect().left, T = e.steps.length;
    const k = clamp(Math.floor((mx / LW) * T), 0, T - 1), s = e.steps[k]; if (!s) { tip.hidden = true; return; }
    const p = e.lossPts.find((q) => q.k === k);
    tip.textContent = ""; tip.append(el("b", null, `Step ${k + 1}`), document.createTextNode(` · ${WORD[s.o]}` + (p ? ` · loss ${lossFmt(p.loss)}` : "")));
    tip.style.left = clamp(mx + 6, 90, scrub.clientWidth - 90) + "px"; tip.hidden = false;
  });
  scrub.addEventListener("pointerleave", () => { $("ltip").hidden = true; });

  // ---------- step list ----------
  function textBlocks(parent, cls, label, text, k) {
    if (!text || !text.trim()) return;
    const box = el("div", cls); box.append(el("span", "lbl", label));
    const body = el("div");
    text.split(/(```[\s\S]*?```)/g).forEach((part) => {
      if (/^```/.test(part)) {
        const b = el("button", "codechip", "{ } code"); b.title = "Code written in the text: open the code view";
        b.addEventListener("click", (ev) => { ev.stopPropagation(); go(k); setCode(true); }); body.append(b);
      } else body.append(document.createTextNode(part));
    });
    box.append(body); parent.append(box);
    if (text.length > 700 || text.split("\n").length > 9) {
      body.classList.add("clamp");
      const more = el("button", "more", "Show all"); more.addEventListener("click", (ev) => {
        ev.stopPropagation(); const on = body.classList.toggle("clamp"); more.textContent = on ? "Show all" : "Show less";
      });
      box.append(more);
    }
  }
  function thumb(e, c, o) {
    const cnv = el("canvas", "thumb"), n = 76, r = window.devicePixelRatio || 1; cnv.width = n * r; cnv.height = n * r;
    cnv.setAttribute("aria-hidden", "true");
    const g = cnv.getContext("2d"); g.scale(r, r);
    const sc = (n - 10) / e.box.ext, Q = (x, y) => [n / 2 + (x - e.box.cx) * sc, n / 2 - (y - e.box.cy) * sc];
    const [a0, b0] = Q(-1, 1), [a1, b1] = Q(1, -1); g.strokeStyle = C.dom; g.lineWidth = 1; g.strokeRect(a0, b0, a1 - a0, b1 - b0);
    g.strokeStyle = C.curve; g.globalAlpha = .7; g.lineWidth = 1;
    for (const line of e.contour) { g.beginPath(); line.forEach(([x, y], i) => { const [X, Y] = Q(x, y); i ? g.lineTo(X, Y) : g.moveTo(X, Y); }); g.stroke(); }
    g.globalAlpha = 1;
    const cl = e.clouds[c];
    cl.p.forEach(([x, y], j) => { const [X, Y] = Q(x, y); g.fillStyle = cl.f[j] & 1 ? C.crit : cl.f[j] & 2 ? C.warn : C.pt; g.beginPath(); g.arc(X, Y, cl.f[j] ? 2.2 : 1.6, 0, 6.2832); g.fill(); });
    return cnv;
  }
  function buildList() {
    const e = S.ep, ol = $("list"); ol.textContent = "";
    e.steps.forEach((s, k) => {
      const li = el("li", "step"); li.dataset.o = s.o; li.dataset.k = k;
      const rail = el("div", "rail"); rail.append(el("span", "dot")); li.append(rail);
      const card = el("div", "card"), head = el("div", "card-grid"), main = el("div"), row = el("div", "row");
      row.append(el("span", "num", `Step ${k + 1}`), chip(s.o));
      if (s.best) row.append(el("span", "best", "★ Best so far"));
      main.append(row, el("div", "action", action(s)));
      if (s.calls.length === 1) main.append(el("div", "why", s.calls[0].why));
      else if (s.note) main.append(el("div", "why", s.note));
      head.append(main);
      if (s.newCloud) head.append(thumb(e, s.cloud, s.o));
      card.append(head);
      if (s.calls.length > 1) {
        const ul = el("ul", "calls");
        s.calls.forEach((c, i) => { const r = el("li"); r.dataset.o = c.outcome; r.append(el("span", "num", `Call ${i + 1}`), chip(c.outcome), document.createTextNode(c.why)); ul.append(r); });
        card.append(ul);
      }
      textBlocks(card, "think", "Thinking", s.reasoning, k);
      textBlocks(card, "say", s.summary ? "Summary text" : "Said", s.text, k);
      const fb = s.calls.map((c) => c.feedback).filter(Boolean), foot = el("div", "foot");
      if (fb.length) {
        const d = el("details", "told"); d.append(el("summary", null, "What the agent was told"), el("pre", null, fb.join("\n\n")));
        d.addEventListener("click", (ev) => ev.stopPropagation()); foot.append(d);
      }
      if (s.calls.some((c) => c.code)) {
        const b = el("button", "link", "View code");
        b.addEventListener("click", (ev) => { ev.stopPropagation(); go(k); setCode(true); });
        foot.append(b);
      }
      if (foot.children.length) card.append(foot);
      li.append(card);
      li.addEventListener("click", () => go(k));
      ol.append(li);
    });
    const ticks = $("ticks"); ticks.textContent = "";
    e.steps.forEach((s) => { const i = el("i"); i.dataset.o = s.o; ticks.append(i); });
  }

  // ---------- code view ----------
  function renderCode(k) {
    const box = $("code"), e = S.ep; box.textContent = "";
    const s = k >= 0 ? e.steps[k] : null, calls = s ? s.calls.filter((c) => c.code) : [];
    $("codeTitle").textContent = k >= 0 ? `Code · step ${k + 1}` : "Code";
    if (!calls.length) { box.append(el("div", "empty", k >= 0 ? "No code was submitted at this step." : "Pick a step to see its code.")); return; }
    let first = null;
    calls.forEach((c, ci) => {
      if (calls.length > 1 || c.diff.first) {
        const h = el("div", "call", (calls.length > 1 ? `Tool call ${ci + 1}` : "") + (c.diff.first ? (calls.length > 1 ? " · " : "") + "First submission: no earlier code to compare" : ""));
        box.append(h);
      }
      const chg = new Set(c.diff.changed), del = new Set(c.diff.removed_before);
      c.code.forEach((html, i) => {
        const ln = el("div", "ln" + (chg.has(i) ? " chg" : "") + (del.has(i) ? " del-above" : ""));
        ln.append(el("i", null, String(i + 1)));
        const code = el("code"); code.innerHTML = html || " "; ln.append(code); box.append(ln);
        if (!first && chg.has(i)) first = ln;
      });
    });
    box.scrollTop = 0;
    if (first) first.scrollIntoView({ block: "center" });
  }
  function setCode(on, instant) {
    S.code = on; const tr = $("track"); tr.classList.toggle("instant", !!instant || RM); tr.classList.toggle("show-code", on);
    if (instant) requestAnimationFrame(() => tr.classList.remove("instant"));
    $("toCode").hidden = on;
    if (on) renderCode(S.active);
    S.dirty = true;
  }

  // ---------- sync ----------
  function sync(fr) {
    const e = S.ep, k = fr.k;
    if (document.activeElement !== $("t")) $("t").value = S.t;
    if (k === S.active) return;
    const was = S.active; S.active = k;
    const items = $("list").children, ticks = $("ticks").children;
    const lo = was < -1 ? 0 : Math.max(0, Math.min(was, k)), hi = was < -1 ? items.length - 1 : Math.min(items.length - 1, Math.max(was, k));
    for (let i = lo; i <= hi; i++) {
      items[i].className = "step " + (i < k ? "past" : i === k ? "active" : "future");
      ticks[i].classList.toggle("on", i <= k);
    }
    const now = $("nowChip"); now.textContent = "";
    if (k >= 0) {
      const s = e.steps[k];
      $("nowStep").textContent = `Step ${k + 1} of ${e.steps.length}`;
      now.append(chip(s.o));
      $("nowWhy").textContent = action(s) + (s.calls.length === 1 ? " · " + s.calls[0].why : "");
      items[k].scrollIntoView({ block: "nearest", behavior: RM || !S.playing ? "auto" : "smooth" });
      const n = $("notice");
      n.hidden = !(s.calls.length && !s.newCloud);
      if (!n.hidden) n.textContent = s.cloud >= 0 ? "No new points at this step. Showing the last points, faded." : "No points yet.";
    } else {
      $("nowStep").textContent = "Start"; $("nowWhy").textContent = "Press Play to watch the run";
      $("notice").hidden = true;
    }
    if (!e.clouds.length) { $("notice").hidden = false; $("notice").textContent = "No points were submitted in this run."; }
    $("stepCount").textContent = k >= 0 ? `${k + 1} / ${e.steps.length}` : `0 / ${e.steps.length}`;
    if (S.code) renderCode(k);
    if (!S.playing) writeHash();
  }

  // ---------- control ----------
  function go(k) { S.playing = false; playIcon(); S.t = clamp(k + 1, 0, S.ep.steps.length); S.dirty = true; }
  function settled() { return Math.abs(S.t - Math.round(S.t)) < 1e-6; }
  function step(d) {
    const T = S.ep.steps.length, i = settled() ? Math.round(S.t) + d : d > 0 ? Math.ceil(S.t) : Math.floor(S.t);
    S.playing = false; playIcon(); S.t = clamp(i, 0, T); S.dirty = true;
  }
  function playIcon() {
    $("playIcon").setAttribute("d", S.playing ? "M5 3.5h3.6v13H5zM11.4 3.5H15v13h-3.6z" : "M6 3.5v13l11-6.5z");
    $("play").setAttribute("aria-label", S.playing ? "Pause" : "Play");
  }
  function togglePlay() {
    if (!S.playing && S.t >= S.ep.steps.length - 1e-6) S.t = 0;
    S.playing = !S.playing; playIcon(); S.last = performance.now();
  }
  function load(i, keepT) {
    S.ep = prep(D.episodes[i]); $("ep").value = String(i);
    S.active = -2; S.hover = -1; S.playing = false; playIcon();
    $("t").max = S.ep.steps.length; if (!keepT) S.t = Math.min(1, S.ep.steps.length);
    $("scripted").hidden = !D.scripted;
    buildList(); resetView(); S.dirty = true;
  }
  function writeHash() {
    const p = new URLSearchParams({ ep: S.ep.id, t: (+S.t.toFixed(3)).toString() });
    if (S.code) p.set("code", "1");
    if (document.documentElement.dataset.theme === "dark") p.set("theme", "dark");
    if (S.ghosts.before !== 3) p.set("before", S.ghosts.before);
    history.replaceState(null, "", "#" + p.toString());
  }

  function advance(dt) {
    S.t = Math.min(S.ep.steps.length, S.t + (dt * S.speed) / STEP_S);
    if (S.t >= S.ep.steps.length) { S.playing = false; playIcon(); }
    S.dirty = true;
  }
  function render() { S.dirty = false; const fr = draw() || frameState(); sync(fr); drawLoss(); return fr; }
  function frame(ts) {
    if (S.playing) advance(Math.min(.1, (ts - S.last) / 1000));
    S.last = ts;
    if (S.dirty) render();
    requestAnimationFrame(frame);
  }

  // ---------- events ----------
  const sel = $("ep");
  const groups = { demo: el("optgroup"), control: el("optgroup") };
  groups.demo.label = "Demos"; groups.control.label = "Controls";
  D.episodes.forEach((e, i) => { const o = el("option", null, e.label); o.value = String(i); (groups[e.kind] || groups.demo).append(o); });
  sel.append(groups.demo, groups.control);
  sel.addEventListener("change", () => load(+sel.value));
  $("play").addEventListener("click", togglePlay);
  $("prev").addEventListener("click", () => step(-1));
  $("next").addEventListener("click", () => step(1));
  $("speed").addEventListener("change", (ev) => { S.speed = +ev.target.value; });
  $("t").addEventListener("input", (ev) => { S.playing = false; playIcon(); S.t = +ev.target.value; S.dirty = true; });
  $("t").addEventListener("keydown", (ev) => { if (ev.key === "ArrowLeft" || ev.key === "ArrowRight") { ev.preventDefault(); step(ev.key === "ArrowLeft" ? -1 : 1); } });
  $("toCode").addEventListener("click", () => setCode(true));
  $("toPlot").addEventListener("click", () => setCode(false));
  $("reset").addEventListener("click", resetView);
  $("gBefore").addEventListener("change", () => { S.ghosts = { before: +$("gBefore").value }; legend(); S.dirty = true; if (!S.playing) writeHash(); });
  document.querySelectorAll(".tog[data-layer]").forEach((b) => b.addEventListener("click", () => {
    const k = b.dataset.layer; S.layers[k] = !S.layers[k]; b.setAttribute("aria-pressed", String(S.layers[k])); S.dirty = true;
  }));
  $("theme").addEventListener("click", () => {
    const r = document.documentElement; r.dataset.theme = r.dataset.theme === "dark" ? "light" : "dark"; readColors();
    buildList(); S.active = -2; writeHash();
  });
  document.addEventListener("keydown", (ev) => {
    const t = ev.target, typing = t instanceof HTMLSelectElement || (t instanceof HTMLInputElement && t.id !== "t");
    if (typing) return;
    if (ev.key === " " && !(t instanceof HTMLButtonElement)) { ev.preventDefault(); togglePlay(); }
    else if (ev.key === "ArrowLeft" && t.id !== "t") { ev.preventDefault(); step(-1); }
    else if (ev.key === "ArrowRight" && t.id !== "t") { ev.preventDefault(); step(1); }
    else if (ev.key === "Home") { go(-1); S.t = 0; } else if (ev.key === "End") go(S.ep.steps.length - 1);
    else if (ev.key === "c" || ev.key === "C") setCode(!S.code);
    else if (ev.key === "Escape" && S.code) setCode(false);
  });
  cv.addEventListener("wheel", (ev) => {
    ev.preventDefault();
    const r = cv.getBoundingClientRect(), sc = scale(), mx = ev.clientX - r.left, my = ev.clientY - r.top;
    const wx = S.view.cx + (mx - W / 2) / sc, wy = S.view.cy - (my - TOP - (H - TOP - BOTTOM) / 2) / sc;
    S.view.z = clamp(S.view.z * Math.exp(-ev.deltaY * .0015), .4, 400);
    const s2 = scale(); S.view.cx = wx - (mx - W / 2) / s2; S.view.cy = wy + (my - TOP - (H - TOP - BOTTOM) / 2) / s2; S.dirty = true;
  }, { passive: false });
  cv.addEventListener("pointerdown", (ev) => { S.drag = { x: ev.clientX, y: ev.clientY }; try { cv.setPointerCapture(ev.pointerId); } catch (_) { /* synthetic pointer */ } cv.classList.add("dragging"); });
  cv.addEventListener("pointerup", () => { S.drag = null; cv.classList.remove("dragging"); });
  cv.addEventListener("pointermove", (ev) => {
    const sc = scale();
    if (S.drag) { S.view.cx -= (ev.clientX - S.drag.x) / sc; S.view.cy += (ev.clientY - S.drag.y) / sc; S.drag = { x: ev.clientX, y: ev.clientY }; S.dirty = true; return; }
    const fr = frameState(); if (fr.B < 0) return;
    const r = cv.getBoundingClientRect(), mx = ev.clientX - r.left, my = ev.clientY - r.top;
    let best = -1, bd = 16 * 16;
    S.ep.clouds[fr.B].p.forEach((_, j) => { const [X, Y] = P(...posAt(fr, j), sc), d = (X - mx) ** 2 + (Y - my) ** 2; if (d < bd) { bd = d; best = j; } });
    if (best !== S.hover) { S.hover = best; S.dirty = true; }
  });
  cv.addEventListener("pointerleave", () => { if (S.hover >= 0) { S.hover = -1; S.dirty = true; } });
  cv.addEventListener("dblclick", resetView);

  // legend (shapes + words; colour never alone)
  const L = [
    ['<circle cx="11" cy="7" r="4.4" fill="var(--pt)"/>', "This step", "Points submitted at the current step"],
    ['<circle cx="5" cy="7" r="2.6" fill="var(--trail-old)" opacity=".6"/><circle cx="11" cy="7" r="2.6" fill="var(--trail-new)" opacity=".8"/><circle cx="17" cy="7" r="2.6" fill="var(--pt)"/>', "Earlier steps", "Ghosts of earlier submissions, fainter the further back", "before"],
    ['<path d="M2 11 L9 5 L20 7" stroke="var(--path)" stroke-width="1.8" fill="none"/>', "Paths", "Where each point moved from. Hover a point to follow it."],
    ['<path d="M2 9 C7 2, 14 12, 20 5" stroke="var(--curve)" stroke-width="2" fill="none"/>', "Hidden true curve", "The target curve. The agent never sees it."],
    ['<circle cx="11" cy="7" r="5.6" stroke="var(--warn)" stroke-width="2" fill="none"/><circle cx="11" cy="7" r="2.6" fill="var(--pt)"/>', "Too close", "Point too close to another point"],
    ['<rect x="5.5" y="1.5" width="11" height="11" stroke="var(--crit)" stroke-width="2" fill="none"/><circle cx="11" cy="7" r="2.6" fill="var(--crit)"/>', "Outside square", "Point outside the allowed square"],
    ['<path d="M2 3 L8 9 L13 6 L20 11" stroke="var(--ink-2)" stroke-width="1.6" fill="none"/>', "Loss, lower is better", "Loss of each scored submission, drawn in the timeline below. Hover the timeline for values."]
  ];
  function legend() {
    $("legend").textContent = "";
    L.forEach(([g, w, tip, need]) => {
      if (need && !S.ghosts[need]) return;
      const s = el("span"); s.title = tip; s.innerHTML = `<svg viewBox="0 0 22 14" aria-hidden="true">${g}</svg>`; s.append(document.createTextNode(w)); $("legend").append(s);
    });
  }
  new ResizeObserver(() => { BOTTOM = $("legend").offsetHeight + 16; S.dirty = true; }).observe($("legend"));


  // ---------- self-test: drives the real controls; read by headless Edge (--dump-dom) ----------
  function selftest() {
    const R = [], chk = (name, ok, detail) => R.push({ name, ok: !!ok, detail: detail === undefined ? null : detail });
    const de = document.documentElement;
    const noScroll = () => de.scrollHeight <= de.clientHeight + 1 && de.scrollWidth <= de.clientWidth + 1;
    const vis = (n) => { const b = n.getBoundingClientRect(); return b.width > 0 && b.height > 0 && b.top >= -1 && b.left >= -1 && b.bottom <= innerHeight + 1 && b.right <= innerWidth + 1; };
    const click = (n) => n.dispatchEvent(new MouseEvent("click", { bubbles: true }));
    const key = (k) => document.body.dispatchEvent(new KeyboardEvent("keydown", { key: k, bubbles: true }));
    const change = (n, v) => { n.value = v; n.dispatchEvent(new Event("change")); };
    const items = () => $("list").children;
    try {
      const d4 = Math.max(0, D.episodes.findIndex((e) => e.id === "demo-d4-o1"));
      load(d4); render();
      chk("no_document_scroll_default", noScroll(), [de.scrollWidth, de.scrollHeight, de.clientWidth, de.clientHeight]);
      chk("essential_controls_visible", ["cv", "play", "scrub", "list", "toCode", "ep", "legend", "gBefore"].every((id) => vis($(id))));
      chk("episode_selector_lists_all", $("ep").querySelectorAll("option").length === D.episodes.length);
      chk("starts_paused_at_first_step", !S.playing && S.t === 1 && S.active === 0 && items()[0].classList.contains("active"));
      chk("scripted_label_shown", !D.scripted || vis($("scripted")));
      const cards = D.episodes.map((e, i) => { load(i); render(); return items().length === e.steps.length && $("ticks").children.length === e.steps.length; });
      chk("one_card_per_agent_step", cards.every(Boolean), cards);
      const sums = D.episodes.map((e, i) => [e, i]).filter(([e]) => e.steps.some((s) => s.summary)).map(([e, i]) => { load(i); render();
        return e.steps.every((s, k) => !s.summary || (s.o === "summary" && !s.newCloud && !s.calls.length && items()[k].querySelector(".chip").textContent.trim() === WORD.summary
          && (!s.text.trim() || !!items()[k].querySelector(".say")))); });
      chk("framework_summary_steps_marked_without_points", sums.length > 0 && sums.every(Boolean), sums);
      load(d4); render();
      const chips = [...$("list").querySelectorAll(".chip")], words = Object.values(WORD);
      chk("outcome_chips_symbol_and_word", chips.length >= S.ep.steps.length && chips.every((c) => c.querySelector("svg") && words.includes(c.textContent.trim())));
      chk("no_experiment_details_in_cards", !/seed|digest|sha256|certificate/i.test($("list").textContent));
      chk("all_reasoning_and_text_shown", S.ep.steps.every((s, k) => (!s.text.trim() || !!items()[k].querySelector(".say")) && (!s.reasoning.trim() || !!items()[k].querySelector(".think"))));
      chk("feedback_one_click_away", S.ep.steps.every((s, k) => { const fb = s.calls.map((c) => c.feedback).filter(Boolean), p = items()[k].querySelector("details.told pre");
        return fb.length ? !!p && p.textContent === fb.join("\n\n") && !p.closest("details").open : !p; }));
      click($("next")); render(); chk("next_button", S.t === 2 && S.active === 1);
      click($("prev")); render(); chk("prev_button", S.t === 1 && S.active === 0);
      $("t").value = "3"; $("t").dispatchEvent(new Event("input")); render();
      chk("scrub_selects_step", S.active === 2 && $("stepCount").textContent === `3 / ${S.ep.steps.length}`);
      click(items()[1]); render(); chk("card_click_selects_step", S.active === 1 && items()[1].classList.contains("active"));
      const e = S.ep, T = e.steps.length;
      const kg = e.steps.findIndex((s, k) => k > 0 && s.cloud >= 0 && e.steps[k - 1].cloud >= 0 && s.cloud !== e.steps[k - 1].cloud);
      S.t = kg + 0.35; const fm = frameState();
      chk("glide_between_submissions", kg > 0 && fm.moving && (RM ? fm.g === 1 : fm.g > 0 && fm.g < 1), [kg, fm.g]);
      S.t = kg + 1; const fs = frameState();
      chk("settled_points_exact", e.clouds[fs.B].p.every((p, j) => { const q = posAt(fs, j); return q[0] === p[0] && q[1] === p[1]; }));
      const mi = D.episodes.findIndex((ep) => ep.steps.some((s) => s.cloud0 >= 0 && s.cloud > s.cloud0));
      if (mi >= 0) {
        load(mi); const em = S.ep, km = em.steps.findIndex((s) => s.cloud0 >= 0 && s.cloud > s.cloud0), sm = em.steps[km];
        const first = km > 0 && em.steps[km - 1].cloud >= 0 ? em.steps[km - 1].cloud : sm.cloud0;
        S.t = km + 0.02; const f0 = frameState(); S.t = km + 1; const f1 = frameState();
        chk("multi_cloud_step_glides_in_order", f0.A === first && f0.B === first + 1 && f1.B === sm.cloud && f1.A === sm.cloud - 1
          && em.clouds[f1.B].p.every((p, j) => { const q = posAt(f1, j); return q[0] === p[0] && q[1] === p[1]; }), [em.id, km, f0.A, f0.B, f1.A, f1.B]);
        load(d4); S.t = kg + 1; render();
      } else chk("multi_cloud_step_glides_in_order", false, "no episode with several clouds in one step");
      chk("nearest_match_one_to_one", D.episodes.every((ep) => ep.match.every((m, c) => { const got = m.filter((x) => x >= 0);
        return m.length === ep.clouds[c].p.length && new Set(got).size === got.length && got.length === (c ? Math.min(m.length, ep.clouds[c - 1].p.length) : 0); })));
      for (const b of document.querySelectorAll(".tog[data-layer]")) {
        const k = b.dataset.layer; click(b); const off = !S.layers[k] && b.getAttribute("aria-pressed") === "false"; click(b);
        chk("toggle_" + k, off && S.layers[k] && b.getAttribute("aria-pressed") === "true");
      }
      const legendHas = (w) => [...$("legend").children].some((x) => x.textContent === w), gb = $("gBefore");
      chk("ghosts_default_three_earlier_only", gb.value === "3" && S.ghosts.before === 3 && !$("gAfter") && legendHas("Earlier steps"));
      change(gb, "0"); chk("ghosts_off", S.ghosts.before === 0 && !legendHas("Earlier steps"));
      change(gb, "-1"); chk("ghosts_all", S.ghosts.before === -1 && legendHas("Earlier steps"));
      change(gb, "3");
      const kc = e.steps.findIndex((s, k) => k > 0 && s.calls.some((c) => c.code && !c.diff.first)), cc = e.steps[kc].calls.filter((c) => c.code);
      go(kc); render(); click($("toCode"));
      chk("code_panel_opens", S.code && $("track").classList.contains("show-code") && $("code").querySelectorAll(".ln").length === cc.reduce((n, c) => n + c.code.length, 0));
      chk("code_diff_marks", $("code").querySelectorAll(".ln.chg").length === cc.reduce((n, c) => n + c.diff.changed.length, 0));
      chk("code_highlighted", $("code").querySelectorAll("code span[class^='t']").length > 0);
      click($("toPlot")); chk("code_panel_closes", !S.code && !$("track").classList.contains("show-code"));
      key("c"); chk("key_c_opens_code", S.code); key("Escape"); chk("key_escape_closes_code", !S.code);
      click(items()[kc].querySelector(".link")); render(); chk("card_view_code_button", S.code && S.active === kc); setCode(false, true);
      go(T - 2); render(); click($("play"));
      chk("play_starts", S.playing && $("play").getAttribute("aria-label") === "Pause");
      for (let i = 0; i < 100 && S.playing; i++) advance(0.1);
      render();
      chk("playback_stops_at_end", !S.playing && S.t === T && S.active === T - 1 && $("play").getAttribute("aria-label") === "Play");
      click($("play")); chk("play_at_end_restarts", S.playing && S.t === 0); click($("play")); chk("pause", !S.playing);
      change($("speed"), "2"); go(0); advance(STEP_S / 2); chk("speed_select", S.speed === 2 && S.t === 2, S.t); change($("speed"), "1");
      go(0); render(); key(" "); chk("key_space_plays", S.playing); key(" "); chk("key_space_pauses", !S.playing);
      key("ArrowRight"); render(); chk("key_arrow_right", S.active === 1); key("ArrowLeft"); render(); chk("key_arrow_left", S.active === 0);
      key("End"); render(); chk("key_end", S.active === T - 1); key("Home"); render(); chk("key_home", S.t === 0 && S.active === -1);
      go(1); render(); resetView();
      const r = cv.getBoundingClientRect();
      cv.dispatchEvent(new WheelEvent("wheel", { deltaY: -240, clientX: r.left + r.width * .3, clientY: r.top + r.height * .4, bubbles: true, cancelable: true }));
      chk("wheel_zoom_at_pointer", S.view.z > 1 && Math.abs(S.view.cx - e.box.cx) > 1e-9);
      const v0 = { ...S.view };
      cv.dispatchEvent(new PointerEvent("pointerdown", { pointerId: 1, clientX: r.left + 100, clientY: r.top + 100, bubbles: true }));
      cv.dispatchEvent(new PointerEvent("pointermove", { pointerId: 1, clientX: r.left + 160, clientY: r.top + 130, bubbles: true }));
      cv.dispatchEvent(new PointerEvent("pointerup", { pointerId: 1, bubbles: true }));
      chk("drag_pan", S.view.cx < v0.cx && S.view.cy > v0.cy && !S.drag);
      click($("reset")); chk("reset_view", S.view.z === 1 && S.view.cx === e.box.cx && S.view.cy === e.box.cy);
      S.view.z = 3; cv.dispatchEvent(new MouseEvent("dblclick", { bubbles: true })); chk("double_click_resets", S.view.z === 1);
      render(); const fh = frameState(), p0 = posAt(fh, 0), [X, Y] = P(...p0, scale());
      cv.dispatchEvent(new PointerEvent("pointermove", { clientX: r.left + X, clientY: r.top + Y, bubbles: true }));
      const ph = S.hover >= 0 ? posAt(fh, S.hover) : null;
      chk("hover_picks_point", !!ph && ph[0] === p0[0] && ph[1] === p0[1]);
      cv.dispatchEvent(new PointerEvent("pointerleave")); chk("hover_clears", S.hover === -1);
      render(); const nl = e.steps.filter((s) => s.calls.some((c) => c.loss != null)).length;
      chk("loss_line_one_point_per_scored_step", !!LG && nl > 0 && LG.pts.length === nl, [LG && LG.pts.length, nl]);
      const sr = scrub.getBoundingClientRect();
      scrub.dispatchEvent(new PointerEvent("pointermove", { clientX: sr.left + sr.width * .1, clientY: sr.top + 10, bubbles: true }));
      chk("timeline_hover_tip", !$("ltip").hidden && /^Step \d+ · /.test($("ltip").textContent), $("ltip").textContent);
      scrub.dispatchEvent(new PointerEvent("pointerleave")); chk("timeline_tip_clears", $("ltip").hidden);
      const th = de.dataset.theme; click($("theme")); render();
      chk("theme_toggle", de.dataset.theme !== th && items().length === T); click($("theme")); render();
      const other = D.episodes.findIndex((x, i) => i !== d4 && x.kind === "demo");
      S.view.z = 2.5; change($("ep"), String(other)); render();
      chk("episode_change_resets", S.ep.id === D.episodes[other].id && S.view.z === 1 && S.t === 1 && S.active === 0);
      chk("no_external_resources", !document.querySelector("img[src],link[href],script[src],iframe"));
      load(d4); render();
      chk("no_document_scroll_after_interaction", noScroll(), [de.scrollWidth, de.scrollHeight, de.clientWidth, de.clientHeight]);
    } catch (err) {
      chk("selftest_completed", false, String(err && err.stack || err));
    }
    const pre = el("pre"); pre.id = "selftest";
    pre.textContent = JSON.stringify({ selftest: "e002-viewer", passed: R.length > 0 && R.every((c) => c.ok), viewport: [innerWidth, innerHeight], checks: R });
    document.body.append(pre);
  }

  // ---------- start ----------
  const h = new URLSearchParams(location.hash.slice(1));
  document.documentElement.dataset.theme = h.get("theme") || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
  readColors();
  if (h.has("before")) $("gBefore").value = h.get("before");
  S.ghosts = { before: +$("gBefore").value }; legend();
  const start = Math.max(0, D.episodes.findIndex((e) => e.id === h.get("ep")));
  load(start);
  if (h.has("t")) S.t = clamp(+h.get("t"), 0, S.ep.steps.length);
  if (h.get("code") === "1") setCode(true, true);
  if (h.has("hover")) S.hover = +h.get("hover");
  resize(); sizeLoss();
  if (h.has("selftest")) setTimeout(selftest, 300);
  if (h.has("perf")) {
    // frame cost on the real clock (run without virtual time): draw + panel sync + timeline, across every run
    const times = [];
    D.episodes.forEach((_, i) => { load(i); for (let f = 0; f <= 120; f++) { S.t = (f / 120) * S.ep.steps.length; const t0 = performance.now(); render(); ctx.getImageData(0, 0, 1, 1); times.push(performance.now() - t0); } });
    times.sort((a, b) => a - b);
    const q = (u) => +times[Math.min(times.length - 1, Math.floor(times.length * u))].toFixed(2), pre = el("pre"); pre.id = "perf";
    pre.textContent = JSON.stringify({ frames: times.length, median_ms: q(.5), p95_ms: q(.95), max_ms: q(1), viewport: [innerWidth, innerHeight] });
    document.body.append(pre); load(start);
  }
  requestAnimationFrame((ts) => { S.last = ts; frame(ts); });
  if (h.get("play") === "1") togglePlay();
})();
