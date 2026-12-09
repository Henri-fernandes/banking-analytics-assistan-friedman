-- Migração 002. Bloqueia contexto ausente/vazio e chaves fora do formato SHA-256.
DO $migration$
DECLARE tabela TEXT;
BEGIN
    FOREACH tabela IN ARRAY ARRAY['sessoes','conversas','requisicoes','preferencias']
    LOOP
        EXECUTE format('ALTER TABLE friedman.%I ADD CONSTRAINT chave_sha256 CHECK (chave ~ ''^[0-9a-f]{64}$'')',tabela);
        EXECUTE format('ALTER POLICY isolamento_identidade ON friedman.%I
            USING (chave = NULLIF(current_setting(''friedman.chave'',true),''''))
            WITH CHECK (chave = NULLIF(current_setting(''friedman.chave'',true),''''))',tabela);
    END LOOP;
END
$migration$;
