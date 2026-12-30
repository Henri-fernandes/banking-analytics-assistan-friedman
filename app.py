"""Entrypoint Streamlit; o servidor HTTP local não é iniciado na nuvem."""
import hashlib
import json
import re
import subprocess
from base64 import b64encode
from pathlib import Path

import streamlit as st
from streamlit.components.v1 import declare_component

from assistente.componente import preparar_componente,versao_componente
from assistente.conversa_filial import PERFIS_DEMO
from assistente.nuvem import criar_servico,identidade_autorizada,identidade_perfil_demo,validar_configuracao


@st.cache_resource
def componente(versao,modo_filial=False,documental_filial=False):
    nome = 'friedman_filial' if modo_filial else 'friedman_conversa'
    if documental_filial:
        nome = 'friedman_filial_regras'
    return declare_component(nome,path=str(preparar_componente(
        modo_filial=modo_filial,documental_filial=documental_filial)))


@st.cache_resource
def modelo_embeddings():
    from fontes.embeddings import ModeloLocal
    return ModeloLocal()


@st.cache_resource
def modelo_rerank():
    from fontes.rerank import RerankerLocal
    return RerankerLocal()


@st.cache_resource(max_entries=1)
def servico(fingerprint,_config):
    def carregar_modelos():
        ranking = modelo_rerank() if _config.get('RERANK_ENABLED', False) else None
        return modelo_embeddings(),ranking
    return criar_servico(_config,carregar_modelos=carregar_modelos)


def renderizar(backend,identity,*,modo_filial=False,documental_filial=False):
    escopo = hashlib.sha256(json.dumps(identity,sort_keys=True).encode()).hexdigest()
    if st.session_state.get('friedman_escopo') != escopo:
        st.session_state.pop('friedman_resposta',None)
        st.session_state['friedman_escopo'] = escopo
    response=st.session_state.get('friedman_resposta')
    request=componente(versao_componente(),modo_filial,documental_filial)(
        resposta=response,perfis=PERFIS_DEMO if modo_filial else None,
        filial=identity.get('filial'),key=f'friedman_visual_{escopo}',default=None)
    if not isinstance(request,dict) or request.get('id')==(response or {}).get('id'): return
    if set(request)!={'id','path','body','csrf'} or not isinstance(request['id'],str) or not 16<=len(request['id'])<=64:
        st.error('Pedido do componente inválido.');return
    if modo_filial and request['path']=='/api/perfil':
        body=request['body']
        filial=body.get('filial') if isinstance(body,dict) and set(body)=={'filial'} else None
        if isinstance(filial,str) and filial in PERFIS_DEMO:
            conta={k:v for k,v in identity.items() if k!='filial'}
            st.session_state['friedman_perfil']=(conta,filial)
            if filial!=identity.get('filial'):
                st.rerun()
            status,data=200,{}
        else:
            status,data=400,{'erro':'Escolha uma das filiais da demonstração.'}
    elif backend is None:
        status,data=403,{'erro':'Escolha uma filial para começar.'}
    else:
        try: status,data=backend.chamar(identity,request['path'],request['body'],request['csrf'])
        except Exception: status,data=503,{'erro':'O serviço está indisponível. Tente novamente mais tarde.'}
    st.session_state['friedman_resposta']={'id':request['id'],'status':status,'data':data}
    st.rerun()


def configurar_pagina():
    st.set_page_config(page_title='Friedman',page_icon='💬',layout='wide')
    st.html(Path(__file__).resolve().parent/'assistente/static/streamlit.css')


def renderizar_login():
    mascote = Path(__file__).resolve().parent / 'assistente/static/assets/mascote/000.webp'
    imagem = b64encode(mascote.read_bytes()).decode('ascii')
    with st.container(key='friedman_login'):
        st.html(f"""
            <div class="friedman-login-intro">
                <img src="data:image/webp;base64,{imagem}" alt="" width="112" height="141">
                <h1>Friedman</h1>
                <p>Assistente de análise de crédito PF e PJ</p>
            </div>
        """)
        st.button('Entrar com Google', on_click=st.login, width='stretch')


def commit_implantado(raiz):
    if not (raiz / '.git').exists():
        return None
    try:
        resultado = subprocess.run(
            ['git', '-C', str(raiz), 'rev-parse', '--verify', 'HEAD'],
            capture_output=True, text=True, timeout=2, check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    commit = resultado.stdout.strip()
    return commit[:7] if re.fullmatch(r'[0-9a-f]{40}', commit) else None


def main():
    configurar_pagina()
    try: config=dict(st.secrets['friedman']);policy=dict(st.secrets['autorizacao'])
    except (KeyError,FileNotFoundError): st.error('A implantação ainda precisa ser configurada pelo responsável.');st.stop()
    if not st.user.is_logged_in:
        renderizar_login()
        st.stop()
    try:
        user=dict(st.user);user['is_logged_in']=st.user.is_logged_in
        validar_configuracao(config)
        modo_filial = config.get('DATABRICKS_FILIAL_MODE', False)
        identity=identidade_autorizada(user,policy)
        if modo_filial and identity['workspace'] != config['DATABRICKS_PILOT_WORKSPACE']:
            raise ValueError('acesso_negado: sessão fora do piloto por filial')
    except ValueError as exc: st.error(str(exc));st.stop()
    from fontes.embeddings import CACHE
    from fontes.rerank import CACHE as RERANK_CACHE
    usar_rerank = config.get('RERANK_ENABLED', False)
    falta_embedding = not (CACHE/'manifesto.json').exists()
    falta_rerank = usar_rerank and not (RERANK_CACHE/'manifesto.json').exists()
    usar_documentos = not modo_filial or config.get('DATABRICKS_FILIAL_RAG',False)
    if usar_documentos and (falta_embedding or falta_rerank):
        if not modo_filial:
            st.info('Os modelos desta implantação ainda precisam ser preparados pelo responsável.')
        if user.get('email') in policy.get('administradores',[]):
            if st.button('Preparar modelos públicos nesta implantação'):
                from fontes.embeddings import preparar_modelo
                from fontes.rerank import preparar_reranker
                with st.spinner('Preparando os modelos de revisão fixa…'):
                    if falta_embedding:
                        preparar_modelo()
                    if falta_rerank:
                        preparar_reranker()
                st.rerun()
        if not modo_filial:
            st.stop()
    with st.container(key='friedman_acesso', horizontal=True, vertical_alignment='center'):
        st.button('Sair',on_click=st.logout)
        commit = commit_implantado(Path(__file__).resolve().parent)
        st.caption(f'Commit {commit}' if commit else 'Versão não confirmada')
    if modo_filial:
        conta,filial=st.session_state.get('friedman_perfil',(None,None))
        if conta!=identity or filial not in PERFIS_DEMO:
            renderizar(None,identity,modo_filial=True,documental_filial=usar_documentos)
            st.stop()
        try:
            identity = identidade_perfil_demo(identity, filial, config['DATABRICKS_PILOT_WORKSPACE'])
        except ValueError as exc:
            st.error(str(exc))
            st.stop()
    fingerprint=hashlib.sha256(json.dumps(config,sort_keys=True).encode()).hexdigest()
    try: backend=servico(fingerprint,config)
    except Exception: st.error('Não foi possível validar os serviços da implantação. Confira a configuração no servidor.');st.stop()
    renderizar(backend,identity,modo_filial=modo_filial,documental_filial=modo_filial and usar_documentos)


if __name__=='__main__': main()
