-- Tạo 4 database độc lập — mỗi microservice sở hữu riêng 1 database (Database-per-Service)
-- Chạy bằng: psql -U postgres -f db/init/00_create_databases.sql (sau đó chạy lần lượt 01..04)
-- Trong Docker, file này được chạy tự động bởi postgres image.
SELECT 'CREATE DATABASE db_auth ENCODING ''UTF8'' TEMPLATE template0'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'db_auth')\gexec
SELECT 'CREATE DATABASE db_fee ENCODING ''UTF8'' TEMPLATE template0'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'db_fee')\gexec
SELECT 'CREATE DATABASE db_otp ENCODING ''UTF8'' TEMPLATE template0'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'db_otp')\gexec
SELECT 'CREATE DATABASE db_payment ENCODING ''UTF8'' TEMPLATE template0'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'db_payment')\gexec
