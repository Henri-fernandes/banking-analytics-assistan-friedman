"""Migração administrativa explícita; o runtime não recebe poderes de DDL."""
import hashlib
import json
import os
from pathlib import Path
import secrets
from urllib.parse import quote

from assistente.configuracao_postgres import ROOT,validar
from assistente.postgres import certificado_tls

RUNTIME=ROOT/'.tools/segredos/postgres-runtime.json'
MIGRACAO=ROOT/'deploy/postgres.sql'
MIGRACOES=(('001',MIGRACAO),('002',ROOT/'deploy/postgres-002-contexto.sql'))
VERSAO=MIGRACOES[-1][0]


def credencial_runtime(admin,caminho=RUNTIME,criar=False,papel='friedman_app'):
    admin=validar(admin);path=Path(caminho)
    if papel not in ('friedman_app','friedman_indexador'): raise ValueError('postgres_runtime_invalido: papel não permitido')
    expected=papel+'.'+admin['user'].split('.',1)[1]
    if not path.exists():
        if not criar: raise ValueError('postgres_runtime_ausente: restaure a credencial privada existente')
        config={**admin,'user':expected,'password':secrets.token_urlsafe(32)}
        path.parent.mkdir(parents=True,exist_ok=True)
        try:
            with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'w',encoding='utf-8') as f:
                json.dump(config,f,indent=2);f.write('\n')
        except FileExistsError: pass
    try:
        config=validar(json.loads(path.read_text(encoding='utf-8')))
        if config['user']!=expected or any(config[k]!=admin[k] for k in ('host','port','dbname')):
            raise ValueError()
    except Exception:
        raise ValueError('postgres_runtime_invalido: arquivo privado não corresponde ao projeto/papel esperado') from None
    return config


def url_runtime(config,papel='friedman_app'):
    config=validar(config)
    if papel not in ('friedman_app','friedman_indexador') or not config['user'].startswith(papel+'.'):
        raise ValueError('postgres_runtime_invalido: papel limitado obrigatório')
    return ('postgresql://'+quote(config['user'],safe='')+':'+quote(config['password'],safe='')+
            '@'+config['host']+':'+str(config['port'])+'/'+quote(config['dbname'],safe=''))


def verificador_senha(conn,password,papel='friedman_app'):
    if papel not in ('friedman_app','friedman_indexador'): raise ValueError('postgres_runtime_invalido: papel não permitido')
    return conn.pgconn.encrypt_password(password.encode(),papel.encode(),b'scram-sha-256').decode()


def verificar_estrutura(conn):
    role=conn.execute("""SELECT rolsuper,rolcreatedb,rolcreaterole,rolreplication,rolbypassrls,rolcanlogin
                         FROM pg_roles WHERE rolname='friedman_app'""").fetchone()
    if role is None or any(role[:5]) or not role[5]:
        raise ValueError('postgres_estrutura_invalida: privilégios do papel divergentes')
    memberships=conn.execute("""SELECT count(*) FROM pg_auth_members m JOIN pg_roles r ON r.oid=m.member
                                WHERE r.rolname='friedman_app'""").fetchone()[0]
    if memberships: raise ValueError('postgres_estrutura_invalida: papel não deve herdar outros papéis')
    rows=conn.execute("""SELECT c.relname,c.relrowsecurity,c.relforcerowsecurity,r.rolname
        FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace JOIN pg_roles r ON r.oid=c.relowner
        WHERE n.nspname='friedman' AND c.relname IN ('sessoes','conversas','requisicoes','preferencias')""").fetchall()
    tables=('sessoes','conversas','requisicoes','preferencias')
    if len(rows)!=4 or any(not enabled or not forced or owner!='postgres' for _,enabled,forced,owner in rows):
        raise ValueError('postgres_estrutura_invalida: tabelas/RLS divergentes')
    schema_owner=conn.execute("SELECT pg_get_userbyid(nspowner) FROM pg_namespace WHERE nspname='friedman'").fetchone()
    migration_owner=conn.execute("SELECT pg_get_userbyid(relowner) FROM pg_class WHERE oid='friedman.migracoes'::regclass").fetchone()
    if schema_owner!=('postgres',) or migration_owner!=('postgres',):
        raise ValueError('postgres_estrutura_invalida: proprietário divergente')
    expr="(chave = NULLIF(current_setting('friedman.chave'::text, true), ''::text))"
    policies=conn.execute("""SELECT tablename,policyname,permissive,roles,cmd,qual,with_check
                              FROM pg_policies WHERE schemaname='friedman'""").fetchall()
    expected=[(t,'isolamento_identidade','PERMISSIVE',['friedman_app'],'ALL',expr,expr) for t in tables]
    if sorted(policies)!=sorted(expected):
        raise ValueError('postgres_estrutura_invalida: políticas de isolamento divergentes')
    constraints=conn.execute("""SELECT c.relname,k.convalidated,pg_get_constraintdef(k.oid)
        FROM pg_constraint k JOIN pg_class c ON c.oid=k.conrelid JOIN pg_namespace n ON n.oid=c.relnamespace
        WHERE n.nspname='friedman' AND k.conname='chave_sha256'""").fetchall()
    if sorted(constraints)!=sorted((t,True,"CHECK ((chave ~ '^[0-9a-f]{64}$'::text))") for t in tables):
        raise ValueError('postgres_estrutura_invalida: restrições de identidade divergentes')
    grants=conn.execute("""SELECT t,p,has_table_privilege('friedman_app','friedman.'||t,p)
        FROM unnest(ARRAY['sessoes','conversas','requisicoes','preferencias','migracoes']) AS t
        CROSS JOIN unnest(ARRAY['SELECT','INSERT','UPDATE','DELETE','TRUNCATE','REFERENCES','TRIGGER']) AS p""").fetchall()
    expected_grants=[(t,p,t!='migracoes' and p in ('SELECT','INSERT','UPDATE','DELETE'))
                     for t in (*tables,'migracoes') for p in ('SELECT','INSERT','UPDATE','DELETE','TRUNCATE','REFERENCES','TRIGGER')]
    if sorted(grants)!=sorted(expected_grants):
        raise ValueError('postgres_estrutura_invalida: permissões de tabela divergentes')
    forbidden=conn.execute("""SELECT has_schema_privilege('friedman_app','friedman','CREATE'),
        has_schema_privilege('friedman_app','public','CREATE'),
        has_table_privilege('friedman_app','friedman.migracoes','SELECT'),
        has_table_privilege('friedman_app','friedman.sessoes','TRUNCATE')""").fetchone()
    if any(forbidden): raise ValueError('postgres_estrutura_invalida: privilégios excedentes')


