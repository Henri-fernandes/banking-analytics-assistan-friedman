"""Preparação explícita do schema vetorial, separada do histórico e do leitor."""
import hashlib
from pathlib import Path

from assistente.configuracao_postgres import ROOT,validar
from assistente.preparacao_postgres import credencial_runtime,verificador_senha,verificar_estrutura as verificar_historico
from fontes.conexao_postgres import certificado_tls

INDEXADOR=ROOT/'.tools/segredos/postgres-indexador.json'
MIGRACAO=ROOT/'deploy/pgvector-001.sql'


class _ErroPreparacao(ValueError):
    pass


def verificar_estrutura(conn):
    conn.execute('SET LOCAL search_path = pg_catalog')
    role=conn.execute("""SELECT rolsuper,rolcreatedb,rolcreaterole,rolreplication,rolbypassrls,rolinherit,rolcanlogin
        FROM pg_roles WHERE rolname='friedman_indexador'""").fetchone()
    if role is None or any(role[:6]) or not role[6]:
        raise _ErroPreparacao('preparacao_pgvector_falhou: privilégios do indexador divergentes')
    membership=conn.execute("SELECT count(*) FROM pg_auth_members WHERE member='friedman_indexador'::regrole").fetchone()[0]
    if membership: raise _ErroPreparacao('preparacao_pgvector_falhou: indexador não deve herdar papéis')
    if conn.execute("SELECT pg_get_userbyid(nspowner) FROM pg_namespace WHERE nspname='friedman_busca'").fetchone()!=('postgres',):
        raise _ErroPreparacao('preparacao_pgvector_falhou: proprietário do schema divergente')
    tables=conn.execute("""SELECT c.relname,c.relrowsecurity,c.relforcerowsecurity,pg_get_userbyid(c.relowner)
        FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
        WHERE n.nspname='friedman_busca' AND c.relkind='r' ORDER BY c.relname""").fetchall()
    if tables!=[('migracoes',False,False,'postgres'),('vetores',True,True,'postgres')]:
        raise _ErroPreparacao('preparacao_pgvector_falhou: tabelas ou RLS divergentes')
    expr="(workspace = NULLIF(current_setting('friedman.workspace'::text, true), ''::text))"
    policies=conn.execute("""SELECT tablename,policyname,permissive,roles,cmd,qual,with_check
        FROM pg_policies WHERE schemaname='friedman_busca' ORDER BY policyname""").fetchall()
    expected=[('vetores','indexacao_workspace','PERMISSIVE',['friedman_indexador'],'ALL',expr,expr),
              ('vetores','leitura_workspace','PERMISSIVE',['friedman_app'],'SELECT',expr,None)]
    if policies!=expected: raise _ErroPreparacao('preparacao_pgvector_falhou: políticas de workspace divergentes')
    vector=conn.execute("""SELECT t.typname,n.nspname,a.atttypmod FROM pg_attribute a
        JOIN pg_type t ON t.oid=a.atttypid JOIN pg_namespace n ON n.oid=t.typnamespace
        WHERE a.attrelid='friedman_busca.vetores'::regclass AND a.attname='embedding'""").fetchone()
    if vector!=('vector','extensions',384): raise _ErroPreparacao('preparacao_pgvector_falhou: tipo/dimensão divergente')
    constraints=conn.execute("""SELECT conname,contype,convalidated,pg_get_constraintdef(oid)
        FROM pg_constraint WHERE conrelid='friedman_busca.vetores'::regclass ORDER BY conname""").fetchall()
    expected_constraints=[
        ('vetores_embedding_check','c',True,'CHECK ((extensions.vector_norm(embedding) > (0)::double precision))'),
        ('vetores_indice_check','c',True,"CHECK ((indice ~ '^[0-9a-f]{64}$'::text))"),
        ('vetores_ordem_check','c',True,'CHECK (((ordem >= 0) AND (ordem <= 999)))'),
        ('vetores_pkey','p',True,'PRIMARY KEY (workspace, indice, ordem)'),
        ('vetores_trecho_id_check','c',True,'CHECK (((char_length(trecho_id) >= 1) AND (char_length(trecho_id) <= 200)))'),
        ('vetores_workspace_check','c',True,'CHECK (((char_length(workspace) >= 1) AND (char_length(workspace) <= 100)))'),
        ('vetores_workspace_indice_trecho_id_key','u',True,'UNIQUE (workspace, indice, trecho_id)')]
    if constraints!=expected_constraints:
        raise _ErroPreparacao('preparacao_pgvector_falhou: restrições do índice divergentes')
    schemas=conn.execute("""SELECT r,s,p,has_schema_privilege(r,s,p)
        FROM unnest(ARRAY['friedman_app','friedman_indexador']) AS r
        CROSS JOIN unnest(ARRAY['friedman_busca','extensions']) AS s
        CROSS JOIN unnest(ARRAY['USAGE','CREATE']) AS p""").fetchall()
    expected_schemas=[(r,s,p,p=='USAGE') for r in ('friedman_app','friedman_indexador')
                      for s in ('friedman_busca','extensions') for p in ('USAGE','CREATE')]
    if sorted(schemas)!=sorted(expected_schemas):
        raise _ErroPreparacao('preparacao_pgvector_falhou: acesso aos schemas divergente')
    grants=conn.execute("""SELECT r,t,p,has_table_privilege(r,'friedman_busca.'||t,p)
        FROM unnest(ARRAY['friedman_app','friedman_indexador']) AS r
        CROSS JOIN unnest(ARRAY['vetores','migracoes']) AS t
        CROSS JOIN unnest(ARRAY['SELECT','INSERT','UPDATE','DELETE','TRUNCATE','REFERENCES','TRIGGER']) AS p""").fetchall()
    expected_grants=[(r,t,p,t=='vetores' and (p=='SELECT' or (r=='friedman_indexador' and p in ('INSERT','UPDATE','DELETE'))))
        for r in ('friedman_app','friedman_indexador') for t in ('vetores','migracoes')
        for p in ('SELECT','INSERT','UPDATE','DELETE','TRUNCATE','REFERENCES','TRIGGER')]
    if sorted(grants)!=sorted(expected_grants): raise _ErroPreparacao('preparacao_pgvector_falhou: permissões de tabela divergentes')
    forbidden=conn.execute("""SELECT has_schema_privilege('friedman_indexador','friedman','USAGE'),
        has_schema_privilege('friedman_indexador','friedman_busca','CREATE'),
        has_schema_privilege('friedman_indexador','public','CREATE'),
        has_schema_privilege('friedman_app','friedman_busca','CREATE')""").fetchone()
    if any(forbidden): raise _ErroPreparacao('preparacao_pgvector_falhou: permissões excedentes de schema')


