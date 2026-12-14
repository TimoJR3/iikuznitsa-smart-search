"""Отчёт по качеству поиска и расчёт A/B-теста: SQL в DuckDB, статистика в SciPy.

python -m analysis.evaluation          ->  analysis/README.md, analysis/hit1-by-group.svg
python -m analysis.evaluation --check  ->  код выхода 1, если отчёт разошёлся с данными (для CI)
"""

from __future__ import annotations

import json
import sys
from html import escape
from pathlib import Path

import duckdb
import pandas as pd

from analysis.stats import mcnemar_exact, paired_diff_ci, sample_size, wilson

ROOT = Path(__file__).resolve().parents[1]
SQL = Path(__file__).parent / "sql"
REPORT = Path(__file__).parent / "README.md"
CHART = Path(__file__).parent / "hit1-by-group.svg"

# Цифры задания: 15 000 поисков в месяц, 40% неудачных, 40% после неудачи уходят, 7,5% остальных заказывают.
SEARCHES_PER_MONTH = 15_000
FAILED_NOW, LEAVE, CONVERSION = 0.40, 0.40, 0.075
WEEKS_PER_MONTH = 365 / 12 / 7

SAMPLES = {"organizer": "Запросы организатора", "scenario": "Сценарии: из ТЗ и наши", "all": "Весь набор"}


def connect(results: pd.DataFrame | None = None) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.register("results", pd.read_csv(ROOT / "eval/results.csv") if results is None else results)
    con.execute((SQL / "eval_model.sql").read_text(encoding="utf-8"))
    return con


def query(con: duckdb.DuckDBPyConnection, name: str) -> list[dict]:
    cur = con.execute((SQL / f"{name}.sql").read_text(encoding="utf-8"))
    cols = [c[0] for c in cur.description]
    return [dict(zip(cols, row)) for row in cur.fetchall()]


def pct(x: float, digits: int = 0) -> str:
    return f"{x * 100:.{digits}f}%".replace(".", ",")


def pp(x: float, digits: int = 0) -> str:
    return f"{x * 100:+.{digits}f}".replace(".", ",").replace("-", "−")


def num(x: int) -> str:
    return f"{x:,}".replace(",", " ")


def dec(x: float, digits: int = 2) -> str:
    return f"{x:.{digits}f}".replace(".", ",")


def pval(p: float) -> str:
    return "< 0,0001" if p < 1e-4 else dec(p)


def in_dictionary(con: duckdb.DuckDBPyConnection) -> int:
    """Сколько сценариев дословно есть в словаре жаргона: на них поиск проверяется тем, на чём настроен."""
    terms = set(json.loads((ROOT / "data/synonyms.json").read_text(encoding="utf-8")))
    queries = con.execute("SELECT DISTINCT lower(query) FROM fact_eval WHERE sample = 'scenario'").fetchall()
    return sum(q in terms for (q,) in queries)


def conversion(failed: float) -> float:
    """Доля поисков с заказом, если failed поисков неудачны и LEAVE из них уходят."""
    return (1 - failed * LEAVE) * CONVERSION


def ab_scenarios() -> list[dict]:
    base = conversion(FAILED_NOW)
    rows = []
    for failed in (0.07, 0.15, 0.25):
        new = conversion(failed)
        n = sample_size(base, new)
        rows.append({"failed": failed, "base": base, "new": new, "n": n,
                     "weeks": 2 * n / SEARCHES_PER_MONTH * WEEKS_PER_MONTH})
    return rows


