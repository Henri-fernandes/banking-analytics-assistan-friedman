-- Execute pelo administrador antes de iniciar a aplicação.
-- Schema privado de histórico. Não o exponha na Data API/PostgREST.
CREATE SCHEMA IF NOT EXISTS friedman;
REVOKE ALL ON SCHEMA friedman FROM PUBLIC;
-- Configure um papel de aplicação com acesso apenas a esse schema/tabelas.
-- Não use a credencial administrativa em implantação corporativa.
-- As tabelas são criadas pelo contrato do repositório no primeiro bootstrap;
-- identidade/autorização/RLS precisam ser verificadas na conta antes do aceite.