def preparar(admin,certificado,caminho=INDEXADOR,conectar=None):
    admin=validar(admin);ca=certificado_tls(certificado)
    if not admin['user'].startswith('postgres.'):
        raise ValueError('preparacao_pgvector_falhou: configuração administrativa obrigatória')
    if conectar is None:
        from psycopg import connect
        conectar=connect
    from psycopg import sql
    script=MIGRACAO.read_text(encoding='utf-8')
    digest=hashlib.sha256(script.encode()).hexdigest();etapa='conexao'
    try:
        with conectar(**admin,connect_timeout=8,sslmode='verify-full',sslrootcert=ca,
                      prepare_threshold=None,application_name='friedman-migracao-vetorial') as conn:
            conn.execute("SET LOCAL statement_timeout = '15s'")
            conn.execute("SET LOCAL lock_timeout = '8s'")
            conn.execute('SELECT pg_advisory_xact_lock(749326401)')
            verificar_historico(conn)
            ext=conn.execute("SELECT n.nspname FROM pg_extension e JOIN pg_namespace n ON n.oid=e.extnamespace WHERE e.extname='vector'").fetchone()
            if ext is not None and ext!=('extensions',):
                raise _ErroPreparacao('preparacao_pgvector_falhou: extensão instalada em schema diferente')
            if ext is None:
                etapa='extensao'
                conn.execute('CREATE EXTENSION vector WITH SCHEMA extensions')
            exists=conn.execute("SELECT to_regnamespace('friedman_busca') IS NOT NULL").fetchone()[0]
            etapa='precondicoes'
            if exists:
                known=dict(conn.execute('SELECT versao,checksum FROM friedman_busca.migracoes').fetchall())
                if known!={'001':digest}: raise _ErroPreparacao('preparacao_pgvector_falhou: versão desconhecida ou checksum divergente')
                credencial_runtime(admin,caminho,criar=False,papel='friedman_indexador')
            else:
                if conn.execute("SELECT EXISTS(SELECT 1 FROM pg_roles WHERE rolname='friedman_indexador')").fetchone()[0]:
                    raise _ErroPreparacao('preparacao_pgvector_falhou: papel preexistente não será alterado')
                config=credencial_runtime(admin,caminho,criar=True,papel='friedman_indexador')
                etapa='papel'
                conn.execute(sql.SQL('CREATE ROLE friedman_indexador LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB NOCREATEROLE '
                    'NOINHERIT NOREPLICATION NOBYPASSRLS CONNECTION LIMIT 3').format(sql.Literal(verificador_senha(conn,config['password'],papel='friedman_indexador'))))
                etapa='migracao'
                conn.execute(script,prepare=False)
                conn.execute("INSERT INTO friedman_busca.migracoes(versao,checksum) VALUES('001',%s)",(digest,))
            etapa='auditoria'
            verificar_estrutura(conn)
            verificar_historico(conn)
            version=conn.execute("SELECT extversion FROM pg_extension WHERE extname='vector'").fetchone()[0]
        return {'status':'confirmado','escopo':'preparacao_pgvector','versao_extensao':version,
                'reaplicacao':bool(exists),'migracao':'001','dimensao':384,'rls_forcada':True,
                'leitor':'friedman_app','indexador':'friedman_indexador',
                'credencial_privada':'.tools/segredos/postgres-indexador.json'}
    except _ErroPreparacao:
        raise
    except Exception as exc:
        code=getattr(exc,'sqlstate',None) or type(exc).__name__
        raise ValueError('preparacao_pgvector_falhou: etapa '+etapa+' ('+code+')') from None
