-- Где именно выигрывает умный поиск: верный первый товар по видам запросов.
SELECT group_order, query_group,
       count(*) FILTER (WHERE engine = 'smart')               AS queries,
       count(*) FILTER (WHERE engine = 'baseline' AND hit1)   AS base_hit1,
       count(*) FILTER (WHERE engine = 'smart' AND hit1)      AS smart_hit1
FROM fact_eval
GROUP BY ALL
ORDER BY group_order;
