SELECT current_database();

SELECT
    table_schema,
    table_name,
    table_type
FROM information_schema.tables
WHERE table_name = 'users';