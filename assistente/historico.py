"""Histórico da prévia local, separado por sessão e fora do pacote público."""
import hashlib
from contextlib import closing
import json
import re
from pathlib import Path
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
    def __init__(self,path):
        self.path=Path(path)
        try:
            self.path.parent.mkdir(parents=True,exist_ok=True)
            with closing(sqlite3.connect(self.path)) as conn,conn:
                conn.execute('CREATE TABLE IF NOT EXISTS sessoes (chave TEXT PRIMARY KEY, atualizado REAL NOT NULL, conteudo TEXT NOT NULL)')
                conn.execute('CREATE TABLE IF NOT EXISTS conversas (chave TEXT NOT NULL, id TEXT NOT NULL, atualizado REAL NOT NULL, titulo TEXT NOT NULL, conteudo TEXT NOT NULL, PRIMARY KEY(chave,id))')
        except (sqlite3.Error,OSError):
            raise ValueError('historico_indisponivel: não foi possível abrir o histórico local') from None

    def carregar(self,sid):
        key=hashlib.sha256(sid.encode()).hexdigest()
        try:
            with closing(sqlite3.connect(self.path)) as conn,conn:
                conn.execute('DELETE FROM sessoes WHERE atualizado < ?',(time.time()-RETENCAO,))
                conn.execute('DELETE FROM conversas WHERE atualizado < ?',(time.time()-RETENCAO,))
                row=conn.execute('SELECT conteudo FROM sessoes WHERE chave=?',(key,)).fetchone()
            if row is None: return None
            if len(row[0])>2_000_000: raise ValueError()
            return validar(json.loads(row[0]))
        except (sqlite3.Error,OSError,ValueError,TypeError):
            raise ValueError('historico_indisponivel: não foi possível ler o histórico local') from None

    def salvar(self,sid,data):
        try:
            raw=json.dumps(data,ensure_ascii=False,allow_nan=False)
            if len(raw)>2_000_000: raise ValueError()
            key=hashlib.sha256(sid.encode()).hexdigest()
            with closing(sqlite3.connect(self.path)) as conn,conn:
                conn.execute('DELETE FROM sessoes WHERE atualizado < ?',(time.time()-RETENCAO,))
                conn.execute('DELETE FROM conversas WHERE atualizado < ?',(time.time()-RETENCAO,))
                conn.execute('INSERT INTO sessoes VALUES (?,?,?) ON CONFLICT(chave) DO UPDATE SET atualizado=excluded.atualizado,conteudo=excluded.conteudo',
                             (key,time.time(),raw))
                if data.get('conversa_id') and data['mensagens']:
                    conn.execute('INSERT INTO conversas VALUES (?,?,?,?,?) ON CONFLICT(chave,id) DO UPDATE SET atualizado=excluded.atualizado,titulo=excluded.titulo,conteudo=excluded.conteudo',
                                 (key,data['conversa_id'],time.time(),titulo_conversa(data),raw))
        except (sqlite3.Error,OSError,ValueError,TypeError):
            raise ValueError('historico_indisponivel: não foi possível salvar o histórico local') from None

    def listar(self,sid):
        key=hashlib.sha256(sid.encode()).hexdigest()
        try:
            with closing(sqlite3.connect(self.path)) as conn:
                rows=conn.execute('SELECT id,titulo,atualizado FROM conversas WHERE chave=? AND atualizado>=? ORDER BY atualizado DESC,id',
                                  (key,time.time()-RETENCAO)).fetchall()
            return [{'conversa_id':i,'titulo':t,'atualizado':u} for i,t,u in rows]
        except sqlite3.Error:
            raise ValueError('historico_indisponivel: não foi possível listar as conversas') from None

    def abrir(self,sid,conversation_id):
        key=hashlib.sha256(sid.encode()).hexdigest()
        try:
            with closing(sqlite3.connect(self.path)) as conn:
                row=conn.execute('SELECT conteudo FROM conversas WHERE chave=? AND id=? AND atualizado>=?',
                                 (key,conversation_id,time.time()-RETENCAO)).fetchone()
            if row is None: return None
            if len(row[0])>2_000_000: raise ValueError()
            return validar(json.loads(row[0]))
        except (sqlite3.Error,ValueError,TypeError):
            raise ValueError('historico_indisponivel: não foi possível abrir a conversa') from None
