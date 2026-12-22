"""Transporte REST do Gemini com uma nova tentativa apenas para HTTP 503."""
import getpass
import json
import logging
import os
from pathlib import Path
import socket
import math
import time
import urllib.error
import urllib.request
from assistente.limites import verificar_cota, erro_http

ROOT=Path(__file__).resolve().parents[1]
CONFIG=ROOT/'.env'
MODELO='gemini-3.5-flash-lite'
LOGGER=logging.getLogger(__name__)
SCHEMA_GRAFICO={'type':'OBJECT','properties':{
    'evidencia_id':{'type':'STRING'},
    'evidencia_ids':{'type':'ARRAY','items':{'type':'STRING'}},
    'tipo':{'type':'STRING','enum':['linhas','colunas']}}}
SCHEMA_RESPOSTA={'type':'OBJECT','properties':{
    'tipo':{'type':'STRING','enum':['resposta','esclarecimento','sem_evidencia','recusa']},
    'mensagem':{'type':'STRING'},'citacoes':{'type':'ARRAY','items':{'type':'STRING'}},
    'grafico':SCHEMA_GRAFICO,'graficos':{'type':'ARRAY','items':SCHEMA_GRAFICO}},
    'required':['tipo','mensagem','citacoes']}

def validar_chave(chave,minimo=1):
    # A chave é opaca: aceitar formatos novos sem assumir prefixo ou alfabeto antigo.
    # Limitar tamanho e recusar caracteres que não podem compor um cabeçalho HTTP.
    if not isinstance(chave,str) or not minimo<=len(chave)<=4096 or any(not 33<=ord(c)<=126 for c in chave):
        raise ValueError('credencial_invalida: formato de chave inválido')

def configurar(path=CONFIG):
    path=Path(path)
    if path.exists(): raise ValueError('configuracao_existente: edite o .env local; ele não será sobrescrito')
    key=getpass.getpass('Chave Gemini do projeto Free (entrada oculta): ').strip()
    validar_chave(key,minimo=20)
    # A conta Free foi informada pelo autor; isso não verifica faturamento na API.
    with path.open('x',encoding='utf-8') as stream:
        stream.write('GEMINI_API_KEY='+key+'\nGEMINI_FREE_TIER_CONFIRMED=1\n')

class SemRedirecionamento(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        raise ValueError('modelo_indisponivel: redirecionamento HTTP recusado')

class Gemini:
    def __init__(self,chave=None,gratuito=None,config=CONFIG,temperatura=0,max_saida=2048):
        if type(temperatura) not in (int,float) or not math.isfinite(temperatura) or not 0<=temperatura<=1 or type(max_saida) is not int or not 64<=max_saida<=2048:
            raise ValueError('configuracao_modelo_invalida: temperatura ou limite de saída inválido')
        self.parametros={'temperature':temperatura,'maxOutputTokens':max_saida}
        values={}
        if chave is None:
            try:
                for line in Path(config).read_text(encoding='utf-8-sig').splitlines():
                    if '=' in line and not line.lstrip().startswith('#'):
                        k,v=line.split('=',1);values[k.strip()]=v.strip()
            except FileNotFoundError: pass
            chave=os.environ.get('GEMINI_API_KEY') or values.get('GEMINI_API_KEY')
            if gratuito is None:
                gratuito=(os.environ.get('GEMINI_FREE_TIER_CONFIRMED') or values.get('GEMINI_FREE_TIER_CONFIRMED'))=='1'
        if not chave: raise ValueError('modelo_nao_configurado: execute python -m assistente configurar no seu terminal')
        validar_chave(chave)
        if not gratuito: raise ValueError('plano_nao_confirmado: use chave de projeto Free sem faturamento; consulte o README')
        self.chave=chave;self.uso={};self.modelo_efetivo=MODELO

    def gerar(self,contents,declaracoes,instrucao,timeout=20,finalizar=False):
        identificador=verificar_cota('gemini',self.chave)
        payload={'systemInstruction':{'parts':[{'text':instrucao}]},'contents':contents,
                 'tools':[{'functionDeclarations':declaracoes}],
                 'generationConfig':{**self.parametros,'responseMimeType':'application/json','responseSchema':SCHEMA_RESPOSTA}}
        if finalizar:
            payload['toolConfig']={'functionCallingConfig':{'mode':'NONE'}}
        data=json.dumps(payload,ensure_ascii=False,allow_nan=False).encode('utf-8')
        request=urllib.request.Request(f'https://generativelanguage.googleapis.com/v1beta/models/{MODELO}:generateContent',
                data=data,headers={'Content-Type':'application/json','x-goog-api-key':self.chave},method='POST')
        limite=min(20,max(0.1,timeout))
        inicio=time.monotonic()
        tentativas=1
        try:
            # urlopen mantém o contexto TLS padrão. O handler bloqueia envio da chave a outro host.
            opener=urllib.request.build_opener(SemRedirecionamento())
            try:
                with opener.open(request,timeout=limite) as response: raw=response.read(1_000_001)
            except urllib.error.HTTPError as exc:
                restante=limite-(time.monotonic()-inicio)
                if exc.code!=503 or restante<=0.75:
                    raise
                exc.close()
                time.sleep(0.5)
                restante=limite-(time.monotonic()-inicio)
                if restante<=0:
                    raise
                tentativas+=1
                with opener.open(request,timeout=restante) as response: raw=response.read(1_000_001)
        except urllib.error.HTTPError as exc:
            LOGGER.warning('gemini_falha http=%d tentativas=%d duracao_ms=%d',
                           exc.code,tentativas,int((time.monotonic()-inicio)*1000))
            status=erro_http(identificador,exc)
            exc.close()
            raise ValueError(status+': chamada interrompida') from None
        except (urllib.error.URLError,TimeoutError,socket.timeout,OSError) as exc:
            causa=exc.reason if isinstance(exc,urllib.error.URLError) else exc
            motivo='tempo_excedido' if isinstance(causa,TimeoutError) else 'falha_rede'
            LOGGER.warning('gemini_falha motivo=%s tentativas=%d duracao_ms=%d',
                           motivo,tentativas,int((time.monotonic()-inicio)*1000))
            raise ValueError('tempo_modelo_excedido: tempo excedido' if motivo=='tempo_excedido'
                             else 'falha_rede: erro de conexão') from None
        try:
            if len(raw)>1_000_000: raise ValueError('Resposta excessiva')
            result=json.loads(raw)
            candidate=result['candidates'][0]
            if candidate.get('finishReason')!='STOP': raise ValueError('Resposta não concluída')
            content=candidate['content']
            if content.get('role')!='model' or not isinstance(content.get('parts'),list) or not content['parts']:
                raise ValueError('Conteúdo ausente')
            if finalizar and any(isinstance(part,dict) and 'functionCall' in part for part in content['parts']):
                raise ValueError('Finalização não pode iniciar outra ferramenta')
            self.uso=result.get('usageMetadata',{})
            self.modelo_efetivo=result.get('modelVersion',MODELO)
            return content
        except (ValueError,KeyError,IndexError,TypeError,UnicodeError):
            raise ValueError('resposta_modelo_invalida: resposta ausente, incompleta ou fora do formato') from None
