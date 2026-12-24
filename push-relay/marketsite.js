import { SCENE_JS } from './marketscene.js';

const UI_JS = String.raw`
{
  const root = document.documentElement, main = document.getElementById("page");
  const one = (query, el) => (el || document).querySelector(query), all = (query, el) => [...(el || document).querySelectorAll(query)];
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches, finger = matchMedia("(hover: none)").matches;
  const BASE = new URL(document.currentScript.src).pathname.replace(/\/assets\/site\.js$/, "");

  const zoom = () => {
    const side = innerWidth > innerHeight ? Math.max(screen.width, screen.height) : Math.min(screen.width, screen.height);
    root.style.setProperty("--z", Math.max(.5, root.clientWidth / side || 1).toFixed(3));
  };
  zoom(); addEventListener("resize", zoom);

  let scene = { figure() {}, plot() {}, ripple() {}, leave() {} };
  try { scene = makeScene(); } catch (error) { root.classList.add("flat"); console.warn(error); }

  const bar = one(".top"), solid = () => bar && bar.classList.toggle("solid", scrollY > 24);
  addEventListener("scroll", solid, { passive: true }); solid();
  if (!main) return;

  let busy = false;
  const mood = () => {
    const seat = one(".seat", main), box = document.activeElement;
    scene.figure(seat ? busy || box && box.matches && box.matches(".search input") ? "lens" : seat.dataset.figure : null, seat);
  };
  document.addEventListener("focusin", e => { if (e.target.closest(".search")) mood(); });
  document.addEventListener("focusout", e => { if (e.target.closest && e.target.closest(".search")) setTimeout(mood, 0); });

  const cut = title => {
    const text = title.textContent, words = text.split(/\s+/).filter(Boolean), pieces = window.Intl && Intl.Segmenter ? word => [...new Intl.Segmenter().segment(word)].map(s => s.segment) : word => [...word];
    const letters = [], apart = !!one(".l", title); title.setAttribute("aria-label", text); title.replaceChildren();
    words.forEach((word, i) => {
      const line = document.createElement("span"); line.className = apart ? "l" : "w"; line.setAttribute("aria-hidden", "true"); if (i) title.append(" ");
      const host = apart ? line.appendChild(document.createElement("span")) : line; host.className = "w";
      if (apart) line.className = "l";
      pieces(word).forEach(char => { const c = document.createElement("span"); c.className = "c"; c.textContent = char; host.append(c); letters.push(c); });
      title.append(line);
    });
    return letters;
  };
  const depth = (title, rest) => {
    const cs = calm ? [] : cut(title); if (!cs.length) return;
    const deep = cs.map(() => [0, 0]), lean = cs.map(() => [0, 0]), tail = [0, 0]; let at = -1, from = 0, px = 0, py = 0, raf = 0, last = 0, spots = null;
    const measure = () => {
      cs.forEach(c => { c.style.transform = ""; }); const b = title.getBoundingClientRect();
      spots = cs.map(c => { const a = c.getBoundingClientRect(); return { x: a.left - b.left, y: a.top - b.top, w: a.width, h: a.height, mid: a.left + a.width / 2 - b.left - b.width / 2 }; });
    };
    const find = (X, Y) => { if (!spots) measure(); const b = title.getBoundingClientRect(); return spots.findIndex(s => X >= b.left + s.x && X < b.left + s.x + s.w && Y >= b.top + s.y && Y < b.top + s.y + s.h); };
    const spring = (s, to, k, dt) => { s[1] += (k * k * (to - s[0]) - 1.7 * k * s[1]) * dt; s[0] += s[1] * dt; return Math.abs(to - s[0]) + Math.abs(s[1]) * .1; };
    const step = now => {
      raf = 0; if (!title.isConnected) return; const span = Math.min(.05, (now - last) / 1000 || .016), n = Math.ceil(span / .009), dt = span / n; last = now; let left = 0; if (at >= 0) from = at; if (!spots) measure();
      const o = spots[from], far = spots.map(s => Math.hypot(s.x + s.w / 2 - o.x - o.w / 2, (s.y - o.y) * .8) / (o.h * .62));
      for (let q = 0; q < n; q++) {
        left = 0; let sum = 0;
        cs.forEach((c, i) => { left += spring(deep[i], at < 0 ? 0 : Math.pow(.56, far[i]), 9 / (1 + far[i] * .22), dt); left += spring(lean[i], i === at ? px : -Math.sign(spots[i].mid - o.mid) * deep[i][0] * .5, 8, dt); sum += deep[i][0]; });
        left += spring(tail, Math.min(1, sum / 3), 6, dt);
      }
      cs.forEach((c, i) => {
        const z = deep[i][0] * 520; c.style.transform = z < .6 && Math.abs(lean[i][0]) < .002 ? "" : "translate3d(" + (spots[i].mid * z / 1000).toFixed(1) + "px,0," + (-z).toFixed(1) + "px) rotateY(" + (lean[i][0] * 24).toFixed(2) + "deg) rotateX(" + (i === at ? -py * 16 * deep[i][0] : 0).toFixed(2) + "deg)";
      });
      rest.forEach((el, i) => { el.style.transform = tail[0] < .002 ? "" : "scale(" + (1 - tail[0] * .03 / (1 + i * .35)).toFixed(4) + ")"; });
      if (left > .004) raf = requestAnimationFrame(step);
    };
    const go = () => { if (!raf) { last = performance.now() - 16; raf = requestAnimationFrame(step); } }, out = () => { if (at >= 0) { at = -1; go(); } };
    const over = e => {
      const i = find(e.clientX, e.clientY); if (i < 0) return out();
      const b = title.getBoundingClientRect(), s = spots[i]; px = (e.clientX - b.left - s.x) / s.w * 2 - 1; py = (e.clientY - b.top - s.y) / s.h * 2 - 1; at = i; go();
    };
    title.addEventListener("pointermove", over); title.addEventListener("pointerdown", over);
    ["pointerleave", "pointerup", "pointercancel"].forEach(kind => title.addEventListener(kind, e => { if (kind !== "pointerup" || e.pointerType !== "mouse") out(); }));
    const forget = () => { spots = null; }; if (window.ResizeObserver) new ResizeObserver(forget).observe(title); if (document.fonts) document.fonts.ready.then(forget);
  };

  const seenBy = window.IntersectionObserver && !calm ? new IntersectionObserver(list => list.forEach(e => {
    if (!e.isIntersecting) return; seenBy.unobserve(e.target); e.target.classList.add("in"); setTimeout(() => e.target.classList.remove("rv", "in"), 1500);
  }), { rootMargin: "0px 0px -5% 0px" }) : null;
  const reveal = (el, everything) => { if (seenBy) all(".card,.sheet,.none", el).forEach((block, i) => { if (!everything && block.getBoundingClientRect().top < innerHeight) return; block.style.setProperty("--k", i % 3); block.classList.add("rv"); seenBy.observe(block); }); };

  const middle = window.IntersectionObserver && finger ? new IntersectionObserver(list => list.forEach(e => e.target.classList.toggle("lit", e.isIntersecting)), { rootMargin: "-40% 0px -40% 0px" }) : null;

  const settle = (el, everything, still) => { if (!still) reveal(el, everything); if (middle) all(".card", el).forEach(card => middle.observe(card)); };
  const arrive = (everything, still) => {
    const title = one("h1", main); if (title) depth(title, all(".lede,.search,.tabs,.facts,.badge,.actions", title.closest(".say,.who,.alone") || title));
    settle(main, everything, still); mood(); scene.plot();
  };
  if (window.ResizeObserver) new ResizeObserver(() => scene.plot()).observe(main);

  const known = new Map(), asked = new Map(); let turn = 0;
  const keyOf = url => url.pathname + url.search, inside = url => url.origin === location.origin && (url.pathname === BASE + "/" || url.pathname.startsWith(BASE + "/p/") || url.pathname.startsWith(BASE + "/u/"));
  const keep = (key, sheet) => { known.delete(key); known.set(key, sheet); if (known.size > 14) known.delete(known.keys().next().value); return sheet; };
  const read = (url, again) => {
    const key = keyOf(url); if (again && known.has(key)) return Promise.resolve(known.get(key)); if (asked.has(key)) return asked.get(key);
    const job = fetch(url.href, { headers: { accept: "text/html" }, credentials: "same-origin" }).then(response => {
      if (!/text\/html/.test(response.headers.get("content-type") || "")) throw new Error("not a page"); return response.text();
    }).then(html => {
      const doc = new DOMParser().parseFromString(html, "text/html"), next = doc.getElementById("page"); if (!next) throw new Error("not a page");
      return keep(key, { title: doc.title, html: next.innerHTML });
    }).finally(() => asked.delete(key));
    asked.set(key, job); return job;
  };
  const wait = ms => new Promise(done => setTimeout(done, ms));
  const show = (sheet, url) => { main.innerHTML = sheet.html; document.title = sheet.title; const home = one(".top nav a"); if (home) home.classList.toggle("on", url.pathname === BASE + "/"); };
  const park = () => { try { history.replaceState({ y: Math.round(scrollY) }, ""); } catch (error) { } };

  const list = (sheet, back) => {
    const next = document.createElement("template"); next.innerHTML = sheet.html; const from = next.content, box = one(".search input[type=search]", main);
    const results = one("#results", main); results.replaceChildren(...one("#results", from).childNodes);
    const tabs = all(".tabs a", from); all(".tabs a", main).forEach((a, i) => { if (tabs[i]) { a.className = tabs[i].className; a.setAttribute("href", tabs[i].getAttribute("href")); } });
    one("input[name=sort]", main).value = one("input[name=sort]", from).value; box.defaultValue = box.value = one("input[name=q]", from).value;
    const seat = one(".seat", main), told = one(".seat", from); if (seat && told) seat.dataset.figure = told.dataset.figure;
    document.title = sheet.title; settle(results, true, back);
  };

  const nothing = () => { const found = one("#results", main); if (!one(".none", found)) return; const y = Math.max(0, Math.round(found.getBoundingClientRect().bottom + scrollY - innerHeight + 14)); if (Math.abs(y - scrollY) > 3) scrollTo({ top: y, behavior: calm ? "auto" : "smooth" }); };

  const visit = async (href, how) => {
    const url = new URL(href, location.href), mine = ++turn, back = how && how.back, y = back ? how.y : 0, card = how && how.card, same = url.pathname === BASE + "/" && one("#results", main);
    let flyer = null, was = null; const drop = () => { if (flyer) flyer.remove(); };
    try {
      if (same || back) main.classList.remove("out");
      if (same) { busy = !back; one("#results", main).classList.toggle("busy", busy); mood(); }
      else if (!back && !calm) {
        main.classList.add("out"); const cover = card && one(".cover img", card);
        if (cover && cover.complete && cover.naturalWidth) { was = cover.getBoundingClientRect(); flyer = cover.cloneNode(); flyer.removeAttribute("loading"); flyer.className = "flyer"; Object.assign(flyer.style, { left: was.left + "px", top: was.top + "px", width: was.width + "px", height: was.height + "px" }); document.body.append(flyer); }
      }
      const [sheet] = await Promise.all([read(url, back), back || calm ? null : wait(same ? 260 : 200)]);
      if (mine !== turn) return drop();
      if (!back) { park(); history.pushState({ y: 0 }, "", keyOf(url)); }
      if (same) { busy = false; list(sheet, back); one("#results", main).classList.remove("busy"); if (back) scrollTo(0, y); else nothing(); mood(); scene.plot(); return; }
      show(sheet, url); main.classList.remove("out"); scrollTo(0, y); arrive(true, back);
      if (back) return;
      main.focus({ preventScroll: true }); if (calm) return;
      main.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 420, easing: "ease-out" });
      const place = flyer && all(".shot img,.reel img", main).find(img => img.getAttribute("src") === flyer.getAttribute("src")), to = place && place.getBoundingClientRect();
      if (!to || !to.height || to.top > innerHeight) return drop();
      Object.assign(flyer.style, { left: to.left + "px", top: to.top + "px", width: to.width + "px", height: to.height + "px" }); place.style.visibility = "hidden";
      const flight = flyer.animate([{ transform: "translate(" + (was.left - to.left) + "px," + (was.top - to.top) + "px) scale(" + was.width / to.width + "," + was.height / to.height + ")", filter: "grayscale(1)" }, { transform: "translate(0px,0px) scale(1,1)", filter: "grayscale(0)" }], { duration: 640, easing: "cubic-bezier(.2,.8,.2,1)", fill: "both" });
      await Promise.race([Promise.all([flight.finished, place.decode ? place.decode().catch(() => 0) : 0]), wait(2500)]).catch(() => 0);
      place.style.visibility = ""; requestAnimationFrame(() => requestAnimationFrame(drop));
    } catch (error) { drop(); if (mine === turn) location.href = url.href; }
  };

  const plain = e => e.defaultPrevented || e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey;
  const goal = e => { const a = e.target.closest && e.target.closest("a[href]"); if (!a || a.target || a.hasAttribute("download")) return null; const url = new URL(a.href, location.href); return inside(url) ? { a, url } : null; };

  const WAY = { duration: 450, easing: "cubic-bezier(.55,0,.8,.3)", fill: "both" }; let trip = null, late = 0;
  const parts = () => {
    const out = []; all(".top a,.back,h1,.lede,.search,.tabs,.intro .shot,.reel,.actions,.facts,.badge,.card,.sheet,.none,.alone p,.foot").forEach(el => {
      const r = el.getBoundingClientRect(); if (r.width && r.bottom > 0 && r.top < innerHeight + 60 && !out.some(other => other.contains(el))) out.push(el);
    }); return out;
  };
  const leave = url => {
    trip = []; const list = parts(), end = 300 + Math.min(list.length * 40, 240);
    list.forEach((el, i) => { const now = getComputedStyle(el); trip.push(el.animate([{ opacity: now.opacity, transform: now.transform }, { opacity: 0, offset: .6 }, { opacity: 0, transform: "translateX(-70vw) scale(.94)" }], Object.assign({ delay: Math.min(i * 40, 240) }, WAY))); });
    [bar, main, one(".foot")].forEach(el => { if (el) trip.push(el.animate([{ opacity: 1 }, { opacity: 1, offset: .5 }, { opacity: 0 }], { duration: end, fill: "both" })); });
    scene.leave(true);
    setTimeout(() => {
      const r = one(".planet").getBoundingClientRect(); url.hash = "m=" + [r.left + r.width / 2, r.top + r.height / 2, r.width * .23].map(v => v.toFixed(1)).join(); location.href = url.href;
    }, end + 60);
    late = setTimeout(comeBack, 9000);
  };
  const comeBack = () => {
    if (!trip) return; clearTimeout(late); trip.forEach(a => a.cancel()); trip = null; scene.leave(false);
    parts().forEach((el, i) => el.animate([{ transform: "translateX(-40vw) scale(.96)" }, { transform: getComputedStyle(el).transform }], { duration: 700, delay: Math.min(i * 40, 360), easing: "cubic-bezier(.16,1,.3,1)", fill: "backwards" }));
    [bar, main, one(".foot")].forEach(el => { if (el) el.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 460, easing: "ease-out" }); });
  };
  if (!calm && main.animate) {
    document.addEventListener("click", e => {
      const a = !plain(e) && e.target.closest && e.target.closest("a[href]"); if (!a || a.target || a.hostname !== "mapixdev.com" || a.hash) return;
      e.preventDefault(); if (!trip) leave(new URL(a.href));
    });
    addEventListener("pageshow", e => { if (e.persisted) comeBack(); });
  }

  if (window.fetch && window.DOMParser && history.pushState) {
    known.set(keyOf(location), { title: document.title, html: main.innerHTML });
    if ("scrollRestoration" in history) history.scrollRestoration = "manual";
    if (history.state && history.state.y) scrollTo(0, history.state.y);
    let resting = 0; addEventListener("scroll", () => { clearTimeout(resting); resting = setTimeout(park, 350); }, { passive: true }); addEventListener("pagehide", park);
    document.addEventListener("pointerdown", e => { const to = goal(e); if (to && !plain(e) && keyOf(to.url) !== keyOf(location)) read(to.url).catch(() => 0); }, { passive: true });
    document.addEventListener("click", e => {
      const to = plain(e) ? null : goal(e); if (!to) return; e.preventDefault(); clearTimeout(resting);
      if (keyOf(to.url) === keyOf(location)) return scrollTo({ top: 0, behavior: calm ? "auto" : "smooth" });
      visit(to.url.href, { card: to.a.closest(".card") });
    });
    const look = form => {
      const url = new URL(form.getAttribute("action"), location.href); new FormData(form).forEach((value, key) => { if (String(value).trim()) url.searchParams.set(key, String(value).trim()); });
      if (keyOf(url) !== keyOf(location)) visit(url.href);
    };
    document.addEventListener("submit", e => { const form = e.target.closest(".search"); if (!form) return; e.preventDefault(); const box = one("input[type=search]", form); box.blur(); look(form); });
    document.addEventListener("input", e => { if (e.target.matches(".search input[type=search]") && !e.target.value && new URL(location.href).searchParams.get("q")) look(e.target.form); });
    addEventListener("popstate", e => { clearTimeout(resting); visit(location.href, { back: true, y: e.state && e.state.y || 0 }); });
  }
  arrive(false, false);
}
`;

export const SITE_JS = '(() => {\n"use strict";\n' + SCENE_JS + UI_JS + '})();\n';

export const SITE_VERSION = [...SITE_JS].reduce((hash, char) => Math.imul(hash ^ char.codePointAt(0), 16777619) >>> 0, 2166136261).toString(36);
