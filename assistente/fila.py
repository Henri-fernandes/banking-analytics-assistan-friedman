"""Fila local persistente, com lease e tarefas fixas sem ações financeiras."""
from contextlib import closing
import hashlib
import json
from pathlib import Path
import secrets
import sqlite3
import threading
import time

ROOT=Path(__file__).resolve().parents[1]
TAREFAS=('avaliar_fontes','reindexar_regras','limpar_memorias')


class FilaLocal:
    def __init__(self,path=ROOT/'.tools/jobs/fila.sqlite'):
        self.path=Path(path);self.path.parent.mkdir(parents=True,exist_ok=True)
        with closing(sqlite3.connect(self.path)) as c,c:
            c.execute('''CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY, tipo TEXT NOT NULL, payload TEXT NOT NULL,
                status TEXT NOT NULL, tentativas INTEGER NOT NULL, max_tentativas INTEGER NOT NULL,
                disponivel REAL NOT NULL, lease REAL, token TEXT, resultado TEXT, erro TEXT)''')

    def adicionar(self,tipo,payload,chave=None,max_tentativas=3):
        if tipo not in TAREFAS or not isinstance(payload,dict) or type(max_tentativas) is not int or not 1<=max_tentativas<=5:
            raise ValueError('job_invalido: tarefa, payload ou limite inválido')
        raw=json.dumps(payload,sort_keys=True,allow_nan=False)
        if len(raw)>8000: raise ValueError('job_invalido: payload excessivo')
        natural=tipo+'\n'+raw
        identity=natural if chave is None else str(chave)
        if not 1<=len(identity)<=8200: raise ValueError('job_invalido: chave inválida')
        id_=hashlib.sha256(identity.encode()).hexdigest()
        with closing(sqlite3.connect(self.path)) as c,c:
            c.execute('INSERT OR IGNORE INTO jobs VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                (id_,tipo,raw,'pendente',0,max_tentativas,time.time(),None,None,None,None))
            old=c.execute('SELECT tipo,payload,max_tentativas FROM jobs WHERE id=?',(id_,)).fetchone()
            if old!=(tipo,raw,max_tentativas): raise ValueError('job_conflitante: chave já usada com outra tarefa')
        return id_

    def reservar(self,lease=60):
        if type(lease) is not int or not 1<=lease<=3600: raise ValueError('job_invalido: lease inválida')
        now=time.time()
        with closing(sqlite3.connect(self.path)) as c,c:
            c.execute('BEGIN IMMEDIATE')
            c.execute("UPDATE jobs SET status='falhou',erro='lease_expirada',token=NULL WHERE status='executando' AND lease<=? AND tentativas>=max_tentativas",(now,))
            row=c.execute("SELECT id,tipo,payload FROM jobs WHERE tentativas<max_tentativas AND ((status='pendente' AND disponivel<=?) OR (status='executando' AND lease<=?)) ORDER BY disponivel,id LIMIT 1",(now,now)).fetchone()
            if row is None: return None
            token=secrets.token_hex(16)
            c.execute("UPDATE jobs SET status='executando',tentativas=tentativas+1,lease=?,token=? WHERE id=?",(now+lease,token,row[0]))
            return {'id':row[0],'tipo':row[1],'payload':json.loads(row[2]),'token':token}

    def concluir(self,job,resultado):
        raw=json.dumps(resultado,allow_nan=False)
        if len(raw)>100_000: raise ValueError('job_invalido: resultado excessivo')
        with closing(sqlite3.connect(self.path)) as c,c:
            cursor=c.execute("UPDATE jobs SET status='concluido',resultado=?,erro=NULL,token=NULL WHERE id=? AND token=? AND status='executando' AND lease>?",
                (raw,job['id'],job['token'],time.time()))
            return cursor.rowcount==1

    def obter(self,id_):
        with closing(sqlite3.connect(self.path)) as c:
            c.row_factory=sqlite3.Row
            row=c.execute('SELECT id,tipo,status,tentativas,resultado,erro FROM jobs WHERE id=?',(id_,)).fetchone()
            if row is None: return None
            result=dict(row)
            if result['resultado'] is not None: result['resultado']=json.loads(result['resultado'])
            return result

    def renovar(self,job,lease=60):
        with closing(sqlite3.connect(self.path)) as c,c:
            now=time.time()
            cursor=c.execute("UPDATE jobs SET lease=? WHERE id=? AND token=? AND status='executando' AND lease>?",
                             (now+lease,job['id'],job['token'],now))
            return cursor.rowcount==1

    def executar_um(self,handlers,lease=60):
        job=self.reservar(lease=lease)
        if job is None: return False
        stop=threading.Event()
        def heartbeat():
            while not stop.wait(lease/3):
                try:
                    if not self.renovar(job,lease): return
                except sqlite3.Error: return  # Reserva expira se a persistência estiver indisponível.
        thread=threading.Thread(target=heartbeat,daemon=True)
        thread.start()
        try:
            if job['tipo'] not in handlers: raise ValueError('handler indisponível')
            output=handlers[job['tipo']](job['payload'])
            if not self.concluir(job,output): raise ValueError('lease_perdida')
        except Exception as exc:
            # Não persistir exceção bruta, que pode conter documento ou segredo.
            with closing(sqlite3.connect(self.path)) as c,c:
                c.execute("UPDATE jobs SET status=CASE WHEN tentativas>=max_tentativas THEN 'falhou' ELSE 'pendente' END,disponivel=?+min(60,2*tentativas),erro=?,token=NULL WHERE id=? AND token=? AND lease>?",
                    (time.time(),type(exc).__name__[:50],job['id'],job['token'],time.time()))
        finally:
            stop.set();thread.join()
        return True


def handlers_locais():
    def avaliar(payload):
        if payload: raise ValueError('payload inválido')
        from avaliacoes.avaliar_fontes import avaliar
        result=avaliar()
        return {k:result[k] for k in ('casos','secoes_encontradas','secoes_esperadas','recall_secoes_top5')}
    def indexar(payload):
        if payload: raise ValueError('payload inválido')
        from fontes.semantica import BuscaSemantica
        search=BuscaSemantica(ROOT/'output/pdf/regras_credito_v1.pdf')
        return {'indice_sha256':search.chave,'trechos':len(search.documento.trechos)}
    def limpar(payload):
        if payload: raise ValueError('payload inválido')
        from assistente.historico import HistoricoLocal
        return HistoricoLocal(ROOT/'.tools/chat/conversas.sqlite').limpar_expirados()
    return {'avaliar_fontes':avaliar,'reindexar_regras':indexar,'limpar_memorias':limpar}