def chart(groups: list[dict]) -> str:
    """Каждый запрос — один квадрат: выборка маленькая, проценты по 1–5 запросам вводили бы в заблуждение."""
    blue, ink, muted, line = "#2a78d6", "#1f2328", "#59636e", "#8c959f"
    cell, gap, row_h, top = 18, 4, 40, 84
    x_base, x_smart, width = 240, 448, 640
    height = top + row_h * len(groups) + 18
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}"',
        f' font-family="system-ui, -apple-system, Segoe UI, sans-serif" role="img" aria-labelledby="t d">',
        '<title id="t">Верный первый товар по видам запросов</title>',
        '<desc id="d">' + escape("; ".join(
            f"{g['query_group']}: точное совпадение {g['base_hit1']} из {g['queries']}, "
            f"умный поиск {g['smart_hit1']} из {g['queries']}" for g in groups)) + "</desc>",
        f'<rect width="{width}" height="{height}" rx="8" fill="#ffffff"/>',
        f'<rect x="20" y="17" width="13" height="13" rx="3" fill="{blue}"/>',
        f'<text x="40" y="28" font-size="13" fill="{muted}">первый товар верный</text>',
        f'<rect x="190" y="17.75" width="11.5" height="11.5" rx="3" fill="none" stroke="{line}" stroke-width="1.5"/>',
        f'<text x="209" y="28" font-size="13" fill="{muted}">неверный или пусто; один квадрат = один запрос</text>',
        f'<text x="{x_base}" y="64" font-size="13" font-weight="600" fill="{ink}">Точное совпадение</text>',
        f'<text x="{x_smart}" y="64" font-size="13" font-weight="600" fill="{ink}">Умный поиск</text>',
    ]
    for i, g in enumerate(groups):
        y = top + i * row_h
        out.append(f'<text x="20" y="{y + 14}" font-size="14" fill="{ink}">{escape(g["query_group"])}</text>')
        for x0, hits in ((x_base, g["base_hit1"]), (x_smart, g["smart_hit1"])):
            for k in range(g["queries"]):
                x = x0 + k * (cell + gap)
                if k < hits:
                    out.append(f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="4" fill="{blue}"/>')
                else:
                    out.append(f'<rect x="{x + .75}" y="{y + .75}" width="{cell - 1.5}" height="{cell - 1.5}" rx="4" '
                               f'fill="none" stroke="{line}" stroke-width="1.5"/>')
    out.append("</svg>")
    return "\n".join(out) + "\n"


def report(con: duckdb.DuckDBPyConnection) -> tuple[str, str]:
    summary = {(r["sample"], r["engine"]): r for r in query(con, "eval_summary")}
    pairs = {r["sample"]: r for r in query(con, "eval_pairs")}
    groups = query(con, "eval_by_group")
    conf = {r["hit1"]: r for r in query(con, "eval_confidence")}

    quality, tests = [], []
    for key, title in SAMPLES.items():
        b, s = summary[(key, "baseline")], summary[(key, "smart")]
        n = s["queries"]
        lo, hi = wilson(s["hit1"], n)
        quality.append(f"| {title} | {n} | {b['hit1']} ({pct(b['hit1'] / n)}) | {s['hit1']} ({pct(s['hit1'] / n)}) | "
                       f"{pct(lo)}–{pct(hi)} | {b['empty_results']} → {s['empty_results']} |")
        p = pairs[key]
        diff, dlo, dhi = paired_diff_ci(p["both_hit"], p["only_smart"], p["only_base"], p["neither"])
        tests.append(f"| {title} | {p['only_smart']} | {p['only_base']} | {pp(diff)} п.п. | {pp(dlo)}…{pp(dhi)} | "
                     f"{pval(mcnemar_exact(p['only_smart'], p['only_base']))} |")

    scen = ab_scenarios()
    ab = [f"| {pct(r['failed'])} | {pct(r['base'], 2)} → {pct(r['new'], 2)} | {pp(r['new'] - r['base'], 2)} п.п. | "
          f"{num(r['n'])} | {dec(r['weeks'], 1)} |" for r in scen]
    org = pairs["organizer"]
    miss, hit = conf[False], conf[True]
    scenarios, known = summary[("scenario", "smart")]["queries"], in_dictionary(con)

    md = f"""<!-- Файл собран командой python -m analysis.evaluation, правки вносите в analysis/evaluation.py -->
# Умный поиск лучше обычного? Проверка и план A/B-теста

**Коротко.** На запросах с жаргоном, опечатками и неявным намерением умный поиск выигрывает, и это не случайность. На десяти реальных запросах организатора разница не доказана: обычный поиск ошибся там один раз. Поэтому обещать рост заказов по этому замеру нельзя, его должен показать A/B-тест. Расчёт теста ниже.

## Качество выдачи

Верный первый товар (Hit@1) — первый в выдаче товар ожидаемого вендора, линейки и типа. «Точное совпадение» — модель текущего поиска магазина.

| Выборка | Запросов | Точное совпадение | Умный поиск | 95% интервал умного | Пустая выдача |
|---|---|---|---|---|---|
{chr(10).join(quality)}

![Верный первый товар по видам запросов](hit1-by-group.svg)

## Не случайность ли это

Оба поиска отвечали на одни и те же запросы, поэтому сравнение парное: точный тест МакНемара по запросам, где прав только один из двух.

| Выборка | Прав только умный | Прав только обычный | Разница Hit@1 | 95% интервал, п.п. | p |
|---|---|---|---|---|---|
{chr(10).join(tests)}

- **Запросы организатора:** {org['only_smart']} расхождение на {org['both_hit'] + org['only_smart'] + org['only_base'] + org['neither']} запросов. Вывод «умный лучше» здесь делать нельзя, только «не хуже на том, что уже работало».
- **Сценарии:** примеры из ТЗ и запросы, которые мы придумали под слабые места обычного поиска. Тест говорит, что задуманные случаи закрыты, но не говорит, как часто они встречаются у покупателей.
- **Нет отложенной выборки:** {known} из {scenarios} сценариев дословно есть в словаре жаргона, то есть поиск проверен на том, на чём настроен. Для новых слов качество будет ниже. Следующий шаг — разметить 200–300 свежих запросов из журнала и не подглядывать в них при настройке.
- **Уверенность поиска:** единственная ошибка («программа для чертежей») получила {dec(miss['max_confidence'])}, у верных ответов минимум {dec(hit['min_confidence'])}. Порог между ними годится, чтобы решать, когда звать GigaChat, но одной ошибки мало, чтобы его откалибровать.

## План A/B-теста

**Гипотеза.** Если поиск перестанет отвечать пустой или чужой выдачей, меньше людей уйдёт после поиска и доля поисков с заказом вырастет.

**Исходные цифры из ТЗ:** {num(SEARCHES_PER_MONTH)} поисков в месяц, {pct(FAILED_NOW)} неудачных, {pct(LEAVE)} после неудачи уходят, {pct(CONVERSION, 1)} остальных заказывают. Отсюда сейчас с заказом заканчивается {pct(conversion(FAILED_NOW), 2)} поисков.

Сколько наблюдений нужно при α = 5% и мощности 80%, зависит от того, какая доля неудач останется. 7% показал журнал стенда за дни хакатона, остальное — сценарии похуже:

| Неудачных останется | Поиски с заказом | Эффект | Поисков на группу | Недель при сплите 50/50 |
|---|---|---|---|---|
{chr(10).join(ab)}

Тест на полтора месяца заметит только лучший сценарий. Если неудач останется четверть, понадобится больше полугода, и тогда решение придётся принимать по ранним метрикам.

| | Решение |
|---|---|
| Единица деления | Покупатель, а не поиск: иначе один человек увидит обе выдачи. Поиски одного человека зависимы, поэтому выборка вырастет; насколько, покажет число поисков на покупателя за две недели до теста |
| Главная метрика | Доля покупателей с поиском, оформивших заказ за 7 дней |
| Ранние метрики | Поиски без клика с переформулировкой за 2 минуты, CTR первых четырёх товаров |
| Нельзя брать | Долю «уверенных» ответов: её ставит себе сам умный поиск, у обычного такой оценки нет |
| Ограничители | p95 времени ответа, средний чек, доля отмен |
| Проверка сплита | Хи-квадрат на равенство групп (SRM) до просмотра результатов |
| Когда смотреть | Один раз, после набора выборки. Раньше останавливаем только при поломке ограничителей |

## Чего не хватает в журнале

Сейчас сервис пишет поиски, клики и разметку причин. Для теста нужны ещё группа (`variant`), обезличенный `customer_id` и связь поиска с заказом (`order_id`, сумма). Требования к событиям — в [docs/system-analysis.md](../docs/system-analysis.md).

## Как устроен расчёт

- [`sql/`](sql) — запросы DuckDB: витрина «запрос × поиск», срезы через `GROUPING SETS`, таблица 2×2 для теста. Ещё три запроса работают с журналом сервиса: воронка по дням, переформулировки (оконные функции), очередь пробелов каталога.
- [`stats.py`](stats.py) — интервал Уилсона, точный тест МакНемара, интервал парной разницы, размер выборки.
- [`search_log.py`](search_log.py) — отчёт по журналу работающего сервиса. Реальных логов в репозитории нет, запросы проверены тестами на маленьком журнале с известным ответом.

```bash
pip install -r requirements-analysis.txt
python -m analysis.evaluation                            # пересобрать этот отчёт
python -m analysis.search_log data/runtime/analytics.db  # отчёт по журналу сервиса
python -m pytest -q
```
"""
    return md, chart(groups)


def main() -> int:
    md, svg = report(connect())
    if "--check" in sys.argv[1:]:
        stale = [p.name for p, text in ((REPORT, md), (CHART, svg))
                 if not p.exists() or p.read_text(encoding="utf-8") != text]
        if stale:
            print("Отчёт устарел:", ", ".join(stale), "— запустите python -m analysis.evaluation")
        return int(bool(stale))
    REPORT.write_text(md, encoding="utf-8", newline="\n")
    CHART.write_text(svg, encoding="utf-8", newline="\n")
    print(f"Готово: {REPORT.relative_to(ROOT)}, {CHART.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
