-- Доли по выборкам. GROUPING SETS даёт срезы и общий итог одним проходом.
SELECT coalesce(sample, 'all')                              AS sample,
       engine,
       count(*)                                             AS queries,
       count(*) FILTER (WHERE hit1)                         AS hit1,
       count(*) FILTER (WHERE hit4)                         AS hit4,
       count(*) FILTER (WHERE n_results = 0)                AS empty_results
FROM fact_eval
GROUP BY GROUPING SETS ((sample, engine), (engine))
ORDER BY sample, engine;
