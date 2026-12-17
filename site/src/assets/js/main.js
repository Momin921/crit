// Crit — small progressive enhancements. Everything works without this file.
(() => {
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const root = document.documentElement;

  // Theme toggle
  $("[data-theme-toggle]")?.addEventListener("click", () => {
    const next = root.dataset.theme === "dark" ? "light" : "dark";
    root.dataset.theme = next;
    try { localStorage.setItem("theme", next); } catch (e) {}
  });

  // Compact header: let the brand block scroll away and keep the menu bar
  const brand = $(".masthead__brand");
  const setBrandH = () => brand && root.style.setProperty("--brand-h", brand.offsetHeight + "px");
  setBrandH();
  addEventListener("resize", setBrandH);
  const onScroll = () => document.body.classList.toggle("is-scrolled", scrollY > (brand ? brand.offsetHeight - 4 : 80));
  addEventListener("scroll", onScroll, { passive: true });
  onScroll();

  // Mobile menu
  const menuBtn = $("[data-menu-toggle]");
  const setMenu = (open) => { document.body.classList.toggle("menu-open", open); menuBtn?.setAttribute("aria-expanded", String(open)); };
  menuBtn?.addEventListener("click", () => setMenu(!document.body.classList.contains("menu-open")));
  $$(".nav__list a").forEach((a) => a.addEventListener("click", () => setMenu(false)));
  addEventListener("keydown", (e) => { if (e.key === "Escape") setMenu(false); });

  // Fade content in as it reaches the viewport
  const reveals = $$(".reveal");
  if ("IntersectionObserver" in window && reveals.length) {
    const ro = new IntersectionObserver((entries) => {
      entries.forEach((e) => { if (e.isIntersecting) { e.target.classList.add("is-in"); ro.unobserve(e.target); } });
    }, { rootMargin: "0px 0px -8% 0px" });
    reveals.forEach((el) => ro.observe(el));
  } else {
    reveals.forEach((el) => el.classList.add("is-in"));
  }

  // Reading progress
  const bar = $(".progress span");
  const body = $(".article-body");
  if (bar && body) {
    const update = () => {
      const r = body.getBoundingClientRect();
      const total = r.height - innerHeight * 0.6;
      const p = Math.min(1, Math.max(0, -r.top / (total > 0 ? total : 1)));
      bar.style.transform = `scaleX(${p})`;
    };
    addEventListener("scroll", update, { passive: true });
    addEventListener("resize", update);
    update();
  }

  // Table of contents from h2s (only for posts with 3+ sections)
  const toc = $("[data-toc]");
  if (toc && body) {
    const heads = $$("h2", body);
    if (heads.length >= 3) {
      const list = $(".toc__list", toc);
      heads.forEach((h, i) => {
        h.id ||= `s-${i + 1}`;
        const li = document.createElement("li");
        const a = document.createElement("a");
        a.href = `#${h.id}`;
        a.textContent = h.textContent.trim();
        li.append(a);
        list.append(li);
      });
      toc.hidden = false;
      const links = $$("a", list);
      const io = new IntersectionObserver((entries) => {
        entries.forEach((en) => {
          if (en.isIntersecting) {
            links.forEach((l) => l.classList.toggle("is-active", l.hash === `#${en.target.id}`));
          }
        });
      }, { rootMargin: "0px 0px -70% 0px" });
      heads.forEach((h) => io.observe(h));
    }
  }

  // Copy link
  $$("[data-copy-link]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const out = $(".share__copied", btn);
      try {
        if (navigator.share && matchMedia("(pointer: coarse)").matches) {
          await navigator.share({ title: document.title, url: btn.dataset.copyLink });
          return;
        }
        await navigator.clipboard.writeText(btn.dataset.copyLink);
        out.textContent = "הקישור הועתק";
      } catch (e) {
        out.textContent = "";
        return;
      }
      setTimeout(() => (out.textContent = ""), 1800);
    });
  });

  // Search
  const dlg = $("[data-search]");
  const input = $("[data-search-input]");
  const results = $("[data-search-results]");
  let index = null;
  const norm = (s) => s.toLowerCase().replace(/[֑-ׇ]/g, "").replace(/["״'׳]/g, "");
  const esc = (s) => s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

  async function openSearch() {
    if (!dlg) return;
    dlg.showModal();
    input.focus();
    if (!index) {
      try { index = await (await fetch((root.dataset.base || "/") + "search.json")).json(); } catch (e) { index = []; }
      index.forEach((p) => { p.nt = norm(p.t); p.nx = norm(p.x); });
    }
    run();
  }
  function snippet(text, q) {
    const i = norm(text).indexOf(q);
    if (i < 0) return esc(text.slice(0, 140)) + "…";
    const start = Math.max(0, i - 60);
    const part = text.slice(start, i + q.length + 80);
    const j = i - start;
    return (start ? "…" : "") + esc(part.slice(0, j)) + "<mark>" + esc(part.slice(j, j + q.length)) + "</mark>" + esc(part.slice(j + q.length)) + "…";
  }
  function run() {
    const q = norm(input.value.trim());
    if (!index) return;
    if (!q) { results.innerHTML = ""; return; }
    const words = q.split(/\s+/);
    const hits = index
      .map((p) => {
        let score = 0;
        for (const w of words) {
          if (p.nt.includes(w)) score += 5;
          else if (p.nx.includes(w)) score += 1;
          else return null;
        }
        return { p, score };
      })
      .filter(Boolean)
      .sort((a, b) => b.score - a.score)
      .slice(0, 12);
    results.innerHTML = hits.length
      ? hits.map(({ p }) => `<li><a href="${p.u}"><b>${esc(p.t)}</b><small>${esc(p.d)}${p.c[0] ? " · " + esc(p.c[0]) : ""}</small><p>${snippet(p.x, words[0])}</p></a></li>`).join("")
      : `<li class="search__empty">לא נמצאו פוסטים</li>`;
  }
  $$("[data-search-open]").forEach((b) => b.addEventListener("click", openSearch));
  // One Escape closes search, even while the search field has text
  input?.addEventListener("keydown", (e) => { if (e.key === "Escape") { e.preventDefault(); dlg.close(); } });
  // Clicking the dimmed backdrop closes it too
  dlg?.addEventListener("click", (e) => { if (e.target === dlg) dlg.close(); });
  input?.addEventListener("input", run);
  addEventListener("keydown", (e) => {
    if ((e.key === "k" && (e.metaKey || e.ctrlKey)) || (e.key === "/" && !/input|textarea/i.test(document.activeElement.tagName))) {
      e.preventDefault();
      openSearch();
    }
  });
  dlg?.addEventListener("click", (e) => { if (e.target === dlg) dlg.close(); });
})();

// Sidebar: stick only as far as it fits on screen (taller sidebars scroll to their end, then stick)
(() => {
  const side = document.querySelector('.sidebar');
  if (!side) return;
  const fit = () => {
    const top = 78, gap = 24;
    const over = side.offsetHeight + top + gap - window.innerHeight;
    side.style.top = (over > 0 ? top - over : top) + 'px';
  };
  fit();
  window.addEventListener('resize', fit);
  window.addEventListener('load', fit);
})();

// Post hero: never stretch an image beyond its original width
(() => {
  const fig = document.querySelector('.article__hero');
  const img = fig && fig.querySelector('img');
  const w = img && parseInt(img.getAttribute('width'), 10);
  if (w && w < 1040) fig.style.maxWidth = w + 'px';
})();
