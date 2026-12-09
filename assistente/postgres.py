"""Conexão PostgreSQL para o contrato do histórico, sem fallback para disco."""
import hashlib
from pathlib import Path
import re
import sqlite3
import ssl
from urllib.parse import urlsplit
from assistente.historico import HistoricoLocal


class _Conexao:
    def __init__(self,raw): self.raw=raw
    def __enter__(self): self.raw.__enter__();return self
    def __exit__(self,*args):
        try: return self.raw.__exit__(*args)
        except Exception: raise sqlite3.OperationalError('Falha na transação remota') from None
    def close(self): self.raw.close()
    def execute(self,sql,args=()):
        # Somente SQL fixo do repositório; nenhum SQL recebido de usuário/modelo.
        sql=sql.replace('?', '%s').replace(' REAL ', ' DOUBLE PRECISION ')
        try: return self.raw.execute(sql,args)
        except Exception: raise sqlite3.OperationalError('Falha no armazenamento remoto') from None


def certificado_tls(certificado=None):
    if certificado is None: return 'system'
    try:
        path=Path(certificado).resolve(strict=True)
        ssl.create_default_context(cafile=str(path))
        return str(path)
    except (OSError,ValueError,RuntimeError):
        raise ValueError('postgres_certificado_invalido: certificado CA ausente ou ilegível') from None


class HistoricoPostgres(HistoricoLocal):
    def __init__(self,parametros,certificado=None):
        self.parametros=dict(parametros);self.certificado=certificado_tls(certificado)
        super().__init__(None,conexao=self._conexao,inicializar=False)

    def _conexao(self,sid=None):
        if not isinstance(sid,str) or not sid:
            raise ValueError('historico_indisponivel: identidade obrigatória para armazenamento remoto')
        raw=None
        try:
            import psycopg
            raw=psycopg.connect(**self.parametros,connect_timeout=5,sslmode='verify-full',sslrootcert=self.certificado,
                                application_name='friedman-historico',prepare_threshold=None)
            raw.execute("SET LOCAL statement_timeout = '10s'")
            if raw.execute('SELECT current_user').fetchone()!=('friedman_app',):
                raise ValueError('Papel efetivo divergente')
            raw.execute("SELECT set_config('search_path','pg_catalog,friedman',true)")
            raw.execute("SELECT set_config('friedman.chave',%s,true)",(hashlib.sha256(sid.encode()).hexdigest(),))
            return _Conexao(raw)
        except Exception:
            if raw is not None: raw.close()
            raise sqlite3.OperationalError('Não foi possível conectar ao armazenamento remoto') from None


def historico_postgres(dsn,certificado=None):
    if not isinstance(dsn,str) or not dsn.startswith(('postgres://','postgresql://')):
        raise ValueError('configuracao_nuvem_incompleta: URL PostgreSQL obrigatória')
    try:
        from psycopg.conninfo import conninfo_to_dict
        url=urlsplit(dsn)
        if url.query or url.fragment: raise ValueError()
        params=conninfo_to_dict(dsn)
        if set(params)-{'host','port','user','password','dbname'}: raise ValueError()
        if not re.fullmatch(r'friedman_app(?:\.[a-z0-9]+)?',params.get('user','')): raise ValueError()
        if not re.fullmatch(r'[a-zA-Z0-9.-]+',params.get('host','')): raise ValueError()
        if not params.get('password') or not params.get('dbname'): raise ValueError()
        params.setdefault('port','5432')
        if not params['port'].isdigit() or not 1<=int(params['port'])<=65535: raise ValueError()
    except (ValueError,ImportError):
        raise ValueError('configuracao_nuvem_incompleta: use o papel limitado friedman_app no histórico')
    except Exception:
        raise ValueError('configuracao_nuvem_incompleta: URL PostgreSQL inválida') from None
    return HistoricoPostgres(params,certificado=certificado)
