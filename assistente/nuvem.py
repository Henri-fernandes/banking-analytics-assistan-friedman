"""Configuração exclusiva do servidor; ausência de serviço bloqueia modo cloud."""
from pathlib import Path
import re
from urllib.parse import urlsplit

from fontes.databricks import ContratosDatabricks, validar_databricks
from assistente.conversa_filial import PERFIS_DEMO, ConversaFilial

ROOT=Path(__file__).resolve().parents[1]
OBRIGATORIOS=('GEMINI_API_KEY','DATABASE_URL',
              'LANGFUSE_PUBLIC_KEY','LANGFUSE_SECRET_KEY','LANGFUSE_BASE_URL','SESSION_SECRET')


def validar_configuracao(config):
    validar_databricks(config)
    if 'GROQ_API_KEY' in config and (not isinstance(config['GROQ_API_KEY'],str)
            or not re.fullmatch(r'gsk_[A-Za-z0-9_-]{20,256}',config['GROQ_API_KEY'])):
        raise ValueError('configuracao_nuvem_incompleta: GROQ_API_KEY inválida')
    for flag in ('RERANK_ENABLED','DATABRICKS_FILIAL_RAG','QDRANT_COMPARACAO_EM_MEMORIA'):
        if type(config.get(flag, False)) is not bool:
            raise ValueError(f'configuracao_nuvem_incompleta: {flag} deve ser booleano')
    provider=config.get('VECTOR_BACKEND','qdrant')
    if provider not in ('qdrant','pgvector'):
        raise ValueError('configuracao_nuvem_incompleta: provedor vetorial desconhecido')
    if config.get('QDRANT_COMPARACAO_EM_MEMORIA', False) and provider!='pgvector':
        raise ValueError('configuracao_nuvem_incompleta: a comparação Qdrant exige pgvector')
    required=OBRIGATORIOS+(('QDRANT_URL','QDRANT_API_KEY') if provider=='qdrant' else ())
    missing=[k for k in required if not isinstance(config.get(k),str) or not config[k].strip()]
    if missing: raise ValueError('configuracao_nuvem_incompleta: '+', '.join(missing))
    if (config.get('GEMINI_FREE_TIER_CONFIRMED') is not True
            or not re.fullmatch(r'[A-Za-z0-9_-]{32,128}',config['SESSION_SECRET'])):
        raise ValueError('configuracao_nuvem_incompleta: plano gratuito e segredo de sessão')
    if 'SESSION_SECRET_PREVIOUS' in config:
        old=config['SESSION_SECRET_PREVIOUS']
        if (not isinstance(old,str) or not re.fullmatch(r'[A-Za-z0-9_-]{32,128}',old)
                or old==config['SESSION_SECRET']):
            raise ValueError('configuracao_nuvem_incompleta: chave anterior de sessão inválida')
    for name in (('QDRANT_URL',) if provider=='qdrant' else ())+('LANGFUSE_BASE_URL',):
        url=urlsplit(config[name])
        host=url.hostname or ''
        allowed=host.endswith('.cloud.qdrant.io') if name=='QDRANT_URL' else host in ('cloud.langfuse.com','us.cloud.langfuse.com')
        if url.scheme!='https' or url.username or url.password or not allowed:
            raise ValueError('configuracao_nuvem_incompleta: endpoint '+name+' inválido')
    return {**config,'VECTOR_BACKEND':provider}


def identidade_autorizada(user,policy):
    if not user.get('is_logged_in') or user.get('email_verified') is not True:
        raise ValueError('acesso_negado: entre com conta verificada')
    if not policy.get('emissor') or user.get('iss')!=policy['emissor']:
        raise ValueError('acesso_negado: emissor não autorizado')
    workspace=policy.get('usuarios',{}).get(user.get('email',''))
    if not isinstance(workspace,str) or not 1<=len(workspace)<=100 or not isinstance(user.get('sub'),str) or not user['sub']:
        raise ValueError('acesso_negado: usuário não autorizado')
    return {'iss':user['iss'],'sub':user['sub'],'workspace':workspace}


