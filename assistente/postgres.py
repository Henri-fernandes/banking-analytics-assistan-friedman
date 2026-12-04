"""Conexão PostgreSQL para o contrato do histórico, sem fallback para disco."""
import sqlite3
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


def historico_postgres(dsn):
    if not isinstance(dsn,str) or not dsn.startswith(('postgres://','postgresql://')):
        raise ValueError('configuracao_nuvem_incompleta: URL PostgreSQL obrigatória')
    def conectar():
        try:
            import psycopg
            return _Conexao(psycopg.connect(dsn,connect_timeout=5,sslmode='verify-full',sslrootcert='system',
                                           options='-c statement_timeout=10000 -c search_path=friedman'))
        except Exception: raise sqlite3.OperationalError('Não foi possível conectar ao armazenamento remoto') from None
    return HistoricoLocal(None,conexao=conectar)
