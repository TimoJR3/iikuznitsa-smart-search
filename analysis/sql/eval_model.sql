-- Витрина оценки: одна строка = запрос × поиск.
-- Исходный eval/results.csv широкий (base_*, smart_*), его неудобно сравнивать и агрегировать.

CREATE OR REPLACE TABLE dim_query_group AS
SELECT * FROM (VALUES
    ('точное название',              1, 'Название и сокращения'),
    ('сокращение',                   1, 'Название и сокращения'),
    ('раздельное написание',         2, 'Раздельное написание'),
    ('опечатка/раздельное написание', 2, 'Раздельное написание'),
    ('жаргон',                       3, 'Жаргон'),
    ('опечатка',                     4, 'Опечатка, транслит, раскладка'),
    ('транслит',                     4, 'Опечатка, транслит, раскладка'),
    ('опечатка/транслит',            4, 'Опечатка, транслит, раскладка'),
    ('раскладка',                    4, 'Опечатка, транслит, раскладка'),
    ('намерение',                    5, 'Намерение: ПО или железо'),
    ('описание задачи',              6, 'Описание задачи')
) AS t(type, group_order, query_group);

CREATE OR REPLACE TABLE fact_eval AS
WITH src AS (
    SELECT row_number() OVER () AS query_id, * FROM results
),
long AS (
    SELECT query_id, query, type, source, 'baseline' AS engine,
           base_n AS n_results, base_hit1 AS hit1, base_hit4 AS hit4,
           NULL::DOUBLE AS confidence, NULL::DOUBLE AS latency_ms
    FROM src
    UNION ALL
    SELECT query_id, query, type, source, 'smart',
           smart_n, smart_hit1, smart_hit4, confidence, latency_ms
    FROM src
)
SELECT l.*, g.query_group, g.group_order,
       CASE WHEN source = 'выборка организатора' THEN 'organizer' ELSE 'scenario' END AS sample
FROM long l
LEFT JOIN dim_query_group g USING (type);
