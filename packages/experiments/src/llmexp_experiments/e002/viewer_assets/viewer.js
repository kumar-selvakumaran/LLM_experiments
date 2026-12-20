"use strict";
(function () {
  const DATA = JSON.parse(document.getElementById("data").textContent);
  const NS = "http://www.w3.org/2000/svg";
  const GHOST_OPACITY = [0.45, 0.30, 0.18];
  const S = { ep: null, ai: 0, pt: null, view: null, tab: "points", timer: null, range: null,
    toggles: { segments: true, circles: true, violations: true, witness: false, contour: true }, ghosts: { before: 0, after: 0 } };
  const $ = {};

  // ---------- small helpers ----------
  function el(tag, attrs, text) {
    const e = document.createElement(tag);
    if (attrs) for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (text !== undefined && text !== null) e.textContent = String(text);
    return e;
  }
  function sv(tag, attrs) {
    const e = document.createElementNS(NS, tag);
    if (attrs) for (const k in attrs) e.setAttribute(k, attrs[k]);
    return e;
  }
  function fmt(v, p) {
    if (v === null || v === undefined) return "\u2014";
    if (typeof v !== "number") return String(v);
    if (v === 0) return "0";
    const a = Math.abs(v);
    return a >= 1e-3 && a < 1e6 ? v.toPrecision(p || 8).replace(/(\.\d*?)0+$/, "$1").replace(/\.$/, "") : v.toExponential((p || 8) - 4);
  }
  function button(label, title, fn, pressed) {
    const b = el("button", { type: "button", title: title, "aria-label": title }, label);
    if (pressed !== undefined) b.setAttribute("aria-pressed", String(pressed));
    b.addEventListener("click", fn);
    return b;
  }
  function select(id, label, options, onchange) {
    const s = el("select", { id: id, "aria-label": label });
    options.forEach((o) => s.append(el("option", { value: String(o[0]) }, o[1])));
    s.addEventListener("change", onchange);
    return s;
  }
  const att = (k) => S.ep.attempts[k === undefined ? S.ai : k] || null;
  const finite = (p) => Number.isFinite(p[0]) && Number.isFinite(p[1]) && Math.abs(p[0]) < 1e6 && Math.abs(p[1]) < 1e6;
  function scrollWithin(box, child) {
    if (!child) return;
    const top = child.offsetTop;
    if (top < box.scrollTop || top + child.offsetHeight > box.scrollTop + box.clientHeight) box.scrollTop = Math.max(0, top - 24);
  }

  // ---------- layout ----------
  function layout() {
    const header = el("header");
    header.append(el("span", { class: "ttl" }, DATA.title), el("span", { class: "badge" }, DATA.banner));
    $.epSel = select("ep", "Episode", DATA.episodes.map((e, i) => [i, e.id + " (" + e.kind + ")"]), () => selectEpisode(+$.epSel.value));
    $.prev = button("\u25C0", "Previous attempt", () => setAttempt(S.ai - 1));
    $.next = button("\u25B6", "Next attempt", () => setAttempt(S.ai + 1));
    $.aSel = select("attempt", "Attempt", [], () => setAttempt(+$.aSel.value));
    $.slider = el("input", { id: "slider", type: "range", min: "0", max: "0", step: "1", value: "0", "aria-label": "Attempt slider" });
    $.slider.addEventListener("input", () => setAttempt(+$.slider.value));
    $.play = button("Play", "Play or pause discrete playback of recorded attempts", togglePlay, false);
    $.speed = select("speed", "Playback speed", [[1500, "slow"], [800, "normal"], [350, "fast"]], () => { if (S.timer) { togglePlay(); togglePlay(); } });
    $.speed.value = "800";
    $.gB = select("ghost-before", "Earlier snapshots shown", [[0, "earlier 0"], [1, "earlier 1"], [2, "earlier 2"], [3, "earlier 3"]], () => { S.ghosts.before = +$.gB.value; drawGeo(); });
    $.gA = select("ghost-after", "Later snapshots shown", [[0, "later 0"], [1, "later 1"], [2, "later 2"], [3, "later 3"]], () => { S.ghosts.after = +$.gA.value; drawGeo(); });
    const g1 = el("span", { class: "grp" }), g2 = el("span", { class: "grp" }), g3 = el("span", { class: "grp" });
    g1.append(el("label", { for: "ep" }, "Episode"), $.epSel);
    g2.append($.prev, $.aSel, $.next, $.slider, $.play, $.speed);
    g3.append(el("span", { class: "note" }, "Snapshots"), $.gB, $.gA);
    header.append(g1, g2, g3);

    $.plot = el("section", { id: "plotpane", "aria-label": "Spatial plot" });
    $.tools = el("div", { class: "toolbar", role: "toolbar", "aria-label": "Plot controls" });
    $.zin = button("+", "Zoom in (+)", () => zoomAt(center(), 1 / 1.5));
    $.zout = button("\u2212", "Zoom out (-)", () => zoomAt(center(), 1.5));
    $.reset = button("Reset", "Reset view (0)", () => setView(defaultView()));
    $.fitD = button("Domain", "Fit the square domain (d)", () => setView(fitDomain()));
    $.fitP = button("Points", "Fit all finite submitted points (f)", () => setView(fitPoints()));
    $.zsel = button("Point", "Zoom to the selected point, its r-neighbourhood and nearest-curve segment", zoomSelected);
    $.tSeg = button("Segments", "Toggle nearest-curve segments", () => toggle("segments", $.tSeg), true);
    $.tCirc = button("r-circles", "Toggle exclusion circles", () => toggle("circles", $.tCirc), true);
    $.tViol = button("Violations", "Toggle exclusion and domain violation marks", () => toggle("violations", $.tViol), true);
    $.tWit = button("Witness", "Toggle certified packing witness", () => toggle("witness", $.tWit), false);
    $.tCont = button("Contour", "Toggle true contour", () => toggle("contour", $.tCont), true);
    $.tools.append($.zin, $.zout, $.reset, $.fitD, $.fitP, $.zsel, el("span", { class: "sep" }), $.tSeg, $.tCirc, $.tViol, $.tWit, $.tCont);
    $.geo = sv("svg", { id: "geo", tabindex: "0", role: "img", preserveAspectRatio: "xMidYMid meet",
      "aria-label": "Submitted points on the private contour, equal x/y scale. Keys: + and - zoom, arrows pan, 0 reset, f fit points, d fit domain" });
    $.note = el("div", { class: "note", "aria-live": "polite" });
    $.plot.append($.tools, $.geo, $.note);

    const side = el("section", { id: "side" });
    $.status = el("div", { id: "status", "aria-live": "polite" });
    $.loss = sv("svg", { id: "loss", viewBox: "0 0 640 150", role: "img",
      "aria-label": "Total loss by request, log scale. Filled: feasible. Hollow: infeasible. Cross: no loss. Click to select." });
    const rc = el("div", { class: "rangectl" });
    $.rFrom = el("input", { type: "number", min: "1", step: "1", "aria-label": "History from request" });
    $.rTo = el("input", { type: "number", min: "1", step: "1", "aria-label": "History to request" });
    const setRange = () => { const a = +$.rFrom.value, b = +$.rTo.value; S.range = a && b && a <= b ? [a, b] : null; drawLoss(); };
    $.rFrom.addEventListener("change", setRange);
    $.rTo.addEventListener("change", setRange);
    $.rReset = button("All", "Show all requests in the history", () => { S.range = null; $.rFrom.value = ""; $.rTo.value = ""; drawLoss(); });
    rc.append(el("span", null, "History: filled = feasible, hollow = infeasible, \u00D7 = no loss. Requests"), $.rFrom, el("span", null, "to"), $.rTo, $.rReset);
    $.tabs = el("div", { role: "tablist", "aria-label": "Details" });
    $.tabBtns = {};
    for (const [k, label] of [["points", "Points"], ["code", "Code"], ["transcript", "Transcript"], ["curve", "Curve"]]) {
      const b = el("button", { type: "button", role: "tab", id: "tab-" + k, "aria-controls": "tabpanel", "aria-selected": "false", tabindex: "-1" }, label);
      b.addEventListener("click", () => setTab(k));
      b.addEventListener("keydown", (e) => {
        const keys = Object.keys($.tabBtns), i = keys.indexOf(k);
        if (e.key === "ArrowRight" || e.key === "ArrowLeft") { e.preventDefault(); const n = keys[(i + (e.key === "ArrowRight" ? 1 : keys.length - 1)) % keys.length]; setTab(n); $.tabBtns[n].focus(); }
      });
      $.tabBtns[k] = b;
      $.tabs.append(b);
    }
    $.panel = el("div", { id: "tabpanel", role: "tabpanel", tabindex: "0" });
    side.append($.status, $.loss, rc, $.tabs, $.panel);
    $.main = el("main");
    $.main.append($.plot, side);
    $.selftest = el("pre", { id: "selftest" });
    document.body.append(header, $.main, $.selftest);

    $.geo.addEventListener("wheel", (e) => { e.preventDefault(); zoomAt(toData(e.clientX, e.clientY), e.deltaY < 0 ? 1 / 1.25 : 1.25); }, { passive: false });
    let drag = null;
    $.geo.addEventListener("pointerdown", (e) => { if (e.target.dataset && e.target.dataset.i !== undefined) return; drag = { x: e.clientX, y: e.clientY, v: Object.assign({}, S.view) }; });
    window.addEventListener("pointermove", (e) => {
      if (!drag) return;
      const m = $.geo.getScreenCTM();
      setView({ x: drag.v.x - (e.clientX - drag.x) / m.a, y: drag.v.y + (e.clientY - drag.y) / m.d, w: drag.v.w, h: drag.v.h });
    });
    window.addEventListener("pointerup", () => { drag = null; });
    $.geo.addEventListener("keydown", (e) => {
      const v = S.view, s = v.w * 0.1;
      const acts = { "+": () => zoomAt(center(), 1 / 1.5), "=": () => zoomAt(center(), 1 / 1.5), "-": () => zoomAt(center(), 1.5),
        "0": () => setView(defaultView()), f: () => setView(fitPoints()), d: () => setView(fitDomain()),
        ArrowLeft: () => setView({ x: v.x - s, y: v.y, w: v.w, h: v.h }), ArrowRight: () => setView({ x: v.x + s, y: v.y, w: v.w, h: v.h }),
        ArrowUp: () => setView({ x: v.x, y: v.y + s, w: v.w, h: v.h }), ArrowDown: () => setView({ x: v.x, y: v.y - s, w: v.w, h: v.h }) };
      if (acts[e.key]) { e.preventDefault(); acts[e.key](); }
    });
    window.addEventListener("resize", () => { size(); drawGeo(); drawLoss(); });
  }

  // Square plot sized to the space left by the header, toolbar and note (no document scrolling on desktop).
  function size() {
    let s;
    if (window.innerWidth < 1000) s = Math.min(window.innerWidth - 20, 640);
    else {
      for (let k = 0; k < 2; k++) {
        const h = $.main.clientHeight - $.tools.offsetHeight - $.note.offsetHeight - 24;
        s = Math.max(240, Math.floor(Math.min(h, window.innerWidth * 0.56)));
        $.geo.style.width = s + "px"; $.geo.style.height = s + "px"; $.tools.style.maxWidth = s + "px"; $.note.style.maxWidth = s + "px";
      }
    }
    $.geo.style.width = s + "px"; $.geo.style.height = s + "px";
    $.tools.style.maxWidth = s + "px"; $.note.style.maxWidth = s + "px";
  }

  // ---------- geometry view ----------
  function defaultView() { const m = 2 * S.ep.r; return { x: -1 - m, y: -1 - m, w: 2 + 2 * m, h: 2 + 2 * m }; }
  function fitDomain() { return defaultView(); }
  function square(x0, y0, x1, y1, m) {
    const w = Math.max(x1 - x0, y1 - y0) + 2 * m, cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
    return { x: cx - w / 2, y: cy - w / 2, w: w, h: w };
  }
  const curPts = () => { const a = att(); return a && a.points ? a.points.filter(finite) : []; };
  function fitPoints() {
    const p = curPts();
    if (!p.length) return fitDomain();
    const xs = p.map((q) => q[0]), ys = p.map((q) => q[1]);
    return square(Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys), 2 * S.ep.r);
  }
  function zoomSelected() {
    const a = att();
    if (S.pt === null || !a || !a.points) return;
    const p = a.points[S.pt], o = a.overlay ? a.overlay.points[S.pt] : null;
    const xs = [p[0] - S.ep.r, p[0] + S.ep.r], ys = [p[1] - S.ep.r, p[1] + S.ep.r];
    if (o) { xs.push(o.q[0]); ys.push(o.q[1]); }
    setView(square(Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys), S.ep.r));
  }
  function center() { const v = S.view; return { x: v.x + v.w / 2, y: v.y + v.h / 2 }; }
  function toData(cx, cy) {
    const pt = $.geo.createSVGPoint();
    pt.x = cx; pt.y = cy;
    const q = pt.matrixTransform($.geo.getScreenCTM().inverse());
    return { x: q.x, y: -q.y };
  }
  function zoomAt(p, f) { const v = S.view; setView({ x: p.x - (p.x - v.x) * f, y: p.y - (p.y - v.y) * f, w: v.w * f, h: v.h * f }); }
  function setView(v) { S.view = v; drawGeo(); }
  function toggle(name, btn) { S.toggles[name] = !S.toggles[name]; btn.setAttribute("aria-pressed", String(S.toggles[name])); drawGeo(); }
  // Text drawn at 11 user units then scaled, so browser minimum font sizes never inflate it.
  function label(x, y, px, s) {
    const t = sv("text", { transform: `translate(${x},${y}) scale(${px})`, "font-size": 11, fill: "#57606a", stroke: "none" });
    t.textContent = s;
    return t;
  }
  function niceStep(w) {
    const raw = w / 6, p = Math.pow(10, Math.floor(Math.log10(raw)));
    return [1, 2, 5, 10].map((k) => k * p).find((s) => s >= raw);
  }
  const NSS = { "vector-effect": "non-scaling-stroke" };
  function mark(p, px, shape, attrs) {
    const r = attrs.r || 4;
    const m = shape === "square" ? sv("rect", Object.assign({ x: p[0] - r * px, y: -p[1] - r * px, width: 2 * r * px, height: 2 * r * px }, NSS))
      : shape === "triangle" ? sv("path", Object.assign({ d: `M${p[0]},${-p[1] - 1.2 * r * px}L${p[0] + r * px},${-p[1] + 0.8 * r * px}L${p[0] - r * px},${-p[1] + 0.8 * r * px}Z` }, NSS))
        : sv("circle", Object.assign({ cx: p[0], cy: -p[1], r: r * px }, NSS));
    for (const k in attrs) if (k !== "r") m.setAttribute(k, attrs[k]);
    return m;
  }
  // Recorded snapshots at neighbouring request positions; no interpolation and no inferred point identity.
  function ghostSets() {
    const out = [];
    for (const [dir, n, shape, col] of [[-1, S.ghosts.before, "circle", "#4a5d75"], [1, S.ghosts.after, "triangle", "#b35900"]]) {
      for (let k = 1; k <= Math.min(3, n); k++) {
        const a = att(S.ai + dir * k);
        if (!a) continue;
        out.push({ dir: dir, gap: k, a: a, pts: a.overlay ? a.points.filter(finite) : [], shape: shape, col: col, opacity: GHOST_OPACITY[k - 1] });
      }
    }
    return out;
  }
  function drawGeo() {
    const g = $.geo, v = S.view, ep = S.ep, a = att();
    g.setAttribute("viewBox", `${v.x} ${-(v.y + v.h)} ${v.w} ${v.h}`);
    g.replaceChildren();
    const px = v.w / Math.max(1, g.clientWidth || 600);
    const step = niceStep(v.w), grid = sv("g", { stroke: "#eef1f4" });
    for (let x = Math.ceil(v.x / step) * step; x <= v.x + v.w; x += step) {
      grid.append(sv("line", Object.assign({ x1: x, x2: x, y1: -(v.y + v.h), y2: -v.y }, NSS)), label(x + 2 * px, -v.y - 3 * px, px, +x.toFixed(6)));
    }
    for (let y = Math.ceil(v.y / step) * step; y <= v.y + v.h; y += step) {
      grid.append(sv("line", Object.assign({ y1: -y, y2: -y, x1: v.x, x2: v.x + v.w }, NSS)), label(v.x + 2 * px, -y - 2 * px, px, +y.toFixed(6)));
    }
    g.append(grid, sv("rect", Object.assign({ x: -1, y: -1, width: 2, height: 2, fill: "none", stroke: "#57606a", "stroke-width": 1.5 }, NSS)));
    if (S.toggles.contour) for (const line of ep.geometry.contour) {
      g.append(sv("path", Object.assign({ d: line.map((p, i) => (i ? "L" : "M") + p[0] + "," + -p[1]).join("") + "Z", fill: "none", stroke: "#2f6fbf", "stroke-width": 1.6 }, NSS)));
    }
    if (S.toggles.witness) for (const p of ep.geometry.witness) {
      g.append(sv("path", Object.assign({ d: `M${p[0] - 3 * px},${-p[1]}h${6 * px}M${p[0]},${-p[1] - 3 * px}v${6 * px}`, stroke: "#8250df" }, NSS)));
    }
    const ghosts = ghostSets(), gl = sv("g", { "pointer-events": "none" });
    for (const s of ghosts) for (const p of s.pts) {
      gl.append(mark(p, px, s.shape, { r: 3, fill: "none", stroke: s.col, "stroke-width": 1.3, opacity: s.opacity, class: "ghost", "data-dir": String(s.dir), "data-gap": String(s.gap) }));
    }
    g.append(gl);
    const out = [];
    if (a && a.points) {
      const ov = a.overlay, sel = S.pt, pts = a.points;
      if (ov && S.toggles.circles) for (const o of ov.points) {
        g.append(sv("circle", Object.assign({ class: "rc", cx: o.p[0], cy: -o.p[1], r: ep.r, fill: "none", stroke: o.i === sel ? "#d97706" : "#6e7781",
          "stroke-width": o.i === sel ? 2 : 1, "stroke-dasharray": "2 3", "pointer-events": "none" }, NSS)));
      }
      if (ov && S.toggles.segments) for (const o of ov.points) {
        g.append(sv("line", Object.assign({ class: "seg", "data-s": String(o.i), x1: o.p[0], y1: -o.p[1], x2: o.q[0], y2: -o.q[1], stroke: o.i === sel ? "#0b5cad" : "#3b4a5a",
          "stroke-width": o.i === sel ? 2 : 1, "stroke-dasharray": o.i === sel ? "" : "1.5 2", "pointer-events": "none" }, NSS)));
        g.append(sv("circle", { class: "qend", cx: o.q[0], cy: -o.q[1], r: 1.6 * px, fill: "#0b5cad", "pointer-events": "none" }));
      }
      if (ov && S.toggles.violations && sel !== null && ov.points[sel]) for (const j of ov.points[sel].violates_with) {
        const p = ov.points[sel].p, q = ov.points[j].p;
        g.append(sv("line", Object.assign({ class: "vconn", x1: p[0], y1: -p[1], x2: q[0], y2: -q[1], stroke: "#d97706", "stroke-width": 2.5, "pointer-events": "none" }, NSS)));
      }
      pts.forEach((p, i) => {
        if (!finite(p)) { out.push(i); return; }
        if (p[0] < v.x || p[0] > v.x + v.w || p[1] < v.y || p[1] > v.y + v.h) out.push(i);
        const o = ov ? ov.points[i] : null, inDom = Math.abs(p[0]) <= 1 && Math.abs(p[1]) <= 1;
        const col = !o ? "#6e7781" : o.accuracy === "within" ? "#1a7f37" : o.accuracy === "not within" ? "#b3261e" : "#9a6700";
        if (o && S.toggles.violations && o.violates_with.length) {
          g.append(sv("circle", Object.assign({ class: "vring", cx: p[0], cy: -p[1], r: 7.5 * px, fill: "none", stroke: "#d97706", "stroke-width": 2, "stroke-dasharray": "3 2", "pointer-events": "none" }, NSS)));
        }
        const m = mark(p, px, inDom ? "circle" : "square", { class: "pt" + (inDom ? "" : " ood"), "data-i": String(i),
          fill: o && o.accuracy === "within" ? col : "#fff", stroke: col, "stroke-width": 1.6 });
        const t = sv("title");
        t.textContent = o ? `#${i} (${fmt(p[0])}, ${fmt(p[1])}); distance to curve in [${fmt(o.d_lo, 7)}, ${fmt(o.d_hi, 7)}]; |F| ${fmt(o.residual, 6)}; ${o.accuracy} eps`
          : `#${i} (${fmt(p[0])}, ${fmt(p[1])}); not scored`;
        m.append(t);
        m.addEventListener("click", (e) => { e.stopPropagation(); selectPoint(i); });
        g.append(m);
      });
      if (sel !== null && pts[sel] && finite(pts[sel])) g.append(sv("circle", Object.assign({ cx: pts[sel][0], cy: -pts[sel][1], r: 10 * px, fill: "none", stroke: "#f2a900", "stroke-width": 3, "pointer-events": "none" }, NSS)));
    }
    const notes = [];
    if (out.length) notes.push(`${out.length} point(s) outside view: #${out.slice(0, 10).join(", #")}${out.length > 10 ? " \u2026" : ""} (Points fits them)`);
    if (a && a.points && !a.overlay) notes.push("Coordinates shown privately; no loss, projection or constraint claim for this status.");
    if (ghosts.length) notes.push(ghosts.map((s) => `${s.dir < 0 ? "\u25CB earlier" : "\u25B3 later"} ${s.gap}: request ${s.a.request_index} (${s.pts.length ? s.pts.length + " pts" : "no evaluable points, " + s.a.status})`).join("; "));
    if (!notes.length) notes.push("\u25CF within eps \u25CB not within \u25A1 outside domain; dashed ring: another centre within r; dotted circle: radius r; dotted segment: certified near-nearest curve point (approximate endpoint).");
    $.note.textContent = notes.join(" \u00B7 ");
  }

  // ---------- selection ----------
  function selectEpisode(i) {
    stopPlay();
    S.ep = DATA.episodes[i];
    $.epSel.value = String(i);
    S.view = defaultView();
    S.range = null; $.rFrom.value = ""; $.rTo.value = "";
    $.aSel.replaceChildren();
    S.ep.attempts.forEach((a, k) => $.aSel.append(el("option", { value: String(k) }, `#${a.request_index} ${a.attempt ? "" : "overflow "}${a.status}`)));
    $.slider.max = String(Math.max(0, S.ep.attempts.length - 1));
    buildTranscript();
    setAttempt(0);
  }
  function setAttempt(k) {
    const n = S.ep.attempts.length;
    S.ai = n ? Math.max(0, Math.min(n - 1, k)) : 0;
    S.pt = null;
    if (n) { $.aSel.value = String(S.ai); $.slider.value = String(S.ai); }
    renderAttempt();
  }
  function selectPoint(i) {
    S.pt = i;
    renderStatus();
    if (S.tab === "points") {
      for (const r of $.panel.querySelectorAll("tr[data-i]")) r.classList.toggle("sel", +r.dataset.i === i);
      scrollWithin($.panel, $.panel.querySelector(`tr[data-i="${i}"]`));
    }
    drawGeo();
  }
  function renderAttempt() {
    $.prev.disabled = S.ai <= 0;
    $.next.disabled = S.ai >= S.ep.attempts.length - 1;
    renderStatus();
    drawGeo();
    drawLoss();
    renderTab();
  }
  function renderStatus() {
    const a = att(), ep = S.ep;
    $.status.replaceChildren();
    if (!a) {
      $.status.append(el("div", { class: "l1" }, `No submissions. Stop: ${ep.stop.reason}.`), el("div", null, ep.id), el("div", { class: "note" }, "\u00A0"));
      return;
    }
    const l1 = el("div", { class: "l1" });
    l1.append(`Request ${a.request_index} \u00B7 ${a.attempt ? "attempt " + a.attempt : "overflow"} \u00B7 ${a.status} \u00B7 `);
    l1.append(a.feasible === null ? el("span", null, "\u2014 not evaluated") : el("span", { class: a.feasible ? "ok" : "bad" }, a.feasible ? "\u2713 feasible" : "\u2717 infeasible"));
    l1.append(` \u00B7 used ${a.used} / remaining ${a.remaining} \u00B7 event ${a.event_id}${S.ai === ep.attempts.length - 1 ? " \u00B7 stop: " + ep.stop.reason : ""}`);
    const parts = [a.loss === null ? "no loss" : `total loss ${fmt(a.loss)}`];
    if (a.constraints) {
      const dom = a.constraints.indexOf("Coordinate domain constraint violated.") >= 0, exc = a.constraints.indexOf("Exclusion neighborhood constraint violated.") >= 0;
      parts.push(dom ? "\u2717 domain" : "\u2713 domain", exc ? "\u2717 exclusion" : "\u2713 exclusion");
    }
    if (a.g !== null) parts.push(`G ${a.g}/${ep.n} and Q ${fmt(a.q, 4)} (private)`);
    let l3 = "Select a point (click it, or a row in Points) for its details.";
    if (S.pt !== null && a.points && a.points[S.pt]) {
      const p = a.points[S.pt], o = a.overlay ? a.overlay.points[S.pt] : null;
      l3 = o ? `#${S.pt} p=(${fmt(p[0], 7)}, ${fmt(p[1], 7)}) \u2192 q\u2248(${fmt(o.q[0], 7)}, ${fmt(o.q[1], 7)}) \u00B7 distance [${fmt(o.d_lo, 7)}, ${fmt(o.d_hi, 7)}] \u00B7 |F| ${fmt(o.residual, 6)} \u00B7 ${o.accuracy} eps \u00B7 ${o.domain_ok ? "in domain" : "\u2717 outside domain"} \u00B7 ${o.violates_with.length ? "\u2717 within r of #" + o.violates_with.join(", #") : "no centre within r"}`
        : `#${S.pt} p=(${fmt(p[0], 7)}, ${fmt(p[1], 7)}) \u00B7 not scored (${a.status})`;
    }
    const l2 = el("div", null, parts.join(" \u00B7 ")), n3 = el("div", { class: "note" }, l3);
    for (const e of [l1, l2, n3]) e.title = e.textContent;
    $.status.append(l1, l2, n3);
  }

  // ---------- loss history ----------
  function drawLoss() {
    const g = $.loss, A = S.ep.attempts;
    g.replaceChildren();
    const W = Math.max(320, Math.round(g.clientWidth || 640)), H = 150, L = 46, R = 8, T = 8, B = 30;
    g.setAttribute("viewBox", `0 0 ${W} ${H}`);
    const lastReq = A.length ? A[A.length - 1].request_index : 1;
    const [from, to] = S.range || [1, Math.max(lastReq, 10)];
    const shown = A.map((a, k) => [a, k]).filter(([a]) => a.request_index >= from && a.request_index <= to);
    const X = (r) => L + (r - from + 0.5) / (to - from + 1) * (W - L - R);
    const logs = shown.filter(([a]) => a.loss !== null && a.loss > 0).map(([a]) => Math.log10(a.loss));
    const lo = logs.length ? Math.floor(Math.min(...logs)) : -1, hi = logs.length ? Math.ceil(Math.max(...logs)) : 1;
    const yBot = H - B, Y = (lg) => yBot - (lg - lo) / Math.max(1, hi - lo) * (yBot - T), yZero = yBot + 9, yNone = yBot + 19;
    const lab = (x, y, s, anchor) => { const t = sv("text", { x: x, y: y, "font-size": 10, fill: "#57606a", "text-anchor": anchor || "end" }); t.textContent = s; g.append(t); };
    g.append(sv("line", { x1: L, x2: W - R, y1: yBot, y2: yBot, stroke: "#8c959f" }), sv("line", { x1: L, x2: L, y1: T, y2: yNone + 4, stroke: "#8c959f" }));
    const stepE = Math.max(1, Math.ceil((hi - lo) / 4));
    for (let e = lo; e <= hi; e += stepE) { lab(L - 3, Y(e) + 3, "1e" + e); g.append(sv("line", { x1: L, x2: W - R, y1: Y(e), y2: Y(e), stroke: "#eef1f4" })); }
    lab(L - 3, yZero + 3, "0"); lab(L - 3, yNone + 3, "none");
    const span = to - from + 1, stepX = span <= 12 ? 1 : span <= 30 ? 5 : 10;
    for (let r = Math.max(from, Math.ceil(from / stepX) * stepX); r <= to; r += stepX) lab(X(r), H - 2, String(r), "middle");
    for (const [a, k] of shown) {
      const x = X(a.request_index), y = a.loss === null ? yNone : a.loss > 0 ? Y(Math.log10(a.loss)) : yZero;
      const m = a.loss === null ? sv("path", { d: `M${x - 3.5},${y - 3.5}l7,7m0,-7l-7,7`, stroke: a.phase === "overflow" ? "#8c959f" : "#b3261e", "stroke-width": 1.8 })
        : sv("circle", { cx: x, cy: y, r: 4, fill: a.feasible ? "#1a7f37" : "#fff", stroke: a.feasible ? "#1a7f37" : "#b3261e", "stroke-width": 1.6 });
      const t = sv("title"); t.textContent = `request ${a.request_index}: ${a.status}${a.loss === null ? "" : ", loss " + fmt(a.loss)}`; m.append(t);
      const hit = sv("rect", { x: x - 6, y: y - 6, width: 12, height: 12, fill: "transparent", class: "lm", "data-k": String(k) });
      hit.addEventListener("click", () => setAttempt(k));
      g.append(m, hit);
      if (k === S.ai) g.append(sv("circle", { cx: x, cy: y, r: 8, fill: "none", stroke: "#f2a900", "stroke-width": 2.5, "pointer-events": "none" }));
    }
    if (lastReq >= from && lastReq <= to) {
      const xs = X(lastReq + 0.5);
      g.append(sv("line", { x1: xs, x2: xs, y1: T, y2: yNone + 4, stroke: "#57606a", "stroke-dasharray": "4 3" }));
      lab(Math.min(xs + 3, W - R), T + 8, "stop: " + S.ep.stop.reason, xs > W - 170 ? "end" : "start");
    }
  }

  // ---------- tabs ----------
  function setTab(k) {
    S.tab = k;
    for (const n in $.tabBtns) { $.tabBtns[n].setAttribute("aria-selected", String(n === k)); $.tabBtns[n].tabIndex = n === k ? 0 : -1; }
    $.panel.setAttribute("aria-labelledby", "tab-" + k);
    if (S.ep) renderTab();
  }
  function renderTab() {
    const a = att(), k = S.tab;
    $.panel.replaceChildren();
    $.panel.scrollTop = 0;
    if (k === "points") {
      if (!a || !a.points) { $.panel.append(el("p", { class: "note" }, a ? `No trustworthy coordinates for request ${a.request_index} (${a.status}).` : "No submissions.")); return; }
      const t = el("table", { "aria-label": "Points of the selected attempt (private diagnostics)" }), head = el("tr");
      ["#", "x", "y", "qx", "qy", "distance [lo, hi]", "|F(p)|", "eps", "excl.", "domain"].forEach((h) => head.append(el("th", { scope: "col" }, h)));
      t.append(head);
      a.points.forEach((p, i) => {
        const o = a.overlay ? a.overlay.points[i] : null, r = el("tr", { "data-i": String(i), tabindex: "0" });
        const cells = o ? [i, fmt(p[0], 6), fmt(p[1], 6), fmt(o.q[0], 6), fmt(o.q[1], 6), `[${fmt(o.d_lo, 5)}, ${fmt(o.d_hi, 5)}]${o.projection === "certified" ? "" : " unresolved"}`,
          fmt(o.residual, 5), o.accuracy === "within" ? "\u2713 yes" : o.accuracy === "not within" ? "\u2717 no" : "? unres.",
          o.violates_with.length ? "\u2717 #" + o.violates_with.join(",#") : "\u2713", o.domain_ok ? "\u2713 in" : "\u2717 out"]
          : [i, fmt(p[0], 6), fmt(p[1], 6), "\u2014", "\u2014", "\u2014", "\u2014", "\u2014", "\u2014", Math.abs(p[0]) <= 1 && Math.abs(p[1]) <= 1 ? "in" : "out"];
        cells.forEach((c) => r.append(el("td", null, c)));
        if (i === S.pt) r.classList.add("sel");
        r.addEventListener("click", () => selectPoint(i));
        r.addEventListener("focus", () => { if (S.pt !== i) selectPoint(i); });
        r.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); selectPoint(i); } });
        t.append(r);
      });
      $.panel.append(t);
    } else if (k === "code") {
      if (!a) return;
      const box = el("pre", { class: "code" });
      if (a.code_html !== null) box.innerHTML = a.code_html; // Pygments output: every source character is HTML-escaped
      else box.textContent = a.raw_args_text || "(no code)";
      $.panel.append(el("div", { class: "meta" }, `Submitted code, request ${a.request_index}, event ${a.event_id}; private execution status: ${a.execution || "not executed"}`), box,
        el("div", { class: "meta" }, "Public tool response sent to the model:"), el("pre", { class: "code" }, a.feedback));
    } else if (k === "transcript") {
      $.panel.append($.tr);
      for (const m of $.tr.querySelectorAll(".msg")) m.classList.toggle("selected", !!a && m.dataset.req === String(a.request_index));
      scrollWithin($.panel, $.tr.querySelector(".msg.selected"));
    } else {
      const dl = el("dl");
      for (const [kk, v] of S.ep.certificate) dl.append(el("dt", null, kk), el("dd", null, v));
      const om = DATA.overlay_meta;
      dl.append(el("dt", null, "overlay"), el("dd", null, `derived from saved events; projection tolerance ${om.projection_tol}; code ${om.code_sha}${om.code_dirty ? " (uncommitted changes)" : ""}`));
      $.panel.append(dl);
    }
  }
  function buildTranscript() {
    $.tr = el("div");
    for (const m of S.ep.transcript) {
      const box = el("div", { class: "msg " + m.kind });
      if (m.request_index !== null && m.request_index !== undefined) box.dataset.req = String(m.request_index);
      box.append(el("div", { class: "meta" }, m.meta));
      if (m.text !== null && m.text !== undefined) box.append(el("pre", null, m.text));
      if (m.code_html) { const c = el("pre", { class: "code" }); c.innerHTML = m.code_html; box.append(c); } // Pygments-escaped
      $.tr.append(box);
    }
  }

  // ---------- playback (discrete recorded snapshots, initially paused) ----------
  function tick() { if (S.ai >= S.ep.attempts.length - 1) { stopPlay(); return; } setAttempt(S.ai + 1); if (S.ai >= S.ep.attempts.length - 1) stopPlay(); }
  function stopPlay() { if (S.timer) clearInterval(S.timer); S.timer = null; if ($.play) { $.play.textContent = "Play"; $.play.setAttribute("aria-pressed", "false"); } }
  function togglePlay() {
    if (S.timer) { stopPlay(); return; }
    if (S.ai >= S.ep.attempts.length - 1) return;
    S.timer = setInterval(tick, +$.speed.value);
    $.play.textContent = "Pause"; $.play.setAttribute("aria-pressed", "true");
  }

  // ---------- self-test: drives the real controls; read by headless Edge (--dump-dom) ----------
  function selftest() {
    const R = [], chk = (name, ok, detail) => R.push({ name: name, ok: !!ok, detail: detail === undefined ? null : detail });
    const de = document.documentElement;
    const noScroll = () => de.scrollHeight <= de.clientHeight + 1 && de.scrollWidth <= de.clientWidth + 1;
    const ratio = () => { const m = $.geo.getScreenCTM(); return Math.abs(m.a / m.d); };
    const same = (u, w) => ["x", "y", "w", "h"].every((k) => Math.abs(u[k] - w[k]) < 1e-12);
    const inside = (p, v) => p[0] >= v.x && p[0] <= v.x + v.w && p[1] >= v.y && p[1] <= v.y + v.h;
    const count = (sel) => $.geo.querySelectorAll(sel).length;
    const demos = DATA.episodes.map((e, i) => [e, i]).filter((x) => x[0].kind === "demo");
    const pick = demos.reduce((b, x) => Math.abs(x[0].n - 85) < Math.abs(b[0].n - 85) ? x : b);
    selectEpisode(pick[1]);
    const N = S.ep.n, A = S.ep.attempts, role = (r) => A.findIndex((a) => a.request_index === r);
    chk("no_document_scroll_default", noScroll(), [de.scrollWidth, de.scrollHeight, de.clientWidth, de.clientHeight]);
    chk("essential_controls_visible", [$.geo, $.status, $.aSel, $.slider, $.loss, $.tabs].every((e) => {
      const b = e.getBoundingClientRect(); return b.bottom <= window.innerHeight + 1 && b.right <= window.innerWidth + 1 && b.height > 0; }));
    chk("equal_scale_default", Math.abs(ratio() - 1) < 0.01, ratio());
    setAttempt(role(2));
    const ov = att().overlay;
    chk("witness_overlay_counts", count("line.seg") === N && count("circle.rc") === N && count("circle.qend") === N && ov.points.length === N, [count("line.seg"), count("circle.rc"), N]);
    chk("segment_endpoints_match_sidecar", ov.points.every((o) => { const l = $.geo.querySelector(`line.seg[data-s="${o.i}"]`);
      return l && +l.getAttribute("x2") === o.q[0] && +l.getAttribute("y2") === -o.q[1] && +l.getAttribute("x1") === o.p[0]; }));
    chk("projections_certified", A.every((a) => !a.overlay || a.overlay.points.every((o) => o.projection === "certified" && o.d_hi - o.d_lo <= 1e-5)));
    setAttempt(role(1));
    chk("high_loss_overlay_counts", count("line.seg") === N && count("circle.rc") === N);
    setAttempt(role(3));
    chk("duplicate_both_flagged", count("circle.vring") === 2 && att().overlay.pairs.length === 1, att().overlay.pairs);
    const dupI = att().overlay.pairs[0][0];
    $.geo.querySelector(`.pt[data-i="${dupI}"]`).dispatchEvent(new MouseEvent("click", { bubbles: true }));
    chk("selected_violation_connector", S.pt === dupI && count("line.vconn") === 1);
    setAttempt(role(4));
    chk("domain_violation_marks", count(".pt.ood") === 2 && count("circle.vring") === 2);
    $.fitP.click();
    chk("fit_points_includes_out_of_domain", curPts().every((p) => inside(p, S.view)) && Math.abs(ratio() - 1) < 0.01);
    setAttempt(role(5));
    chk("wrong_count_points_without_claims", count(".pt") === N - 1 && count("line.seg") === 0 && count("circle.vring") === 0 && $.status.textContent.indexOf("no loss") >= 0);
    setAttempt(role(6));
    chk("unevaluable_attempt_no_invented_values", count(".pt") === 0 && count("line.seg") === 0 && $.status.textContent.indexOf("no loss") >= 0);
    const syncOk = [0, role(4), A.length - 1, role(6)].map((k) => {
      setAttempt(k); const a = att(); setTab("code");
      const code = $.panel.textContent.indexOf(a.feedback) >= 0; setTab("transcript");
      const m = $.panel.querySelector(".msg.selected"); setTab("points");
      return $.aSel.value === String(k) && $.slider.value === String(k) && $.status.textContent.indexOf(a.event_id) >= 0 && code
        && !!m && m.dataset.req === String(a.request_index) && count(".pt") === (a.points ? a.points.filter(finite).length : 0);
    });
    chk("first_middle_final_unevaluable_synchronised", syncOk.every(Boolean), syncOk);
    $.reset.click();
    const v0 = Object.assign({}, S.view);
    $.zin.click(); chk("zoom_in", S.view.w < v0.w); chk("equal_scale_zoomed", Math.abs(ratio() - 1) < 0.01, ratio());
    $.zout.click(); chk("zoom_out", Math.abs(S.view.w - v0.w) < 1e-9);
    const r = $.geo.getBoundingClientRect();
    $.geo.dispatchEvent(new WheelEvent("wheel", { deltaY: -120, clientX: r.left + r.width * 0.3, clientY: r.top + r.height * 0.3, bubbles: true, cancelable: true }));
    chk("wheel_zoom_pointer_centred", S.view.w < v0.w && Math.abs(S.view.x - v0.x) > 1e-9);
    const vb = Object.assign({}, S.view);
    $.geo.dispatchEvent(new PointerEvent("pointerdown", { clientX: r.left + 100, clientY: r.top + 100, bubbles: true }));
    window.dispatchEvent(new PointerEvent("pointermove", { clientX: r.left + 160, clientY: r.top + 130, bubbles: true }));
    window.dispatchEvent(new PointerEvent("pointerup", { bubbles: true }));
    chk("drag_pan", S.view.x < vb.x && S.view.y > vb.y);
    const vk = Object.assign({}, S.view);
    $.geo.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowRight", bubbles: true }));
    $.geo.dispatchEvent(new KeyboardEvent("keydown", { key: "+", bubbles: true }));
    chk("keyboard_pan_zoom", S.view.x > vk.x && S.view.w < vk.w);
    $.reset.click(); chk("reset", same(S.view, defaultView()));
    $.fitD.click(); chk("fit_domain", inside([-1, -1], S.view) && inside([1, 1], S.view));
    setAttempt(role(2));
    $.zin.click();
    const vz = Object.assign({}, S.view);
    S.pt = 2;
    $.next.click();
    chk("viewport_persists_and_point_cleared", same(S.view, vz) && S.pt === null && S.ai === role(3));
    $.prev.click(); chk("prev_button", S.ai === role(2));
    $.geo.querySelector('.pt[data-i="3"]').dispatchEvent(new MouseEvent("click", { bubbles: true }));
    chk("point_click_selects_row", S.pt === 3 && $.panel.querySelector('tr[data-i="3"]').classList.contains("sel"));
    const row = $.panel.querySelector('tr[data-i="5"]');
    row.focus(); row.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
    chk("row_keyboard_selects", S.pt === 5 && row.classList.contains("sel"));
    $.zsel.click();
    chk("zoom_to_selected", inside(att().points[5], S.view) && S.view.w <= 6 * S.ep.r + 1e-9);
    for (const [btn, sel] of [[$.tSeg, "line.seg"], [$.tCirc, "circle.rc"]]) {
      const before = count(sel); btn.click(); const off = count(sel); btn.click();
      chk("toggle_" + sel, before === N && off === 0 && count(sel) === N && btn.getAttribute("aria-pressed") === "true");
    }
    $.loss.querySelector(`rect.lm[data-k="${role(4)}"]`).dispatchEvent(new MouseEvent("click", { bubbles: true }));
    chk("history_click_selects", S.ai === role(4));
    setTab("code");
    chk("synchronised_panels", $.aSel.value === String(S.ai) && $.slider.value === String(S.ai) && $.status.textContent.indexOf(att().event_id) >= 0
      && $.panel.textContent.indexOf(att().feedback.split("\n")[0]) >= 0);
    setTab("transcript");
    const selMsg = $.panel.querySelector(".msg.selected");
    chk("transcript_synchronised", !!selMsg && selMsg.dataset.req === String(att().request_index));
    $.tabBtns.transcript.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowRight", bubbles: true }));
    chk("tabs_keyboard", S.tab === "curve");
    setTab("points");
    $.rFrom.value = "3"; $.rTo.value = "5"; $.rFrom.dispatchEvent(new Event("change"));
    chk("history_range", $.loss.querySelectorAll("rect.lm").length === 3);
    $.rReset.click(); chk("history_range_reset", $.loss.querySelectorAll("rect.lm").length === A.length);
    $.slider.value = "0"; $.slider.dispatchEvent(new Event("input"));
    chk("slider_selects", S.ai === 0 && $.aSel.value === "0");
    $.aSel.value = String(A.length - 1); $.aSel.dispatchEvent(new Event("change"));
    chk("selector_selects_final", S.ai === A.length - 1 && $.slider.value === String(A.length - 1));
    chk("playback_initially_paused", S.timer === null && $.play.getAttribute("aria-pressed") === "false");
    setAttempt(A.length - 3);
    $.play.click();
    chk("play_starts", S.timer !== null && $.play.getAttribute("aria-pressed") === "true");
    tick(); tick();
    chk("playback_stops_at_final", S.timer === null && S.ai === A.length - 1);
    const mid = role(4);
    setAttempt(mid);
    chk("ghosts_default_off", count(".ghost") === 0);
    $.gB.value = "2"; $.gB.dispatchEvent(new Event("change"));
    $.gA.value = "3"; $.gA.dispatchEvent(new Event("change"));
    const want = [mid - 1, mid - 2, mid + 1, mid + 2, mid + 3].filter((k) => k >= 0 && k < A.length).reduce((s, k) => s + (A[k].overlay ? A[k].points.filter(finite).length : 0), 0);
    const gl = [...$.geo.querySelectorAll(".ghost")];
    const op = (list, dir, gap) => { const e = list.find((x) => x.dataset.dir === String(dir) && x.dataset.gap === String(gap)); return e ? +e.getAttribute("opacity") : null; };
    chk("ghost_counts_exact", gl.length === want, [gl.length, want]);
    chk("ghost_gaps_preserved", op(gl, -1, 1) === GHOST_OPACITY[0] && op(gl, -1, 2) === GHOST_OPACITY[1] && op(gl, 1, 1) === null
      && op(gl, 1, 2) === null && op(gl, 1, 3) === GHOST_OPACITY[2], [op(gl, -1, 1), op(gl, -1, 2), op(gl, 1, 1), op(gl, 1, 2), op(gl, 1, 3)]);
    setAttempt(role(1));
    const g1 = [...$.geo.querySelectorAll(".ghost")];
    chk("ghost_fading_monotone", op(g1, 1, 1) > op(g1, 1, 2) && op(g1, 1, 2) > op(g1, 1, 3) && op(gl, -1, 1) > op(gl, -1, 2) && op(g1, -1, 1) === null,
      [op(g1, 1, 1), op(g1, 1, 2), op(g1, 1, 3)]);
    setAttempt(mid);
    chk("ghost_failed_attempts_listed", $.note.textContent.indexOf("no evaluable points, point_count") >= 0 && $.note.textContent.indexOf("no evaluable points, safety_denied") >= 0, $.note.textContent);
    chk("ghost_window_bounded", (setAttempt(A.length - 1), $.gA.value === "3" && count(".ghost") === [1, 2].reduce((s, k) => s + (A[A.length - 1 - k].overlay ? A[A.length - 1 - k].points.length : 0), 0)));
    setAttempt(mid);
    chk("ghosts_do_not_intercept", gl.every((x) => x.parentNode.getAttribute("pointer-events") === "none"));
    $.geo.querySelector('.pt[data-i="1"]').dispatchEvent(new MouseEvent("click", { bubbles: true }));
    chk("selection_unaffected_by_ghosts", S.pt === 1);
    $.gB.value = "0"; $.gB.dispatchEvent(new Event("change")); $.gA.value = "0"; $.gA.dispatchEvent(new Event("change"));
    chk("ghosts_off", count(".ghost") === 0);
    chk("no_document_scroll_after_interaction", noScroll(), [de.scrollWidth, de.scrollHeight, de.clientWidth, de.clientHeight]);
    const other = demos.find((x) => x[1] !== pick[1])[1];
    $.zin.click();
    $.epSel.value = String(other); $.epSel.dispatchEvent(new Event("change"));
    chk("viewport_resets_on_curve_change", same(S.view, defaultView()) && S.ep.id === DATA.episodes[other].id);
    $.geo.style.width = "380px"; $.geo.style.height = "380px"; drawGeo();
    chk("equal_scale_resized", Math.abs(ratio() - 1) < 0.01, ratio());
    size(); drawGeo();
    chk("no_external_resources", !document.querySelector("img[src],link[href],script[src],iframe"));
    $.selftest.textContent = JSON.stringify({ selftest: "e002-viewer", passed: R.every((c) => c.ok), viewport: [window.innerWidth, window.innerHeight], checks: R });
  }

  // ---------- start (URL fragment can preselect state for screenshots) ----------
  layout();
  setTab("points");
  const q = new URLSearchParams(location.hash.slice(1));
  selectEpisode(Math.max(0, DATA.episodes.findIndex((e) => e.id === q.get("ep"))));
  size();
  if (q.get("view")) { const p = q.get("view").split(",").map(Number); if (p.length === 3 && p.every(Number.isFinite)) S.view = { x: p[0], y: p[1], w: p[2], h: p[2] }; }
  if (q.get("a")) { const k = S.ep.attempts.findIndex((a) => String(a.request_index) === q.get("a")); if (k >= 0) setAttempt(k); }
  if (q.get("tab")) setTab(q.get("tab"));
  const clamp3 = (v) => Math.max(0, Math.min(3, Math.floor(+v) || 0));
  if (q.get("before")) { S.ghosts.before = clamp3(q.get("before")); $.gB.value = String(S.ghosts.before); }
  if (q.get("after")) { S.ghosts.after = clamp3(q.get("after")); $.gA.value = String(S.ghosts.after); }
  if (q.get("pt")) selectPoint(+q.get("pt"));
  drawGeo();
  drawLoss();
  if (q.has("selftest")) selftest();
})();
