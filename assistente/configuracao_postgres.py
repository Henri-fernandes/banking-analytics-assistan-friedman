"""Configuração administrativa privada e teste PostgreSQL somente leitura."""
import getpass
import json
import os
from pathlib import Path
import re
import ssl
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
CONFIG=ROOT/'.tools/segredos/postgres-admin.json'
HOST_PADRAO='aws-0-us-west-2.pooler.supabase.com'
CAMPOS={'host','port','dbname','user','password'}


def validar(config):
    if not isinstance(config,dict) or set(config)!=CAMPOS:
        raise ValueError('config_postgres_invalida: campos inválidos')
    if not isinstance(config['host'],str) or not re.fullmatch(r'[a-z0-9-]+\.pooler\.supabase\.com',config['host']):
        raise ValueError('config_postgres_invalida: copie o Host do Session pooler')
    if type(config['port']) is not int or config['port']!=5432:
        raise ValueError('config_postgres_invalida: Session pooler exige porta 5432 nesta configuração')
    if not isinstance(config['dbname'],str) or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,62}',config['dbname']):
        raise ValueError('config_postgres_invalida: nome de banco inválido')
    if not isinstance(config['user'],str) or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*\.[a-z0-9]{10,64}',config['user']):
        raise ValueError('config_postgres_invalida: copie o User completo, incluindo ponto e identificador do projeto')
    password=config['password']
    if not isinstance(password,str) or not 1<=len(password)<=4096 or any(c in password for c in ('\x00','\r','\n')) or '[YOUR-' in password.upper():
        raise ValueError('config_postgres_invalida: informe a senha real criada para o banco, não o placeholder')
    return dict(config)


def configurar(caminho=CONFIG,atualizar=False):
    path=Path(caminho);exists=path.exists()
    if exists and not atualizar: raise ValueError('ja_configurado: use --atualizar para corrigir a configuração')
    if not sys.stdin.isatty(): raise ValueError('terminal_interativo_obrigatorio: use o terminal do VS Code')
    old={}
    if exists:
        try:
            old=json.loads(path.read_text(encoding='utf-8'))
            if not isinstance(old,dict) or set(old)!=CAMPOS: raise ValueError()
        except Exception: raise ValueError('config_postgres_invalida: arquivo anterior ilegível; não foi alterado') from None
    config={
        'host':input('Host ['+old.get('host',HOST_PADRAO)+']: ').strip() or old.get('host',HOST_PADRAO),
        'port':5432,'dbname':'postgres','user':'','password':'validacao-temporaria'}
    port=input('Port ['+str(old.get('port',5432))+']: ').strip() or str(old.get('port',5432))
    if port!='5432': raise ValueError('config_postgres_invalida: a porta deve ser 5432')
    config['dbname']=input('Database ['+old.get('dbname','postgres')+']: ').strip() or old.get('dbname','postgres')
    config['user']=input('User completo (copie do Supabase; Enter mantém o atual): ').strip() or old.get('user','')
    validar(config)
    password=getpass.getpass('Senha do banco (entrada oculta; Enter mantém a atual): ')
    config['password']=password if password else old.get('password','')
    config=validar(config)
    path.parent.mkdir(parents=True,exist_ok=True)
    if exists:
        fd,temporary=tempfile.mkstemp(prefix='postgres-',suffix='.tmp',dir=path.parent)
        try:
            with os.fdopen(fd,'w',encoding='utf-8') as stream:
                json.dump(config,stream,indent=2);stream.write('\n')
            os.replace(temporary,path)
        finally: Path(temporary).unlink(missing_ok=True)
    else:
        with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'w',encoding='utf-8') as stream:
            json.dump(config,stream,indent=2);stream.write('\n')


def carregar(caminho=CONFIG):
    try: config=json.loads(Path(caminho).read_text(encoding='utf-8'))
    except Exception: raise ValueError('config_postgres_invalida: execute configurar-postgres no terminal') from None
    return validar(config)


def verificar(config,conectar=None,certificado=None):
    config=validar(config)
    rootcert='system'
    if certificado is not None:
        try:
            path=Path(certificado).resolve(strict=True)
            ssl.create_default_context(cafile=str(path))
            rootcert=str(path)
        except (OSError,ValueError,RuntimeError):
            raise ValueError('postgres_certificado_invalido: informe o certificado CA baixado do painel Supabase') from None
    if conectar is None:
        try: from psycopg import connect
        except ImportError: raise ValueError('postgres_indisponivel: instale requirements-cloud.txt') from None
        conectar=connect
    try:
        with conectar(**config,connect_timeout=8,sslmode='verify-full',sslrootcert=rootcert,application_name='friedman-verificacao') as conn:
            conn.execute('SET TRANSACTION READ ONLY')
            conn.execute("SET LOCAL statement_timeout = '8s'")
            row=conn.execute("SELECT current_database(), current_user, current_setting('transaction_read_only')").fetchone()
            if not conn.pgconn.ssl_in_use or row[2]!='on': raise RuntimeError('Verificação de transporte/transação não concluída')
            return {'status':'confirmado','escopo':'conexao_postgres','banco':row[0],'papel':row[1],
                    'tls_verificado':True,'somente_leitura':True,'tabelas_criadas':False}
    except Exception as exc:
        raw=str(exc).lower()
        if 'certificate' in raw or 'certificado' in raw: code='postgres_tls_indisponivel: certificado não validado; não houve fallback sem TLS'
        elif 'password authentication failed' in raw: code='postgres_acesso_negado: confira a senha do banco'
        elif 'tenant or user not found' in raw: code='postgres_acesso_negado: confira Host e User completos do pooler'
        else: code='postgres_indisponivel: conexão não confirmada; confira os parâmetros e a rede'
        raise ValueError(code) from None
