-- The four dbt generic tests, as the SQL templates dbt compiles.
-- src/run_tests.py instantiates these from models/schema.yml.
-- Convention (dbt's): a test PASSES when it returns zero rows;
-- every returned row is a failing record you can inspect.

-- unique(model, column):
--   SELECT column, COUNT(*) AS n FROM model
--   WHERE column IS NOT NULL GROUP BY column HAVING COUNT(*) > 1;

-- not_null(model, column):
--   SELECT * FROM model WHERE column IS NULL;

-- relationships(model, column, to, field):
--   SELECT model.column FROM model
--   LEFT JOIN to ON model.column = to.field
--   WHERE model.column IS NOT NULL AND to.field IS NULL;

-- accepted_values(model, column, values):
--   SELECT * FROM model WHERE column NOT IN (values...);

-- Teaching note: accepted_values and relationships PASS on NULL
-- (in SQL, NULL NOT IN (...) is NULL, not true — real dbt has the
-- same semantics). Pair them with not_null wherever the value
-- must exist, as models/schema.yml does.
