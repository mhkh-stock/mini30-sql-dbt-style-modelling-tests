-- Lesson 8: accepted_values with severity=warn.
-- WhatsApp is real traffic but not yet an approved channel value:
-- surface it as a warning instead of failing (or hiding) the build.
SELECT channel, COUNT(*) AS orders, SUM(revenue_pkr) AS revenue_pkr
FROM fct_orders
WHERE channel NOT IN ('In-Store', 'Online', 'Phone')
GROUP BY channel;
