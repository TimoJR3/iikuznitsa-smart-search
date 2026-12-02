"use strict";
/* Статическая демо-версия (GitHub Pages): запросы к API отвечают заранее посчитанными файлами из data/.
   Подключается перед app.js только в сборке scripts/export_static.py. */
(() => {
  document.documentElement.classList.add("static-demo");
  document.addEventListener("DOMContentLoaded", () => document.body.classList.add("static-demo"));
  const realFetch = window.fetch.bind(window);
  const json = (obj) => Promise.resolve(new Response(JSON.stringify(obj), { headers: { "Content-Type": "application/json" } }));
  const norm = (t) => String(t || "").toLowerCase().replace(/ё/g, "е").replace(/[«»"'“”„()[\]{}:;!?/\\|,]/g, " ").replace(/\s+/g, " ").trim();
  let indexP = null;
  const index = () => (indexP ||= realFetch("data/search/index.json").then((r) => r.json()));

  async function search(q) {
    const idx = await index(), n = idx.queries[norm(q)];
    if (n !== undefined) return realFetch(`data/search/${n}.json`).then((r) => r.json());
    // Вне примеров: подсказываем, какие запросы доступны без сервера.
    return {
      query: q, status: "static", confidence: 0, llm_used: false, can_refine: false, latency_ms: 0, items: [],
      bundles: [], alternatives: [], facets: {}, query_xy: [0.5, 0.5], event_id: null, static_examples: idx.examples,
      understanding: { normalized: norm(q), corrections: {}, expansions: [], intent: "any", layout_fixed: false, rewritten_by_llm: "", absent: null, domestic: false },
    };
  }

  function suggest(q) {
    // Подсказки по названиям продуктов с карты: работают на любой ввод.
    const p = norm(q), out = [];
    if (p.length < 2 || typeof S === "undefined" || !S.n) return { prefix: q, completions: [], products: [], did_you_mean: "" };
    for (let i = 0; i < S.n && out.length < 6; i++) if (S.titles[i].toLowerCase().includes(p)) out.push(i);
    return {
      prefix: q, did_you_mean: "", completions: [],
      products: out.map((i) => ({ product_id: i, title: S.titles[i], vendor: S.vendors[i], price_from: S.prices[i], group: S.groupKeys[S.gi[i]] })),
    };
  }

  async function product(id) {
    const r = await realFetch(`data/product/${id}.json`);
    if (r.ok) return r.json();
    return { product_id: id, title: S.titles[id], vendor: S.vendors[id], price_from: S.prices[id], group: S.groupKeys[S.gi[id]],
      xy: [S.xs[id], S.ys[id]], category: S.groupNames[S.groupKeys[S.gi[id]]] || "", kind: "", variants: 1, badges: [],
      url: "https://store.softline.ru/", picture: "", bundles: [], alternatives: [], why: [] };
  }

  window.fetch = (input, init) => {
    const url = typeof input === "string" ? input : input.url;
    if (!url.startsWith("/api") && !url.startsWith("/health")) return realFetch(input, init);
    const u = new URL(url, location.origin), path = u.pathname;
    if (init && init.method && init.method !== "GET") return json({ ok: true, static: true });
    if (path === "/health") return realFetch("data/health.json");
    if (path === "/api/map") return realFetch("data/map.json");
    if (path === "/api/search") return search(u.searchParams.get("q")).then(json);
    if (path === "/api/suggest") return json(suggest(u.searchParams.get("q")));
    if (path.startsWith("/api/product/")) return product(+path.split("/").pop()).then(json);
    if (path === "/api/analytics") return realFetch("data/analytics.json");
    if (path === "/api/analytics/map") return realFetch("data/analytics_map.json");
    if (path === "/api/synonyms") return realFetch("data/synonyms.json");
    return json({});
  };
  navigator.sendBeacon = () => true;
})();
