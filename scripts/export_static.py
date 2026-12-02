"""Статическая демо-версия для GitHub Pages: тот же интерфейс, ответы настоящего поиска заранее посчитаны в JSON.

python scripts/export_static.py  ->  site/
Работают: карта каталога, примеры запросов, подсказки при вводе (по названиям из карты), карточки продуктов
с допродажей, аналитика спроса по выборке магазина. Свободный текст вне примеров требует сервера.
"""

from __future__ import annotations

import csv
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from smartsearch.analytics import Analytics  # noqa: E402
from smartsearch.index import GROUPS, SearchIndex  # noqa: E402
from smartsearch.llm import GigaChatRewriter  # noqa: E402
from smartsearch.search import SmartSearch  # noqa: E402
from smartsearch.text import normalize  # noqa: E402

EXTRA = [
    "astra linux", "сервер", "по для сервера", "антивирь", "винда", "мдаемон", "fcnhf kbyerc", "teamviewer",
    "российский антивирус", "программа для чертежей", "бесперебойник", "крипта про", "офис", "эцп", "рутокен",
    "сзи от нсд", "субд postgres", "ngfw", "dlp", "мфу", "ибп 1500", "ssd 1тб", "коммутатор 24 порта", "ноутбук 16 гб",
    "монитор 27", "windows server 2022", "office 2024", "битрикс24", "nanocad", "компас 3d", "ред ос", "альт линукс",
    "р7 офис", "касперский для бизнеса", "dr web", "видеоконференции", "резервное копирование", "удаленный доступ",
    "почтовый сервер", "криптопро", "виртуализация", "картридж hp", "кресло офисное", "веб камера", "антивирус",
    "zoom", "veeam", "photoshop", "siem", "1с бухгалтерия", "российский офис", "kaspersky small office security",
    "Microsoft Office для дома и бизнеса", "кибер бэкап", "сканер-вс", "мтс", "max patrol", "365", "anydesk",
]


def dump(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":"), default=float), encoding="utf-8")


def main() -> None:
    site = ROOT / "site"
    if site.exists():
        shutil.rmtree(site)
    data = site / "data"
    runtime = Path(tempfile.mkdtemp())
    ix = SearchIndex.load(ROOT / "data/index")
    s = SmartSearch(ix, ROOT / "data/synonyms.json", llm=GigaChatRewriter.from_env(runtime))
    s.warmup()
    an = Analytics(runtime / "analytics.db")

    queries = [r["query"] for r in csv.DictReader(open(ROOT / "eval/queries.csv", encoding="utf-8"))]
    queries = list(dict.fromkeys(EXTRA + queries))
    index, products = {}, set()
    for n, q in enumerate(queries):
        r = s.search(q, use_llm=True)
        r["can_refine"] = False
        r["event_id"] = f"static-{n}"
        an.log_search(r, session_id="replay", source="replay")
        dump(data / "search" / f"{n}.json", r)
        index[normalize(q)] = n
        products |= {it["product_id"] for it in r["items"]}
        products |= {x["product_id"] for b in r["bundles"] for x in b["items"]}
        products |= {x["product_id"] for x in r["alternatives"]}
    dump(data / "search" / "index.json", {"queries": index, "examples": queries[:10]})

    for pid in sorted(products):
        card = s._card(pid)
        card["bundles"] = s.recommend(pid, exclude={pid})
        card["alternatives"] = s.alternatives(pid, exclude={pid})
        dump(data / "product" / f"{pid}.json", card)

    p, xy = s.p, ix.xy
    dump(data / "map.json", {
        "groups": {k: v[0] for k, v in GROUPS.items()},
        "points": [[int(i), round(float(xy[i][0]), 4), round(float(xy[i][1]), 4), g, t[:90], v[:40], round(pr)]
                   for i, (g, t, v, pr) in enumerate(zip(p["group"], p["title"], p["vendor"], p["min_price"]))],
    })
    dump(data / "health.json", {"status": "ok", "products": len(p), "llm": False, "static": True})
    dump(data / "analytics.json", an.summary("replay"))
    rows = an._rows("""SELECT lower(query) AS query, COUNT(*) AS n, MIN(status) AS status, AVG(confidence) AS confidence,
                       MAX(top_product_ids) AS ids FROM search_events GROUP BY lower(query)""")
    for r in rows:
        ids = [i for i in json.loads(r.pop("ids") or "[]") if 0 <= i < len(p)]
        r["xy"] = s.query_xy(ids)
        r["confidence"] = round(r["confidence"] or 0, 2)
    dump(data / "analytics_map.json", rows)
    dump(data / "synonyms.json", {"base": len(s.synonyms), "custom": {}})

    static = site / "static"
    shutil.copytree(ROOT / "app/static", static)
    shutil.copy2(ROOT / "app/static_demo/static.js", static / "static.js")
    html = (ROOT / "app/static/index.html").read_text(encoding="utf-8")
    html = html.replace('href="/static/styles.css"', 'href="static/styles.css"')
    html = html.replace('<script src="/static/app.js"></script>',
                        '<script src="static/static.js"></script>\n  <script src="static/app.js"></script>')
    (site / "index.html").write_text(html, encoding="utf-8")
    (site / ".nojekyll").write_text("")
    size = sum(f.stat().st_size for f in site.rglob("*") if f.is_file())
    print(f"site/: {len(queries)} запросов, {len(products)} карточек, {size / 1e6:.1f} МБ")


if __name__ == "__main__":
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    main()