def preparar(admin,certificado,caminho=RUNTIME,conectar=None,renovar=False):
    admin=validar(admin);ca=certificado_tls(certificado)
    if not admin['user'].startswith('postgres.'):
        raise ValueError('preparacao_postgres_falhou: use a configuração administrativa apenas nesta etapa')
    if conectar is None:
        from psycopg import connect
        conectar=connect
    from psycopg import sql
    scripts=[(v,p.read_text(encoding='utf-8')) for v,p in MIGRACOES]
    pending=Path(caminho).with_name(Path(caminho).name+'.pendente')
    if pending.exists() and not renovar:
        raise ValueError('preparacao_postgres_falhou: renovação pendente; execute com --renovar-senha')
    etapa='conexao'
    try:
        with conectar(**admin,connect_timeout=8,sslmode='verify-full',sslrootcert=ca,
                      application_name='friedman-migracao',prepare_threshold=None) as conn:
            conn.execute("SET LOCAL statement_timeout = '15s'")
            conn.execute("SET LOCAL lock_timeout = '8s'")
            conn.execute('SELECT pg_advisory_xact_lock(749326401)')
            etapa='precondicoes'
            exists=conn.execute("SELECT EXISTS(SELECT 1 FROM pg_namespace WHERE nspname='friedman')").fetchone()[0]
            if exists:
                if conn.execute("SELECT to_regclass('friedman.migracoes')").fetchone()[0] is None:
                    raise ValueError('preparacao_postgres_falhou: schema existente sem migração reconhecida')
                credencial_runtime(admin,caminho,criar=False)
            else:
                if conn.execute("SELECT EXISTS(SELECT 1 FROM pg_roles WHERE rolname='friedman_app')").fetchone()[0]:
                    raise ValueError('preparacao_postgres_falhou: papel preexistente não será alterado')
                config=credencial_runtime(admin,caminho,criar=True)
                etapa='papel'
                conn.execute(sql.SQL('CREATE ROLE friedman_app LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB '
                                    'NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS CONNECTION LIMIT 5')
                             .format(sql.Literal(verificador_senha(conn,config['password']))))
            known=dict(conn.execute('SELECT versao,checksum FROM friedman.migracoes').fetchall()) if exists else {}
            if set(known)-{v for v,_ in scripts}:
                raise ValueError('preparacao_postgres_falhou: versão de migração desconhecida')
            if exists and '001' not in known:
                raise ValueError('preparacao_postgres_falhou: migração inicial ausente')
            for version,script in scripts:
                checksum=hashlib.sha256(script.encode()).hexdigest()
                if version in known:
                    if known[version]!=checksum:
                        raise ValueError('preparacao_postgres_falhou: checksum divergente')
                    continue
                etapa='migracao_'+version
                conn.execute(script,prepare=False)
                conn.execute('INSERT INTO friedman.migracoes(versao,checksum) VALUES(%s,%s)',(version,checksum))
            if renovar:
                etapa='renovar_senha'
                new=credencial_runtime(admin,pending,criar=True)
                conn.execute(sql.SQL('ALTER ROLE friedman_app PASSWORD {}').format(sql.Literal(verificador_senha(conn,new['password']))))
            etapa='verificacao'
            verificar_estrutura(conn)
        if renovar:
            etapa='salvar_runtime'
            os.replace(pending,Path(caminho))
        return {'status':'confirmado','escopo':'preparacao_historico_postgres','migracao':VERSAO,
                'reaplicacao':bool(exists),'papel':'friedman_app','tabelas_historico':4,
                'rls_forcada':True,'senha_renovada':bool(renovar),'credencial_privada':'.tools/segredos/postgres-runtime.json'}
    except ValueError:
        raise
    except Exception as exc:
        code=getattr(exc,'sqlstate',None) or type(exc).__name__
        raise ValueError('preparacao_postgres_falhou: etapa '+etapa+' ('+code+')') from None
