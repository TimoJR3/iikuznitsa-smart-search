-- Очередь на разбор для команды магазина: чего не нашли, с накопленной долей (какие запросы дают 80% проблемы).
WITH gaps AS (
    SELECT lower(trim(e.query)) AS query,
           any_value(coalesce(g.label, 'unlabelled')) AS label,
           count(*)                                   AS searches,
           count(DISTINCT e.session_id)               AS visitors,
           max(e.top_title)                           AS shown_instead
    FROM search_events e
    LEFT JOIN gap_labels g ON g.query = lower(trim(e.query))
    WHERE e.source = 'demo' AND e.status <> 'ok'
    GROUP BY 1
)
SELECT *, round(sum(searches) OVER (ORDER BY searches DESC, query) / sum(searches) OVER (), 3) AS cumulative_share
FROM gaps
ORDER BY searches DESC, query;
