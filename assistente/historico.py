"""Histórico da prévia local, separado por sessão e fora do pacote público."""
import hashlib
from contextlib import closing
import json
import re
from pathlib import Path
from assistente.memoria import PREFERENCIAS
import sqlite3
import time

RETENCAO=7*86400
ID_CONVERSA=r'[A-Za-z0-9_-]{22}'

def titulo_conversa(data):
    first=next((m['texto'] for m in data['mensagens'] if m.get('papel')=='usuario'),'Nova conversa')
    return ' '.join(first.split())[:100]

def validar(data):
    base={'mensagens','estado_agente'}
    if not isinstance(data,dict) or not base<=set(data) or set(data)-base-{'csrf','conversa_id'}:
        raise ValueError()
    if not isinstance(data['mensagens'],list) or len(data['mensagens'])>20: raise ValueError()
    if 'csrf' in data and (not isinstance(data['csrf'],str) or not re.fullmatch(r'[A-Za-z0-9_-]{43}',data['csrf'])): raise ValueError()
    if 'conversa_id' in data and (not isinstance(data['conversa_id'],str) or not re.fullmatch(ID_CONVERSA,data['conversa_id'])): raise ValueError()
    if any(not isinstance(m,dict) or m.get('papel') not in ('usuario','assistente') or not isinstance(m.get('texto'),str) for m in data['mensagens']): raise ValueError()
    return data

