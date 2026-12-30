"""Prévia de chat em loopback, com histórico local e projeção pública das respostas."""
from http.cookies import SimpleCookie,CookieError
from http.server import BaseHTTPRequestHandler,HTTPServer
import json
import hashlib
import logging
from pathlib import Path
import re
import secrets
import socket
import time
from datetime import datetime,timezone
from urllib.parse import urlsplit

from assistente.conversa import Conversa
from assistente.historico import HistoricoLocal,RETENCAO,ID_CONVERSA,titulo_conversa
from assistente.proveniencia import fontes_publicas
from assistente.memoria import PREFERENCIAS
from fontes.previa import FILES

STATIC=Path(__file__).resolve().parent/'static'
HISTORICO=STATIC.parents[1]/'.tools/chat/conversas.sqlite'
ASSETS={'/':('chat.html','text/html; charset=utf-8'),'/chat.css':('chat.css','text/css; charset=utf-8'),
        '/chat.js':('chat.js','text/javascript; charset=utf-8'),'/formatacao.js':('formatacao.js','text/javascript; charset=utf-8'),
        '/graficos.js':('graficos.js','text/javascript; charset=utf-8'),
        '/interface.js':('interface.js','text/javascript; charset=utf-8'),
        '/ambiente.js':('ambiente.js','text/javascript; charset=utf-8')}
# Only the packaged visual assets are addressable; request paths never reach the filesystem.
for pattern,mime in [('mascote/*.webp','image/webp'),('formulas/*.svg','image/svg+xml'),('avatar.png','image/png')]:
    for asset in (STATIC/'assets').glob(pattern):
        name=asset.relative_to(STATIC).as_posix()
        ASSETS['/'+name]=(name,mime)
