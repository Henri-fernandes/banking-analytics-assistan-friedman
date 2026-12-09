"""Configuração privada e prova de conexão Langfuse, independente do restante da stack."""
from datetime import datetime,timedelta,timezone
import getpass
import json
import os
from pathlib import Path
import secrets
import sys
import time
import tempfile
from urllib.parse import urlsplit

ROOT=Path(__file__).resolve().parents[1]
CONFIG=ROOT/'.tools/segredos/langfuse.json'
CAMPOS={'LANGFUSE_BASE_URL','LANGFUSE_PUBLIC_KEY','LANGFUSE_SECRET_KEY'}


def validar_host(value):
    url=urlsplit(value)
    if (url.scheme!='https' or url.hostname not in ('cloud.langfuse.com','us.cloud.langfuse.com')
        or url.username or url.password or url.port not in (None,443) or url.path not in ('','/') or url.query or url.fragment):
        raise ValueError('config_langfuse_invalida: use o Base URL HTTPS mostrado pelo seu projeto')
    return value.rstrip('/')


def validar(config):
    if not isinstance(config,dict) or set(config)!=CAMPOS:
        raise ValueError('config_langfuse_invalida: campos de configuração inválidos')
    for key,value in config.items():
        if not isinstance(value,str) or not 8<=len(value)<=4096 or any(not 33<=ord(c)<=126 for c in value):
            raise ValueError('config_langfuse_invalida: valores inválidos')
    if not config['LANGFUSE_PUBLIC_KEY'].startswith('pk-lf-'):
        raise ValueError('config_langfuse_invalida: Public Key deve ser o valor pk-lf- do par de chaves, não o nome/ID do projeto')
    if not config['LANGFUSE_SECRET_KEY'].startswith('sk-lf-'):
        raise ValueError('config_langfuse_invalida: Secret Key deve ser o valor sk-lf- do mesmo par')
    return {**config,'LANGFUSE_BASE_URL':validar_host(config['LANGFUSE_BASE_URL'])}


def configurar(caminho=CONFIG,atualizar=False):
    path=Path(caminho)
    exists=path.exists()
    if exists and not atualizar: raise ValueError('ja_configurado: a configuração privada já existe; use --atualizar para corrigir')
    if not sys.stdin.isatty(): raise ValueError('terminal_interativo_obrigatorio: execute no terminal do VS Code para manter a entrada oculta')
    old={}
    if exists:
        try:
            old=json.loads(path.read_text(encoding='utf-8'))
            if not isinstance(old,dict) or set(old)!=CAMPOS: raise ValueError()
        except Exception: raise ValueError('config_langfuse_invalida: configuração anterior ilegível; não foi alterada') from None
    suffix=' (Enter mantém o atual)' if exists else ''
    host=validar_host(input('Base URL HTTPS mostrado pelo Langfuse'+suffix+': ').strip() or old.get('LANGFUSE_BASE_URL',''))
    config=validar({'LANGFUSE_BASE_URL':host,
        'LANGFUSE_PUBLIC_KEY':getpass.getpass('Public Key (entrada oculta)'+suffix+': ').strip() or old.get('LANGFUSE_PUBLIC_KEY',''),
        'LANGFUSE_SECRET_KEY':getpass.getpass('Secret Key (entrada oculta)'+suffix+': ').strip() or old.get('LANGFUSE_SECRET_KEY','')})
    path.parent.mkdir(parents=True,exist_ok=True)
    if exists:
        fd,temporary=tempfile.mkstemp(prefix='langfuse-',suffix='.tmp',dir=path.parent)
        try:
            with os.fdopen(fd,'w',encoding='utf-8') as stream:
                json.dump(config,stream,indent=2);stream.write('\n')
            os.replace(temporary,path)
        finally:
            Path(temporary).unlink(missing_ok=True)
        return
    with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'w',encoding='utf-8') as stream:
        json.dump(config,stream,indent=2)
        stream.write('\n')


def carregar(caminho=CONFIG):
    try: return validar(json.loads(Path(caminho).read_text(encoding='utf-8')))
    except Exception: raise ValueError('config_langfuse_invalida: execute configurar-langfuse no terminal') from None


def verificar(config,criar_cliente=None,espera=time.sleep):
    config=validar(config)
    if criar_cliente is None:
        try: from langfuse import Langfuse
        except ImportError: raise ValueError('langfuse_indisponivel: instale requirements-cloud.txt') from None
        criar_cliente=Langfuse
    client=None
    try:
        client=criar_cliente(public_key=config['LANGFUSE_PUBLIC_KEY'],secret_key=config['LANGFUSE_SECRET_KEY'],
            base_url=config['LANGFUSE_BASE_URL'],timeout=5,environment='verificacao-conexao')
        if not client.auth_check(): raise RuntimeError('Acesso não confirmado')
        trace_id=secrets.token_hex(16)
        now=datetime.now(timezone.utc)
        span=client.start_observation(name='friedman.verificacao-conexao',as_type='span',
            trace_context={'trace_id':trace_id},metadata={'sintetico':True,'objetivo':'verificar conexão; sem inferência LLM'})
        span.end();client.flush()
        # Flush não comprova visibilidade: ler pelo contrato atual Observations API v2.
        deadline=time.monotonic()+35
        confirmado=False
        for tentativa in range(7):
            remaining=deadline-time.monotonic()
            if remaining<=0: break
            result=client.api.observations.get_many(trace_id=trace_id,from_start_time=now-timedelta(minutes=1),
                to_start_time=now+timedelta(minutes=5),fields='core',limit=10,
                request_options={'timeout_in_seconds':min(5,remaining),'max_retries':0})
            if any(getattr(item,'trace_id',None)==trace_id for item in result.data):
                confirmado=True;break
            if tentativa<6: espera(min(5,max(0,deadline-time.monotonic())))
        return {'status':'confirmado' if confirmado else 'aguardando_ingestao','escopo':'conexao_langfuse',
                'trace_id':trace_id,'trace_url':client.get_trace_url(trace_id=trace_id),'gemini_chamado':False}
    except Exception:
        raise ValueError('langfuse_indisponivel: confira a região, as chaves e o acesso do projeto; nenhum detalhe privado foi exibido') from None
    finally:
        if client is not None:
            try: client.shutdown()
            except Exception: pass
