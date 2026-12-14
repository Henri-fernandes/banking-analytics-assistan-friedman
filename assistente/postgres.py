"""Conexão PostgreSQL para o contrato do histórico, sem fallback para disco."""
import hashlib
import sqlite3
from assistente.historico import HistoricoLocal
from fontes.conexao_postgres import certificado_tls,parametros_postgres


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



class HistoricoPostgres(HistoricoLocal):
    def __init__(self,parametros,certificado=None):
        self.parametros=dict(parametros);self.certificado=certificado_tls(certificado)
        super().__init__(None,conexao=self._conexao,inicializar=False)

    def _bloquear_sessao(self,conn,key):
        lock=int.from_bytes(hashlib.sha256(('friedman:sessao:'+key).encode()).digest()[:8],'big',signed=True)
        conn.execute('SELECT pg_advisory_xact_lock(?)',(lock,))

    def _definir_identidade(self,conn,key):
        conn.execute("SELECT set_config('friedman.chave',?,true)",(key,))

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
    return HistoricoPostgres(parametros_postgres(dsn),certificado=certificado)