ERROS={
    'databricks_indisponivel':'A consulta ao Databricks está indisponível para esta sessão.',
    'acesso_filial_negado':'Sua conta só pode consultar os dados da própria filial.',
    'consulta_filial_nao_suportada':'Neste piloto, você pode perguntar “Quantos contratos há na minha filial?”.',
    'historico_migracao_indisponivel':'O histórico está temporariamente indisponível. O responsável precisa verificar sua atualização.',
    'modelo_nao_configurado':'A conexão com o assistente ainda não foi configurada neste computador.',
    'plano_nao_confirmado':'A configuração da conta gratuita precisa ser confirmada neste computador.',
    'cota_esgotada':'O limite de uso do modelo foi atingido. Aguarde antes de reenviar sua pergunta.',
    'tempo_modelo_excedido':'O modelo demorou para responder. Sua pergunta foi preservada.',
    'falha_rede':'A conexão com o modelo foi interrompida. Sua pergunta foi preservada.',
    'requisicao_modelo_invalida':'O modelo recusou a consulta. Tente reformular a pergunta.',
    'credencial_invalida':'Não foi possível autenticar a conexão com o assistente.',
    'acesso_modelo_negado':'O provedor recusou o acesso ao modelo. Sua pergunta ficou salva no campo.',
    'fonte_alterada':'Os arquivos da base mudaram. Inicie uma nova conversa.',
    'limite_sessao':'Esta conversa atingiu o limite de mensagens. Inicie uma nova conversa.',
    'limite_contexto':'A conversa ficou extensa. Inicie uma nova conversa com um recorte mais específico.',
    'resposta_nao_fundamentada':'Não consegui conferir a resposta com os dados disponíveis. Reformule a pergunta.',
    'modelo_indisponivel':'O modelo está temporariamente indisponível. Sua pergunta permanece no campo para tentar novamente.',
    'resposta_modelo_invalida':'O assistente não devolveu uma resposta completa no formato esperado. Sua pergunta permanece no campo para tentar novamente.',
    'limite_execucao':'Não consegui concluir a análise dentro do limite desta consulta. Tente uma pergunta mais específica.',
    'limite_tempo':'A consulta excedeu o prazo total. Sua pergunta foi preservada para tentar novamente.',
    'filtro_invalido':'Não consegui definir os filtros desta consulta. Sua pergunta permanece no campo para reformular.',
    'erro_interno':'Não foi possível concluir esta consulta.',
    'historico_indisponivel':'Não foi possível acessar o histórico salvo. Confira o armazenamento local antes de continuar.',
    'requisicao_conflitante':'Este identificador já foi usado para outra pergunta. Atualize a página antes de continuar.',
}

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass

    def _falha_consulta(self,status,code,execution=None):
        # Registrar somente metadados permitidos, sem pergunta, resposta, chave ou exceção.
        code=code if code in ERROS else 'erro_interno'
        entry={'evento':'falha_consulta','referencia':secrets.token_hex(8),'status':code,
               'instante':datetime.now(timezone.utc).isoformat()}
        if isinstance(execution,dict):
            for key in ('chamadas_modelo','ferramentas'):
                value=execution.get(key)
                if type(value) is int and 0<=value<=100: entry[key]=value
            if code=='acesso_modelo_negado':
                modelos=execution.get('modelos')
                if isinstance(modelos,list) and modelos and isinstance(modelos[-1],dict):
                    from assistente.groq import MODELO as reserva
                    modelo=modelos[-1].get('modelo')
                    if modelo==reserva:
                        entry['provedor']='groq'
                    elif isinstance(modelo,str) and modelo.startswith('gemini-'):
                        entry['provedor']='gemini'
            duration=execution.get('duracao_segundos')
            if type(duration) in (int,float) and 0<=duration<=3600: entry['duracao_segundos']=round(duration,3)
        logging.getLogger(__name__).warning(json.dumps(entry,ensure_ascii=False))
        self._enviar(status,{'erro':ERROS[code],'referencia':entry['referencia']})

    def setup(self):
        super().setup();self.connection.settimeout(10)

    def _permitido(self):
        port=self.server.server_port
        allowed={f'127.0.0.1:{port}',f'localhost:{port}'}
        return self.headers.get('Host') in allowed and self.headers.get('Sec-Fetch-Site')!='cross-site'

    def _enviar(self,status,body,mime='application/json; charset=utf-8',cookie=None):
        if not isinstance(body,bytes): body=json.dumps(body,ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        for key,value in {'Content-Type':mime,'Content-Length':str(len(body)),'Cache-Control':'no-store',
                          'X-Content-Type-Options':'nosniff','X-Frame-Options':'DENY',
                          'Content-Security-Policy':"default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"}.items():
            self.send_header(key,value)
        if cookie: self.send_header('Set-Cookie',f'credito_sid={cookie}; HttpOnly; SameSite=Strict; Path=/; Max-Age={RETENCAO}')
        self.end_headers();self.wfile.write(body)

    def _sessao(self,criar=False):
        now=time.monotonic()
        for key in list(self.server.sessions):
            if now-self.server.sessions[key]['acesso']>1800: del self.server.sessions[key]
        try:
            cookie=SimpleCookie(self.headers.get('Cookie',''))
            sid=cookie['credito_sid'].value if 'credito_sid' in cookie else None
        except CookieError: sid=None
        if sid is not None and not re.fullmatch(r'[A-Za-z0-9_-]{43}',sid): sid=None
        if sid in self.server.sessions:
            session=self.server.sessions[sid];session['acesso']=now
            return sid,session
        if len(self.server.sessions)>=16: return None,None
        if sid and self.server.store:
            saved=self.server.store.carregar(sid)
            if saved is not None:
                self.server.sessions[sid]={**saved,'conversa_id':saved.get('conversa_id') or secrets.token_urlsafe(16),
                                          'csrf':saved.get('csrf') or secrets.token_urlsafe(32),'conversa':None,'acesso':now}
                return sid,self.server.sessions[sid]
        if not criar: return None,None
        sid=secrets.token_urlsafe(32)
        self.server.sessions[sid]={'csrf':secrets.token_urlsafe(32),'conversa_id':secrets.token_urlsafe(16),
                                   'mensagens':[],'conversa':None,'estado_agente':None,'acesso':now}
        return sid,self.server.sessions[sid]

    def _salvar(self,sid,session,requisicao=None,arquivar=False):
        saved={k:session[k] for k in ('mensagens','estado_agente','csrf','conversa_id')}
        if self.server.store:
            self.server.store.salvar(sid,saved,requisicao=requisicao,arquivar=arquivar)
        elif session['mensagens'] and arquivar:
            self.server.archives.setdefault(sid,{})[session['conversa_id']]={**saved,'atualizado':time.time()}
            if requisicao is not None:
                self.server.requests[(sid,session['conversa_id'],requisicao['id'])]={**requisicao,'atualizado':time.time()}

    def _lista(self,sid):
        if self.server.store: return self.server.store.listar(sid)
        rows=[{'conversa_id':i,'titulo':titulo_conversa(s),'atualizado':s['atualizado']}
              for i,s in self.server.archives.get(sid,{}).items() if s['atualizado']>=time.time()-RETENCAO]
        return sorted(rows,key=lambda r:r['atualizado'],reverse=True)

    def _estado_publico(self,sid,session):
        return {'mensagens':session['mensagens'],'conversa_id':session['conversa_id'],'conversas':self._lista(sid)}

    def do_GET(self):
        if not self._permitido(): self._enviar(403,{'erro':'Endereço não permitido.'});return
        path=urlsplit(self.path).path
        if path in ('/api/conversa','/api/conversas','/api/preferencias'):
            try:
                sid,s=self._sessao(criar=True)
                if s is not None and self.server.store:
                    restored,rows=self.server.store.restaurar(sid)
                    if any(s.get(k)!=restored.get(k) for k in ('conversa_id','mensagens','estado_agente')):
                        s['conversa']=None
                    s.update(restored)
                    if path!='/api/preferencias':
                        self._enviar(200,{'csrf':s['csrf'],'mensagens':s['mensagens'],
                            'conversa_id':s['conversa_id'],'conversas':rows},cookie=sid)
                        return
                elif s is not None: self._salvar(sid,s)
            except ValueError:
                self._falha_consulta(503,'historico_indisponivel');return
            if s is None: self._enviar(503,{'erro':'Há muitas sessões locais abertas. Tente novamente mais tarde.'});return
            if path=='/api/preferencias':
                try: prefs=self.server.store.preferencias(sid) if self.server.store else self.server.preferences.get(sid,{})
                except ValueError: self._falha_consulta(503,'historico_indisponivel');return
                self._enviar(200,{'preferencias':prefs,'csrf':s['csrf']},cookie=sid);return
            try: state=self._estado_publico(sid,s)
            except ValueError: self._falha_consulta(503,'historico_indisponivel');return
            self._enviar(200,{'csrf':s['csrf'],**state},cookie=sid);return
        if path in ASSETS:
            name,mime=ASSETS[path]
            self._enviar(200,(STATIC/name).read_bytes(),mime);return
        if path in FILES:
            file,mime=FILES[path]
            try: body=file.read_bytes()
            except OSError: self._enviar(503,{'erro':'Material indisponível.'});return
            self._enviar(200,body,mime);return
        self._enviar(404,{'erro':'Página não encontrada.'})

    def do_POST(self):
        if not self._permitido(): self._enviar(403,{'erro':'Endereço não permitido.'});return
        path=urlsplit(self.path).path
        if path not in ('/api/mensagem','/api/nova','/api/abrir','/api/preferencias'): self._enviar(404,{'erro':'Página não encontrada.'});return
        origins={f'http://127.0.0.1:{self.server.server_port}',f'http://localhost:{self.server.server_port}'}
        try: sid,s=self._sessao()
        except ValueError: self._falha_consulta(503,'historico_indisponivel');return
        token=self.headers.get('X-CSRF-Token','')
        if s is None or self.headers.get('Origin') not in origins or not token.isascii() or not secrets.compare_digest(token,s['csrf']):
            self._enviar(403,{'erro':'A sessão expirou. Atualize a página para continuar.'});return
        try:
            size=int(self.headers.get('Content-Length','0'))
            if not 0<size<=12_000 or self.headers.get_content_type()!='application/json': raise ValueError()
            body=json.loads(self.rfile.read(size))
            if not isinstance(body,dict): raise ValueError()
            if path=='/api/nova':
                if body: raise ValueError()
            elif path=='/api/abrir':
                if set(body)!={'conversa_id'} or not isinstance(body['conversa_id'],str) or not re.fullmatch(ID_CONVERSA,body['conversa_id']): raise ValueError()
            elif path=='/api/preferencias':
                if set(body)!={'nome','valor'} or not isinstance(body['nome'],str) or body['nome'] not in PREFERENCIAS or (body['valor'] is not None and (not isinstance(body['valor'],str) or body['valor'] not in PREFERENCIAS[body['nome']])): raise ValueError()
            elif not {'mensagem'}<=set(body) or set(body)-{'mensagem','conversa_id','requisicao_id'} or not isinstance(body['mensagem'],str) or not 1<=len(body['mensagem'].strip())<=2000:
                raise ValueError()
            if path=='/api/mensagem' and 'conversa_id' in body and (not isinstance(body['conversa_id'],str) or not re.fullmatch(ID_CONVERSA,body['conversa_id'])):
                raise ValueError()
            if path=='/api/mensagem' and 'requisicao_id' in body and ('conversa_id' not in body or not isinstance(body['requisicao_id'],str) or not re.fullmatch(r'[A-Za-z0-9_-]{16,64}',body['requisicao_id'])):
                raise ValueError()
        except (ValueError,UnicodeError,OSError):
            self._enviar(400,{'erro':'Escreva uma mensagem de até 2.000 caracteres.'});return
        if path=='/api/preferencias':
            try:
                if self.server.store: self.server.store.salvar_preferencia(sid,body['nome'],body['valor'])
                else:
                    prefs=self.server.preferences.setdefault(sid,{})
                    if body['valor'] is None: prefs.pop(body['nome'],None)
                    else: prefs[body['nome']]=body['valor']
                self._enviar(200,{'status':'ok'},cookie=sid)
            except ValueError: self._falha_consulta(503,'historico_indisponivel')
            return
        if path=='/api/nova':
            cleared={**s,'conversa':None,'mensagens':[],'estado_agente':None,
                     'conversa_id':secrets.token_urlsafe(16) if s['mensagens'] else s['conversa_id']}
            try:
                self._salvar(sid,cleared);state=self._estado_publico(sid,cleared)
            except ValueError: self._falha_consulta(503,'historico_indisponivel');return
            s.update(cleared);self._enviar(200,state,cookie=sid);return
        if path=='/api/abrir':
            try:
                saved=self.server.store.abrir(sid,body['conversa_id']) if self.server.store else self.server.archives.get(sid,{}).get(body['conversa_id'])
                if saved is None:
                    self._enviar(404,{'erro':'Conversa não encontrada neste navegador.'});return
                restored={**s,'mensagens':saved['mensagens'],'estado_agente':saved['estado_agente'],
                          'conversa_id':body['conversa_id'],'conversa':None}
                self._salvar(sid,restored);state=self._estado_publico(sid,restored)
            except ValueError: self._falha_consulta(503,'historico_indisponivel');return
            s.update(restored);self._enviar(200,state,cookie=sid);return
        question=body['mensagem'].strip()
        if 'conversa_id' in body and body['conversa_id']!=s['conversa_id']:
            self._enviar(409,{'erro':'A conversa ativa mudou em outra aba. Reabra a conversa pelo histórico antes de enviar.'});return
        try:
            request_id=body.get('requisicao_id')
            digest=hashlib.sha256(json.dumps([s['conversa_id'],question],ensure_ascii=False).encode()).hexdigest()
            if request_id:
                if self.server.store:
                    cached=self.server.store.resposta_requisicao(sid,s['conversa_id'],request_id,digest)
                else:
                    now=time.time()
                    self.server.requests={k:v for k,v in self.server.requests.items() if v['atualizado']>=now-RETENCAO}
                    entry=self.server.requests.get((sid,s['conversa_id'],request_id))
                    if entry and entry['assinatura']!=digest: raise ValueError('requisicao_conflitante: conteúdo diferente')
                    cached=entry['resposta'] if entry else None
                if cached is not None:
                    self._enviar(200,{**cached,'conversas':self._lista(sid)},cookie=sid);return
            if s['conversa'] is None:
                conversation=self.server.factory()
                if s['estado_agente'] is not None: conversation.restaurar_estado(s['estado_agente'])
                s['conversa']=conversation
            if hasattr(s['conversa'],'definir_preferencias'):
                prefs=self.server.store.preferencias(sid) if self.server.store else self.server.preferences.get(sid,{})
                s['conversa'].definir_preferencias(prefs)
            result=s['conversa'].perguntar(question)
            if result['status']!='ok':
                code=result['status'];status={'cota_esgotada':429,'acesso_filial_negado':403}.get(code,422)
                self._falha_consulta(status,code,result.get('execucao'));return
            answer=result['resposta']
            # Projeção explícita: nunca enviar evidências, SQL ou rastros ao navegador.
            message=re.sub(r'\[T\d+E\d+\]','',answer['mensagem']).strip()
            graph={key:result[key] for key in ('grafico','graficos') if key in result}
            sources=fontes_publicas(result.get('evidencias',{}))
            updated={**s,'mensagens':s['mensagens']+[{'papel':'usuario','texto':question},{'papel':'assistente','texto':message,'fontes':sources,**graph}],
                     'estado_agente':s['conversa'].exportar_estado()}
            public={'mensagem':message,'tipo':answer['tipo'],'conversa_id':s['conversa_id'],'fontes':sources,**graph}
            request={'id':request_id,'assinatura':digest,'resposta':public} if request_id else None
            self._salvar(sid,updated,requisicao=request,arquivar=True)
            s.update(updated)
            self._enviar(200,{**public,'conversas':self._lista(sid)},cookie=sid)
        except ValueError as exc:
            if str(exc).startswith('historico_indisponivel:'): s['conversa']=None
            code=str(exc).split(':')[0]
            self._falha_consulta(409 if code=='requisicao_conflitante' else 503,code)
        except Exception:
            self._falha_consulta(500,'erro_interno')

class Servidor(HTTPServer):
    # Prévia local: uma requisição por vez mantém cada conexão SQLite na mesma thread.
    # Atendimento concorrente exige outra gestão de conexões e avaliação antes do deploy.
    allow_reuse_address=False
    allow_reuse_port=False
    def server_bind(self):
        if hasattr(socket,'SO_EXCLUSIVEADDRUSE'): self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        super().server_bind()

def criar_servidor(porta=8501,factory=Conversa,armazenamento=None):
    store=HistoricoLocal(armazenamento) if armazenamento else None
    server=Servidor(('127.0.0.1',porta),Handler)
    server.sessions={};server.archives={};server.requests={};server.preferences={};server.factory=factory
    server.store=store
    return server

def servir(porta=8501,metodo_busca='textual',qdrant_local=False,rerank=False):
    if type(porta) is not int or not 1<=porta<=65535: raise ValueError('Porta inválida.')
    with criar_servidor(porta,factory=lambda:Conversa(metodo_busca=metodo_busca,qdrant_local=qdrant_local,rerank=rerank),armazenamento=HISTORICO) as server:
        print(f'Conversa em http://127.0.0.1:{porta}/',flush=True)
        try: server.serve_forever()
        except KeyboardInterrupt: pass
