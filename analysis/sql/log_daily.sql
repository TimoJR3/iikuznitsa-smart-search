-- Воронка поиска по дням: поиск → уверенный ответ → клик по выдаче → клик по допродаже.
-- Прогон выборки (source = 'replay') в поведение покупателей не входит.
-- session_id хранится в localStorage и живёт дольше визита, поэтому считаем посетителей, а не сессии.
WITH clicks_by_search AS (
    SELECT event_id,
           bool_or(block = 'results')              AS clicked_results,
           bool_or(block <> 'results')             AS clicked_upsell,
           min(position) FILTER (WHERE block = 'results') AS best_position
    FROM clicks
    GROUP BY event_id
)
SELECT CAST(e.ts AS DATE)                                                    AS day,
       count(*)                                                              AS searches,
       count(DISTINCT e.session_id)                                          AS visitors,
       round(avg((e.status = 'ok')::INT), 3)                                 AS confident_share,
       round(avg((e.n_results = 0)::INT), 3)                                 AS empty_share,
       round(avg(coalesce(c.clicked_results, FALSE)::INT), 3)                AS ctr,
       round(avg(coalesce(c.clicked_upsell, FALSE)::INT), 3)                 AS upsell_ctr,
       round(median(c.best_position), 1)                                     AS median_click_position,
       round(quantile_cont(e.latency_ms, 0.95), 0)                           AS latency_p95_ms
FROM search_events e
LEFT JOIN clicks_by_search c USING (event_id)
WHERE e.source = 'demo'
GROUP BY day
ORDER BY day;
