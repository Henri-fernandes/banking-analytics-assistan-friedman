-- Publicação administrativa do índice documental. Histórico em schema separado.
CREATE SCHEMA friedman_busca;
REVOKE ALL ON SCHEMA friedman_busca FROM PUBLIC,anon,authenticated;
GRANT USAGE ON SCHEMA friedman_busca,extensions TO friedman_app,friedman_indexador;
CREATE TABLE friedman_busca.migracoes (
    versao TEXT PRIMARY KEY,checksum TEXT NOT NULL,
    aplicado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE friedman_busca.vetores (
    workspace TEXT NOT NULL CHECK (char_length(workspace) BETWEEN 1 AND 100),
    indice TEXT NOT NULL CHECK (indice ~ '^[0-9a-f]{64}$'),
    ordem INTEGER NOT NULL CHECK (ordem BETWEEN 0 AND 999),
    trecho_id TEXT NOT NULL CHECK (char_length(trecho_id) BETWEEN 1 AND 200),
    embedding extensions.vector(384) NOT NULL CHECK (extensions.vector_norm(embedding)>0),
    PRIMARY KEY(workspace,indice,ordem),UNIQUE(workspace,indice,trecho_id)
);
REVOKE ALL ON ALL TABLES IN SCHEMA friedman_busca FROM PUBLIC,anon,authenticated;
GRANT SELECT ON friedman_busca.vetores TO friedman_app;
GRANT SELECT,INSERT,UPDATE,DELETE ON friedman_busca.vetores TO friedman_indexador;
ALTER TABLE friedman_busca.vetores ENABLE ROW LEVEL SECURITY;
ALTER TABLE friedman_busca.vetores FORCE ROW LEVEL SECURITY;
CREATE POLICY leitura_workspace ON friedman_busca.vetores FOR SELECT TO friedman_app
    USING (workspace = NULLIF(current_setting('friedman.workspace',true),''));
CREATE POLICY indexacao_workspace ON friedman_busca.vetores TO friedman_indexador
    USING (workspace = NULLIF(current_setting('friedman.workspace',true),''))
    WITH CHECK (workspace = NULLIF(current_setting('friedman.workspace',true),''));
