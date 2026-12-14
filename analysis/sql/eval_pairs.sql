-- Таблица 2×2 для теста МакНемара: на скольких запросах прав каждый из двух поисков.
WITH pairs AS (
    SELECT query_id, any_value(sample) AS sample,
           bool_or(hit1) FILTER (WHERE engine = 'smart')    AS smart_hit,
           bool_or(hit1) FILTER (WHERE engine = 'baseline') AS base_hit
    FROM fact_eval
    GROUP BY query_id
)
SELECT coalesce(sample, 'all')                              AS sample,
       count(*) FILTER (WHERE smart_hit AND base_hit)         AS both_hit,
       count(*) FILTER (WHERE smart_hit AND NOT base_hit)     AS only_smart,
       count(*) FILTER (WHERE NOT smart_hit AND base_hit)     AS only_base,
       count(*) FILTER (WHERE NOT smart_hit AND NOT base_hit) AS neither
FROM pairs
GROUP BY GROUPING SETS ((sample), ())
ORDER BY sample;
