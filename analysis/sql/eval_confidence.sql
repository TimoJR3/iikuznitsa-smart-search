-- Отличает ли уверенность поиска верный ответ от неверного: от этого зависит, когда звать LLM.
SELECT hit1,
       count(*)                       AS queries,
       round(min(confidence), 2)      AS min_confidence,
       round(median(confidence), 2)   AS median_confidence,
       round(max(confidence), 2)      AS max_confidence
FROM fact_eval
WHERE engine = 'smart'
GROUP BY hit1
ORDER BY hit1 DESC;
