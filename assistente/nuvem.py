"""Configuração exclusiva do servidor; ausência de serviço bloqueia modo cloud."""
from pathlib import Path
from urllib.parse import urlsplit

ROOT=Path(__file__).resolve().parents[1]
OBRIGATORIOS=('GEMINI_API_KEY','DATABASE_URL','QDRANT_URL','QDRANT_API_KEY',
              'LANGFUSE_PUBLIC_KEY','LANGFUSE_SECRET_KEY','LANGFUSE_BASE_URL','SESSION_SECRET')


def validar_configuracao(config):
    missing=[k for k in OBRIGATORIOS if not isinstance(config.get(k),str) or not config[k].strip()]
    if missing: raise ValueError('configuracao_nuvem_incompleta: '+', '.join(missing))
    if config.get('GEMINI_FREE_TIER_CONFIRMED') is not True or len(config['SESSION_SECRET'])<32:
        raise ValueError('configuracao_nuvem_incompleta: plano gratuito e segredo de sessão')
    for name in ('QDRANT_URL','LANGFUSE_BASE_URL'):
        url=urlsplit(config[name])
        host=url.hostname or ''
        allowed=host.endswith('.cloud.qdrant.io') if name=='QDRANT_URL' else host in ('cloud.langfuse.com','us.cloud.langfuse.com')
        if url.scheme!='https' or url.username or url.password or not allowed:
            raise ValueError('configuracao_nuvem_incompleta: endpoint '+name+' inválido')
    return dict(config)


def identidade_autorizada(user,policy):
    if not user.get('is_logged_in') or user.get('email_verified') is not True:
        raise ValueError('acesso_negado: entre com conta verificada')
    if not policy.get('emissor') or user.get('iss')!=policy['emissor']:
        raise ValueError('acesso_negado: emissor não autorizado')
    workspace=policy.get('usuarios',{}).get(user.get('email',''))
    if not isinstance(workspace,str) or not 1<=len(workspace)<=100 or not isinstance(user.get('sub'),str) or not user['sub']:
        raise ValueError('acesso_negado: usuário não autorizado')
    return {'iss':user['iss'],'sub':user['sub'],'workspace':workspace}


def criar_servico(config,embedding,reranker):
    config=validar_configuracao(config)
    from qdrant_client import QdrantClient
    from langfuse import Langfuse
    from assistente.postgres import historico_postgres
    from assistente.servico import ServicoConversa
    from assistente.telemetria_nuvem import ObservadorLangfuse
    from assistente.conversa import Conversa
    from assistente.gemini import Gemini
    from fontes.qdrant import IndiceQdrant
    from fontes.semantica import BuscaSemantica
    qdrant=QdrantClient(url=config['QDRANT_URL'],api_key=config['QDRANT_API_KEY'],timeout=10)
    qdrant.get_collections()  # Falha de serviço não muda silenciosamente para índice local.
    langfuse=Langfuse(public_key=config['LANGFUSE_PUBLIC_KEY'],secret_key=config['LANGFUSE_SECRET_KEY'],
                      base_url=config['LANGFUSE_BASE_URL'],timeout=5,environment='cloud-validation')
    if not langfuse.auth_check(): raise ValueError('servico_nuvem_indisponivel: Langfuse')
    store=historico_postgres(config['DATABASE_URL'],certificado=config.get('DATABASE_SSLROOTCERT',ROOT/'deploy/supabase-ca.crt'))
    observer=ObservadorLangfuse(langfuse)
    def factory(identity):
        search=BuscaSemantica(ROOT/'output/pdf/regras_credito_v1.pdf',backend=embedding,
                             indice=IndiceQdrant(qdrant),escopo=identity['workspace'],reranker=reranker)
        return Conversa(backend=Gemini(chave=config['GEMINI_API_KEY'],gratuito=True),
                        recuperador=search,metodo_busca='hibrida',observador=observer)
    return ServicoConversa(store,factory,config['SESSION_SECRET'].encode())
