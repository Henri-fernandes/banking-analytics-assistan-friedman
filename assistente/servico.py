"""Transporte em processo para componentes, reutilizando os contratos HTTP existentes.

A identidade é recebida exclusivamente do backend autenticado, nunca do iframe.
Persistência é injetada: o adapter não presume que disco local seja durável na nuvem.
"""
import hashlib
import hmac
import base64
from io import BytesIO
import json
import secrets
import re
import threading
import time
from types import SimpleNamespace
from email.message import Message
from contextlib import contextmanager

from assistente.web import Handler,ERROS
from fontes.databricks import filial_valida

ROTAS={'/api/conversa','/api/conversas','/api/nova','/api/abrir','/api/mensagem','/api/preferencias'}


def sid_identidade(identidade,chave):
    if not isinstance(identidade,dict) or any(not isinstance(identidade.get(k),str) or
        not 1<=len(identidade[k])<=300 for k in ('iss','sub','workspace')):
        raise ValueError('acesso_negado: identidade autorizada obrigatória')
    escopo = [identidade[k] for k in ('iss','sub','workspace')]
    if 'filial' in identidade:
        if not filial_valida(identidade['filial']):
            raise ValueError('acesso_negado: filial inválida')
        escopo.append(identidade['filial'])
    raw=json.dumps(escopo).encode()
    return base64.urlsafe_b64encode(hmac.new(chave,raw,hashlib.sha256).digest()).decode().rstrip('=')


class _Transporte(Handler):
    def __init__(self,server,sid,path,body,csrf):
        self.server=server;self.path=path;self.headers=Message()
        self.headers['Host']='localhost:1';self.headers['Origin']='http://localhost:1'
        self.headers['Cookie']='credito_sid='+sid
        self.headers['X-CSRF-Token']=csrf
        self.headers['Content-Type']='application/json'
        raw=json.dumps(body,ensure_ascii=False).encode('utf-8') if body is not None else b''
        self.headers['Content-Length']=str(len(raw));self.rfile=BytesIO(raw)
        self.saida=None
    def _enviar(self,status,data,mime=None,cookie=None): self.saida=(status,data)


class ServicoConversa:
    def __init__(self,armazenamento,factory,chave,chave_anterior=None):
        if armazenamento is None or not isinstance(chave,bytes) or not re.fullmatch(rb'[A-Za-z0-9_-]{32,128}',chave):
            raise ValueError('configuracao_nuvem_incompleta: armazenamento e chave de sessão obrigatórios')
        if chave_anterior is not None and (not isinstance(chave_anterior,bytes)
                or not re.fullmatch(rb'[A-Za-z0-9_-]{32,128}',chave_anterior)
                or hmac.compare_digest(chave,chave_anterior)
                or not callable(getattr(armazenamento,'migrar',None))):
            raise ValueError('configuracao_nuvem_incompleta: chave anterior de sessão inválida')
        self.chave_anterior=chave_anterior
        self.chave=chave;self.factory=factory;self.store=armazenamento
        self.guard=threading.Lock();self.locks={}

    @contextmanager
    def _exclusivo(self,sid):
        with self.guard:
            entry=self.locks.setdefault(sid,{'lock':threading.RLock(),'usuarios':0})
            entry['usuarios']+=1
        try:
            with entry['lock']: yield
        finally:
            with self.guard:
                entry['usuarios']-=1
                if not entry['usuarios']: del self.locks[sid]

    def chamar(self,identidade,path,body=None,csrf=''):
        if not isinstance(identidade,dict) or any(not isinstance(identidade.get(k),str) or
            not 1<=len(identidade[k])<=300 for k in ('iss','sub','workspace')):
            raise ValueError('acesso_negado: identidade autorizada obrigatória')
        if path not in ROTAS: return 404,{'erro':'Operação não permitida.'}
        if not isinstance(csrf,str) or len(csrf)>100: return 400,{'erro':'Pedido inválido.'}
        sid=sid_identidade(identidade,self.chave)
        with self._exclusivo(sid):
            if self.chave_anterior is not None:
                try:self.store.migrar(sid_identidade(identidade,self.chave_anterior),sid)
                except ValueError:return 503,{'erro':ERROS['historico_migracao_indisponivel']}
            if body is None and path=='/api/conversa':
                try: state,conversas=self.store.restaurar(sid)
                except ValueError: return 503,{'erro':ERROS['historico_indisponivel']}
                return 200,{'csrf':state['csrf'],'mensagens':state['mensagens'],
                            'conversa_id':state['conversa_id'],'conversas':conversas}
            saved=self.store.carregar(sid)
            state=saved or {'csrf':secrets.token_urlsafe(32),'conversa_id':secrets.token_urlsafe(16),
                             'mensagens':[],'estado_agente':None}
            server=SimpleNamespace(sessions={sid:{**state,'conversa':None,'acesso':time.monotonic()}},
                archives={},requests={},preferences={},store=self.store,server_port=1,
                factory=lambda:self.factory(dict(identidade)))
            handler=_Transporte(server,sid,path,body,csrf)
            if body is None: handler.do_GET()
            else: handler.do_POST()
            return handler.saida or (500,{'erro':'Não foi possível processar o pedido.'})
