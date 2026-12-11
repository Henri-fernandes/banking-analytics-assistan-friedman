"""Índice pgvector com publicação administrativa e consulta limitada por workspace."""
from contextlib import contextmanager
import hashlib
import json
import math
from pathlib import Path
import re

from fontes.conexao_postgres import certificado_tls,parametros_postgres
from fontes.embeddings import normalizar_vetor

CA=Path(__file__).resolve().parents[1]/'deploy/supabase-ca.crt'
DIMENSAO=384


class _ErroIndice(ValueError):
    pass


def vetor_valido(value):
    if not isinstance(value,(list,tuple)) or len(value)!=DIMENSAO or any(type(v) not in (int,float) for v in value):
        raise ValueError('vetor_invalido: esperado vetor numérico de 384 dimensões')
    return normalizar_vetor(value,DIMENSAO)


class IndicePgvector:
    provedor='pgvector'

    def __init__(self,dsn,escopo,certificado=CA,modo='consulta',conectar=None):
        if modo not in ('consulta','indexacao'): raise ValueError('indice_invalido: modo desconhecido')
        if not isinstance(escopo,str) or not 1<=len(escopo)<=100 or any(ord(c)<32 for c in escopo):
            raise ValueError('indice_invalido: escopo obrigatório')
        self.papel='friedman_app' if modo=='consulta' else 'friedman_indexador'
        self.parametros=parametros_postgres(dsn,self.papel)
        self.certificado=certificado_tls(certificado)
        self.escopo=escopo;self.modo=modo;self._conectar=conectar;self._manifestos={}

    def _validar(self,indice,escopo):
        if escopo!=self.escopo: raise ValueError('indice_invalido: escopo não corresponde ao workspace autorizado')
        if not isinstance(indice,str) or not re.fullmatch('[0-9a-f]{64}',indice):
            raise ValueError('indice_invalido: versão SHA-256 obrigatória')

    @contextmanager
    def _conexao(self):
        try:
            connect=self._conectar
            if connect is None:
                from psycopg import connect
            with connect(**self.parametros,sslmode='verify-full',sslrootcert=self.certificado,
                         connect_timeout=8,prepare_threshold=None,application_name='friedman-pgvector') as conn:
                if self.modo=='consulta':
                    conn.execute('SET TRANSACTION READ ONLY')
                    conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
                conn.execute("SET LOCAL statement_timeout = '10s'")
                if conn.execute('SELECT current_user').fetchone()!=(self.papel,):
                    raise _ErroIndice('indice_indisponivel: papel efetivo divergente')
                conn.execute("SELECT set_config('friedman.workspace',%s,true)",(self.escopo,))
                yield conn
        except _ErroIndice:
            raise
        except Exception:
            raise ValueError('indice_indisponivel: falha no índice remoto; nenhuma fonte alternativa foi usada') from None

    def verificar(self):
        with self._conexao() as conn:
            conn.execute('SELECT 1 FROM friedman_busca.vetores LIMIT 0')

    def _lock(self,conn,indice,escopo):
        key=int.from_bytes(hashlib.blake2b(json.dumps([escopo,indice]).encode(),digest_size=8).digest(),signed=True)
        conn.execute('SELECT pg_advisory_xact_lock(%s)',(key,))

    def sincronizar(self,trechos,vetores,indice,escopo):
        self._validar(indice,escopo)
        if not isinstance(trechos,(list,tuple)) or not 1<=len(trechos)<=1000 or not isinstance(vetores,(list,tuple)) or len(trechos)!=len(vetores):
            raise ValueError('indice_invalido: quantidade de trechos/vetores inválida')
        ids=[t.get('id') if isinstance(t,dict) else None for t in trechos]
        if any(not isinstance(i,str) or not 1<=len(i)<=200 for i in ids) or len(set(ids))!=len(ids):
            raise ValueError('indice_invalido: IDs de trecho ausentes ou duplicados')
        vectors=[vetor_valido(v) for v in vetores]
        expected=list(enumerate(ids))
        self._manifestos.pop(indice,None)
        with self._conexao() as conn:
            if self.modo=='indexacao':
                self._lock(conn,indice,escopo)
                conn.execute('DELETE FROM friedman_busca.vetores WHERE workspace=%s AND indice=%s',(escopo,indice))
                with conn.cursor() as cur:
                    cur.executemany('INSERT INTO friedman_busca.vetores(workspace,indice,ordem,trecho_id,embedding) VALUES(%s,%s,%s,%s,%s::extensions.vector)',
                        [(escopo,indice,i,id_,json.dumps(v,allow_nan=False)) for (i,id_),v in zip(expected,vectors)])
            actual=conn.execute('SELECT ordem,trecho_id FROM friedman_busca.vetores WHERE workspace=%s AND indice=%s ORDER BY ordem',
                                (escopo,indice)).fetchall()
            if actual!=expected:
                raise _ErroIndice('indice_incompativel: publique a versão completa das fontes antes de consultar')
        self._manifestos[indice]=dict(expected)

    def buscar(self,vetor,indice,escopo,limite):
        self._validar(indice,escopo)
        if type(limite) is not int or not 1<=limite<=5: raise ValueError('indice_invalido: limite de 1 a 5')
        vector=vetor_valido(vetor)
        known=self._manifestos.get(indice)
        if known is None: raise ValueError('indice_nao_validado: confira a versão antes de consultar')
        with self._conexao() as conn:
            actual=conn.execute('SELECT ordem,trecho_id FROM friedman_busca.vetores WHERE workspace=%s AND indice=%s ORDER BY ordem',
                                (escopo,indice)).fetchall()
            if actual!=sorted(known.items()):
                raise _ErroIndice('indice_incompativel: versão incompleta ou alterada desde a validação')
            rows=conn.execute('SELECT ordem,trecho_id,1-(embedding OPERATOR(extensions.<=>) %s::extensions.vector) AS score '
                'FROM friedman_busca.vetores WHERE workspace=%s AND indice=%s ORDER BY score DESC,ordem LIMIT %s',
                (json.dumps(vector,allow_nan=False),escopo,indice,limite)).fetchall()
        result=[];seen=set()
        if len(rows)!=min(limite,len(known)): raise ValueError('indice_invalido: resultado ausente ou incompleto')
        for ordem,id_,score in rows:
            if (type(ordem) is not int or ordem in seen or known.get(ordem)!=id_ or
                type(score) not in (int,float) or not math.isfinite(score) or not -1.00001<=score<=1.00001):
                raise ValueError('indice_invalido: resultado não corresponde à versão validada')
            seen.add(ordem);result.append((ordem,max(-1.,min(1.,float(score)))))
        return result

    def remover(self,indice,escopo):
        self._validar(indice,escopo)
        if self.modo!='indexacao': raise ValueError('acesso_negado: consulta não remove ou publica índices')
        with self._conexao() as conn:
            self._lock(conn,indice,escopo)
            count=conn.execute('DELETE FROM friedman_busca.vetores WHERE workspace=%s AND indice=%s',(escopo,indice)).rowcount
        self._manifestos.pop(indice,None)
        return count
