-- Переформулировки: человек не кликнул и в течение 2 минут искал в той же сессии другими словами.
-- Это самый ранний сигнал плохой выдачи, который не зависит от самооценки поиска (status, confidence).
WITH ordered AS (
    SELECT e.event_id, e.session_id, lower(trim(e.query)) AS query, CAST(e.ts AS TIMESTAMP) AS ts,
           lead(lower(trim(e.query))) OVER w      AS next_query,
           lead(CAST(e.ts AS TIMESTAMP)) OVER w   AS next_ts,
           EXISTS (SELECT 1 FROM clicks c WHERE c.event_id = e.event_id) AS clicked
    FROM search_events e
    WHERE e.source = 'demo' AND e.session_id IS NOT NULL
    WINDOW w AS (PARTITION BY e.session_id ORDER BY e.ts, e.event_id)
)
SELECT query,
       count(*)                                                        AS searches,
       count(*) FILTER (WHERE NOT clicked AND next_query <> query
                          AND next_ts - ts <= INTERVAL 2 MINUTE)        AS reformulated,
       mode(next_query) FILTER (WHERE NOT clicked AND next_query <> query
                          AND next_ts - ts <= INTERVAL 2 MINUTE)        AS usual_next_query
FROM ordered
GROUP BY query
HAVING reformulated > 0
ORDER BY reformulated DESC, query;