class HistoricoLocal:
    def __init__(self,path,conexao=None,inicializar=True):
        self.path=Path(path) if path is not None else None
        if self.path is None and conexao is None: raise ValueError('historico_indisponivel: conexão obrigatória')
        self._conectar=conexao or (lambda:sqlite3.connect(self.path))
        if not inicializar: return
        try:
            if self.path is not None: self.path.parent.mkdir(parents=True,exist_ok=True)
            with closing(self._conectar()) as conn,conn:
                conn.execute('CREATE TABLE IF NOT EXISTS sessoes (chave TEXT PRIMARY KEY, atualizado REAL NOT NULL, conteudo TEXT NOT NULL)')
                conn.execute('CREATE TABLE IF NOT EXISTS conversas (chave TEXT NOT NULL, id TEXT NOT NULL, atualizado REAL NOT NULL, titulo TEXT NOT NULL, conteudo TEXT NOT NULL, PRIMARY KEY(chave,id))')
                conn.execute('CREATE TABLE IF NOT EXISTS requisicoes (chave TEXT NOT NULL, conversa TEXT NOT NULL, id TEXT NOT NULL, assinatura TEXT NOT NULL, atualizado REAL NOT NULL, resposta TEXT NOT NULL, PRIMARY KEY(chave,conversa,id))')
                conn.execute('CREATE TABLE IF NOT EXISTS preferencias (chave TEXT NOT NULL, nome TEXT NOT NULL, valor TEXT NOT NULL, expira REAL NOT NULL, PRIMARY KEY(chave,nome))')
        except (sqlite3.Error,OSError):
            raise ValueError('historico_indisponivel: não foi possível abrir o histórico local') from None

    def _conexao(self,sid=None):
        return self._conectar()

    def carregar(self,sid):
        key=hashlib.sha256(sid.encode()).hexdigest()
        try:
            with closing(self._conexao(sid)) as conn,conn:
                conn.execute('DELETE FROM sessoes WHERE atualizado < ?',(time.time()-RETENCAO,))
                conn.execute('DELETE FROM conversas WHERE atualizado < ?',(time.time()-RETENCAO,))
                row=conn.execute('SELECT conteudo FROM sessoes WHERE chave=?',(key,)).fetchone()
            if row is None: return None
            if len(row[0])>2_000_000: raise ValueError()
            return validar(json.loads(row[0]))
        except (sqlite3.Error,OSError,ValueError,TypeError):
            raise ValueError('historico_indisponivel: não foi possível ler o histórico local') from None

    def salvar(self,sid,data,requisicao=None):
        try:
            raw=json.dumps(data,ensure_ascii=False,allow_nan=False)
            if len(raw)>2_000_000: raise ValueError()
            key=hashlib.sha256(sid.encode()).hexdigest()
            with closing(self._conexao(sid)) as conn,conn:
                conn.execute('DELETE FROM sessoes WHERE atualizado < ?',(time.time()-RETENCAO,))
                conn.execute('DELETE FROM conversas WHERE atualizado < ?',(time.time()-RETENCAO,))
                conn.execute('DELETE FROM requisicoes WHERE atualizado < ?',(time.time()-RETENCAO,))
                conn.execute('INSERT INTO sessoes VALUES (?,?,?) ON CONFLICT(chave) DO UPDATE SET atualizado=excluded.atualizado,conteudo=excluded.conteudo',
                             (key,time.time(),raw))
                if data.get('conversa_id') and data['mensagens']:
                    conn.execute('INSERT INTO conversas VALUES (?,?,?,?,?) ON CONFLICT(chave,id) DO UPDATE SET atualizado=excluded.atualizado,titulo=excluded.titulo,conteudo=excluded.conteudo',
                                 (key,data['conversa_id'],time.time(),titulo_conversa(data),raw))
                if requisicao is not None:
                    conn.execute('INSERT INTO requisicoes VALUES (?,?,?,?,?,?)',
                        (key,data['conversa_id'],requisicao['id'],requisicao['assinatura'],time.time(),
                         json.dumps(requisicao['resposta'],ensure_ascii=False,allow_nan=False)))
        except (sqlite3.Error,OSError,ValueError,TypeError):
            raise ValueError('historico_indisponivel: não foi possível salvar o histórico local') from None

    def resposta_requisicao(self,sid,conversa,request_id,digest):
        key=hashlib.sha256(sid.encode()).hexdigest()
        try:
            with closing(self._conexao(sid)) as conn:
                row=conn.execute('SELECT assinatura,resposta FROM requisicoes WHERE chave=? AND conversa=? AND id=? AND atualizado>=?',
                    (key,conversa,request_id,time.time()-RETENCAO)).fetchone()
            if row is None: return None
            if row[0]!=digest: raise ValueError('requisicao_conflitante: identificador já utilizado com outro conteúdo')
            if len(row[1])>2_000_000: raise json.JSONDecodeError('cache excessivo', '', 0)
            value=json.loads(row[1])
            if not isinstance(value,dict) or not {'mensagem','conversa_id'}<=set(value):
                raise json.JSONDecodeError('cache inválido','',0)
            return value
        except (sqlite3.Error,OSError,TypeError,json.JSONDecodeError):
            raise ValueError('historico_indisponivel: não foi possível recuperar a resposta') from None

    def listar(self,sid):
        key=hashlib.sha256(sid.encode()).hexdigest()
        try:
            with closing(self._conexao(sid)) as conn:
                rows=conn.execute('SELECT id,titulo,atualizado FROM conversas WHERE chave=? AND atualizado>=? ORDER BY atualizado DESC,id',
                                  (key,time.time()-RETENCAO)).fetchall()
            return [{'conversa_id':i,'titulo':t,'atualizado':u} for i,t,u in rows]
        except sqlite3.Error:
            raise ValueError('historico_indisponivel: não foi possível listar as conversas') from None

    def salvar_preferencia(self,sid,nome,valor):
        if not isinstance(nome,str) or nome not in PREFERENCIAS or (valor is not None and (not isinstance(valor,str) or valor not in PREFERENCIAS[nome])):
            raise ValueError('filtro_invalido: preferência não permitida')
        key=hashlib.sha256(sid.encode()).hexdigest()
        try:
            with closing(self._conexao(sid)) as conn,conn:
                if valor is None: conn.execute('DELETE FROM preferencias WHERE chave=? AND nome=?',(key,nome))
                else: conn.execute('INSERT INTO preferencias VALUES(?,?,?,?) ON CONFLICT(chave,nome) DO UPDATE SET valor=excluded.valor,expira=excluded.expira',
                    (key,nome,valor,time.time()+90*86400))
        except sqlite3.Error: raise ValueError('historico_indisponivel: não foi possível salvar preferência') from None

    def limpar_expirados(self,sid=None):
        removed={}
        try:
            with closing(self._conexao(sid)) as conn,conn:
                for table in ('sessoes','conversas','requisicoes'):
                    removed[table]=conn.execute(f'DELETE FROM {table} WHERE atualizado < ?',(time.time()-RETENCAO,)).rowcount
                removed['preferencias']=conn.execute('DELETE FROM preferencias WHERE expira < ?',(time.time(),)).rowcount
            return removed
        except sqlite3.Error: raise ValueError('historico_indisponivel: falha na limpeza') from None

    def preferencias(self,sid):
        key=hashlib.sha256(sid.encode()).hexdigest()
        try:
            with closing(self._conexao(sid)) as conn,conn:
                conn.execute('DELETE FROM preferencias WHERE expira < ?',(time.time(),))
                return dict(conn.execute('SELECT nome,valor FROM preferencias WHERE chave=?',(key,)))
        except sqlite3.Error: raise ValueError('historico_indisponivel: não foi possível recuperar preferências') from None

    def abrir(self,sid,conversation_id):
        key=hashlib.sha256(sid.encode()).hexdigest()
        try:
            with closing(self._conexao(sid)) as conn:
                row=conn.execute('SELECT conteudo FROM conversas WHERE chave=? AND id=? AND atualizado>=?',
                                 (key,conversation_id,time.time()-RETENCAO)).fetchone()
            if row is None: return None
            if len(row[0])>2_000_000: raise ValueError()
            return validar(json.loads(row[0]))
        except (sqlite3.Error,ValueError,TypeError):
            raise ValueError('historico_indisponivel: não foi possível abrir a conversa') from None
