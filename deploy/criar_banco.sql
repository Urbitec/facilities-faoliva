-- Rodar como root no MariaDB:  sudo mariadb < deploy/criar_banco.sql
-- (troque a senha antes)
CREATE DATABASE IF NOT EXISTS chamados CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER IF NOT EXISTS 'chamados_app'@'localhost' IDENTIFIED BY 'TROQUE_A_SENHA';
GRANT ALL PRIVILEGES ON chamados.* TO 'chamados_app'@'localhost';
FLUSH PRIVILEGES;
