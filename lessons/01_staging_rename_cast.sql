-- Lesson 1: staging = rename, cast, canonicalise (never business logic).
-- Raw channel/status arrive mixed-case; staging fixes them once.
SELECT channel, status, COUNT(*) AS orders
FROM stg_orders GROUP BY channel, status
ORDER BY channel, status;
