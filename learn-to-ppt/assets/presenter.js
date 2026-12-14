/* Small offline player for a static deck. Load once at the end of body. */
(() => {
  "use strict";
  const slides = Array.from(document.querySelectorAll("[data-slide-id]"));
  if (!slides.length) throw Error("No data-slide-id slides");
  const entries = slides.map(el => el.dataset.slideId);
  const lookup = new Map(entries.map((id, i) => [id, i]));
  if (entries.some(id => !/^[A-Za-z][A-Za-z0-9_-]*$/.test(id)) || lookup.size !== entries.length)
    throw Error("Invalid or duplicate data-slide-id");
  const steps = slides.map(s => Array.from(s.querySelectorAll("[data-step]")));
  const limits = steps.map(items => Math.max(0, ...items.map(el => {
    const start = Number(el.dataset.step), end = Number(el.dataset.until ?? start);
    if (![start, end].every(Number.isSafeInteger) || start < 0 || end < start)
      throw Error("Invalid data-step or data-until");
    return end;
  })));
  for (const button of document.querySelectorAll("[data-goto]")) {
    if (!lookup.has(button.dataset.goto)) throw Error("Unknown target " + button.dataset.goto);
    const n = Number(button.dataset.at || 0);
    if (!Number.isSafeInteger(n) || n < 0 || n > limits[lookup.get(button.dataset.goto)])
      throw Error("Invalid jump step " + button.dataset.at);
  }
  const style = document.createElement("style");
  style.textContent = `
    [data-slide-id][hidden] { display:none!important }
    [data-step][data-ltp-off] { visibility:hidden!important; opacity:0!important; pointer-events:none!important }
    #ltp-index { padding:1.1rem; width:min(37rem,84vw); max-height:76vh; color:#182335; background:#fff;
                 border:0; border-radius:12px; box-shadow:0 12px 55px #0003; font:16px/1.55 system-ui }
    #ltp-index::backdrop { background:#17223799 }
    #ltp-index button { display:block; position:static; width:100%; text-align:left; font:inherit;
      color:inherit; border:0; padding:.55rem .8rem; cursor:pointer; border-radius:6px; background:transparent }
    #ltp-index button:hover, #ltp-index button:focus-visible, #ltp-index [aria-current=true] { background:#e5effa; color:#124583 }
    @media (prefers-reduced-motion:no-preference) {
      [data-ltp-reveal]:not([data-ltp-off]) { animation: ltp-enter 220ms ease-out }
      @keyframes ltp-enter { from { opacity:0 } to { opacity:1 } }
    }
    @media (prefers-reduced-motion:reduce) {
      [data-slide-id] *, [data-slide-id] { animation:none!important; transition:none!important }
    }`;
  document.head.append(style);
  const menu = document.createElement("dialog");
  menu.id = "ltp-index";
  menu.setAttribute("aria-label", "目录");
  const history = [];
  let page = -1, step = 0;
  slides.forEach((slide, i) => {
    const button = document.createElement("button");
    const title = slide.dataset.title || slide.querySelector("h1,h2,h3")?.textContent || entries[i];
    button.textContent = String(i + 1).padStart(2, "0") + "   " + title.trim();
    button.addEventListener("click", () => { menu.close(); if (i !== page) jump(i, 0); });
    menu.append(button);
  });
  document.body.append(menu);
  menu.addEventListener("click", e => { if (e.target === menu) menu.close(); });

  function render(i, n) {
    if (i < 0 || i >= slides.length) return;
    page = i;
    step = Math.max(0, Math.min(n, limits[i]));
    for (let j = 0; j < slides.length; j++) slides[j].hidden = j !== i;
    const slide = slides[i];
    slide.dataset.now = String(step);
    for (const node of steps[i]) {
      const off = step < Number(node.dataset.step) || step > Number(node.dataset.until ?? Infinity);
      node.toggleAttribute("data-ltp-off", off);
      node.setAttribute("aria-hidden", String(off));
      node.inert = off;
    }
    const counter = (i + 1) + " / " + slides.length + (limits[i] ? "  ·  " + step + "/" + limits[i] : "");
    document.querySelectorAll("[data-progress]").forEach(el => { el.textContent = counter; });
    document.querySelectorAll("[data-nav=back]").forEach(el => { el.disabled = !history.length; });
    const hash = "#" + entries[i] + "/" + step;
    try { window.history.replaceState(null, "", hash); } catch { /* embedded previews may reject location changes */ }
    document.dispatchEvent(new CustomEvent("ltp:change", {detail:{id:entries[i], index:i, step, slide}}));
  }
  function jump(i, n) {
    if (i === page && n === step) return;
    if (page >= 0) history.push([page, step]);
    render(i, n);
  }
  function openIndex() {
    if (menu.open) { menu.close(); return; }
    Array.from(menu.children).forEach((b, i) => b.setAttribute("aria-current", String(i === page)));
    menu.showModal();
    menu.children[page].focus();
    menu.children[page].scrollIntoView({block:"nearest"});
  }
  const actions = {
    next: () => step < limits[page] ? render(page, step+1) : render(page+1, 0),
    prev: () => step > 0 ? render(page, step-1) : render(page-1, limits[page-1]),
    forward: () => render(page+1, 0),
    rewind: () => render(page-1, 0),
    reset: () => render(page, 0),
    first: () => jump(0, 0),
    last: () => jump(slides.length-1, 0),
    back: () => { if (history.length) render(...history.pop()); },
    index: openIndex
  };
  document.addEventListener("click", e => {
    if (e.defaultPrevented || menu.open) return;
    const b = e.target.closest("[data-goto],[data-nav]");
    if (!b) return;
    e.preventDefault();
    if (b.hasAttribute("data-goto")) jump(lookup.get(b.dataset.goto), Number(b.dataset.at || 0));
    else if (Object.hasOwn(actions, b.dataset.nav)) actions[b.dataset.nav]();
    if (b.matches("button,a") && e.detail > 0) b.blur();
  });
  const keys = new Map(Object.entries({ArrowRight:"next", " ":"next", ArrowLeft:"prev", PageDown:"forward",
    PageUp:"rewind", Home:"first", End:"last", b:"back", r:"reset", o:"index"}));
  document.addEventListener("keydown", e => {
    if (menu.open || e.defaultPrevented || e.ctrlKey || e.altKey || e.metaKey || e.shiftKey || e.target.isContentEditable ||
        e.target.closest("input,textarea,select,video,audio,[role=slider]")) return;
    if (e.key === " " && e.target.closest("button,a")) return;
    const nav = keys.get(e.key);
    if (nav) { e.preventDefault(); if (!e.repeat) actions[nav](); }
  });
  function fromHash() {
    const match = /^#([A-Za-z][A-Za-z0-9_-]*)(?:\/(\d+))?$/.exec(location.hash);
    if (match && lookup.has(match[1])) jump(lookup.get(match[1]), Number(match[2] || 0));
    else if (page < 0) render(0, 0);
  }
  window.addEventListener("hashchange", fromHash);
  fromHash();
})();
