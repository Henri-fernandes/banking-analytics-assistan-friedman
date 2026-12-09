-- Migração 001. Executada pelo administrador via preparar-postgres.
-- O executor cria friedman_app com senha privada antes desta migração.
-- Não exponha este schema na Data API.
CREATE SCHEMA friedman;
REVOKE ALL ON SCHEMA friedman FROM PUBLIC, anon, authenticated;
GRANT USAGE ON SCHEMA friedman TO friedman_app;
CREATE TABLE friedman.migracoes (
    versao TEXT PRIMARY KEY, checksum TEXT NOT NULL,
    aplicado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE friedman.sessoes (
    chave TEXT PRIMARY KEY, atualizado DOUBLE PRECISION NOT NULL, conteudo TEXT NOT NULL
);
CREATE TABLE friedman.conversas (
    chave TEXT NOT NULL, id TEXT NOT NULL, atualizado DOUBLE PRECISION NOT NULL,
    titulo TEXT NOT NULL, conteudo TEXT NOT NULL, PRIMARY KEY(chave,id)
);
CREATE TABLE friedman.requisicoes (
    chave TEXT NOT NULL, conversa TEXT NOT NULL, id TEXT NOT NULL,
    assinatura TEXT NOT NULL, atualizado DOUBLE PRECISION NOT NULL,
    resposta TEXT NOT NULL, PRIMARY KEY(chave,conversa,id)
);
CREATE TABLE friedman.preferencias (
    chave TEXT NOT NULL, nome TEXT NOT NULL, valor TEXT NOT NULL,
    expira DOUBLE PRECISION NOT NULL, PRIMARY KEY(chave,nome)
);
CREATE INDEX conversas_por_usuario_data ON friedman.conversas(chave,atualizado DESC);
CREATE INDEX requisicoes_por_usuario_data ON friedman.requisicoes(chave,atualizado);
REVOKE ALL ON ALL TABLES IN SCHEMA friedman FROM PUBLIC, anon, authenticated;
GRANT SELECT,INSERT,UPDATE,DELETE ON friedman.sessoes,friedman.conversas,
    friedman.requisicoes,friedman.preferencias TO friedman_app;
DO $migration$
DECLARE tabela TEXT;
BEGIN
    FOREACH tabela IN ARRAY ARRAY['sessoes','conversas','requisicoes','preferencias']
    LOOP
        EXECUTE format('ALTER TABLE friedman.%I ENABLE ROW LEVEL SECURITY',tabela);
        EXECUTE format('ALTER TABLE friedman.%I FORCE ROW LEVEL SECURITY',tabela);
        EXECUTE format(
            'CREATE POLICY isolamento_identidade ON friedman.%I TO friedman_app
             USING (chave = current_setting(''friedman.chave'',true))
             WITH CHECK (chave = current_setting(''friedman.chave'',true))',tabela);
    END LOOP;
END
$migration$;