def identidade_perfil_demo(identidade, filial, workspace_piloto):
    if (identidade['workspace'] != workspace_piloto or not isinstance(filial, str)
            or filial not in PERFIS_DEMO):
        raise ValueError('acesso_negado: selecione um perfil de filial da demonstração')
    return {**identidade, 'filial': filial}


def criar_servico(config,embedding=None,reranker=None,*,carregar_modelos=None):
    config=validar_configuracao(config)
    from langfuse import Langfuse
    from assistente.postgres import historico_postgres
    from assistente.servico import ServicoConversa
    from assistente.telemetria_nuvem import ObservadorLangfuse
    from assistente.conversa import Conversa
    from assistente.gemini import Gemini
    from fontes.semantica import BuscaSemantica
    ca=config.get('DATABASE_SSLROOTCERT',ROOT/'deploy/supabase-ca.crt')
    if config['VECTOR_BACKEND']=='qdrant':
        from qdrant_client import QdrantClient
        from fontes.qdrant import IndiceQdrant
        qdrant=QdrantClient(url=config['QDRANT_URL'],api_key=config['QDRANT_API_KEY'],timeout=10)
        qdrant.get_collections()
        def indice(identity): return IndiceQdrant(qdrant)
    else:
        from fontes.pgvector import IndicePgvector
        IndicePgvector(config['DATABASE_URL'],escopo='__verificacao__',certificado=ca).verificar()
        def indice(identity):
            return IndicePgvector(config['DATABASE_URL'],escopo=identity['workspace'],certificado=ca)
    langfuse=Langfuse(public_key=config['LANGFUSE_PUBLIC_KEY'],secret_key=config['LANGFUSE_SECRET_KEY'],
                      base_url=config['LANGFUSE_BASE_URL'],timeout=5,environment='cloud-validation')
    if not langfuse.auth_check(): raise ValueError('servico_nuvem_indisponivel: Langfuse')
    store=historico_postgres(config['DATABASE_URL'],certificado=ca)
    observer=ObservadorLangfuse(langfuse)
    modo_filial = config.get('DATABRICKS_FILIAL_MODE', False)
    gold = ContratosDatabricks(config) if 'DATABRICKS_HOST' in config and not modo_filial else None
    def documental(identity, somente_regras=False):
        modelo,ranking=carregar_modelos() if carregar_modelos else (embedding,reranker)
        indice_principal=indice(identity)
        if config.get('QDRANT_COMPARACAO_EM_MEMORIA',False):
            from qdrant_client import QdrantClient
            from fontes.qdrant import IndiceComComparacaoQdrant, IndiceQdrant
            indice_principal=IndiceComComparacaoQdrant(indice_principal,IndiceQdrant(QdrantClient(':memory:')))
        search=BuscaSemantica(ROOT/'output/pdf/regras_credito_v1.pdf',backend=modelo,
                             indice=indice_principal,escopo=identity['workspace'],reranker=ranking)
        argumentos={'chave':config['GEMINI_API_KEY'],'gratuito':True}
        if 'GROQ_API_KEY' in config:
            from assistente.groq import GeminiComReserva
            backend=GeminiComReserva(config['GROQ_API_KEY'],**argumentos)
        else:
            backend=Gemini(**argumentos)
        opcoes={'planilha':None} if somente_regras else {}
        return Conversa(backend=backend,
                        recuperador=search,metodo_busca='hibrida',observador=observer,
                        contratos_gold=gold if identity['workspace']==config.get('DATABRICKS_PILOT_WORKSPACE') else None,
                        **opcoes)
    def factory(identity):
        if modo_filial:
            perfil = identidade_perfil_demo(identity, identity.get('filial'), config['DATABRICKS_PILOT_WORKSPACE'])
            criar_regras = (lambda:documental(perfil,somente_regras=True)) if config.get('DATABRICKS_FILIAL_RAG',False) else None
            return ConversaFilial(ContratosDatabricks(config, filial=perfil['filial']),
                                  observador=observer,criar_documental=criar_regras)
        return documental(identity)
    old=config.get('SESSION_SECRET_PREVIOUS')
    return ServicoConversa(store,factory,config['SESSION_SECRET'].encode(),
                           chave_anterior=old.encode() if old is not None else None)
