SELECT current_database(), current_schema();


SELECT *
FROM information_schema.tables
WHERE table_schema = 'public'
AND table_name = 'users';


SELECT
    current_database() AS database_name,
    current_schema() AS schema_name,
    to_regclass('public.users') AS users_table;