"""Publicação explícita do PDF fictício atual no índice remoto versionado."""
from assistente.configuracao_postgres import ROOT,carregar
from assistente.preparacao_pgvector import INDEXADOR
from assistente.preparacao_postgres import url_runtime
from fontes.pgvector import IndicePgvector
from fontes.semantica import BuscaSemantica


def publicar(workspace,certificado=None,backend=None,caminho=INDEXADOR):
    if not isinstance(workspace,str) or not 1<=len(workspace)<=100:
        raise ValueError('indice_invalido: informe --workspace autorizado')
    try: config=carregar(caminho)
    except ValueError:
        raise ValueError('indice_indisponivel: execute preparar-pgvector antes de publicar') from None
    indice=IndicePgvector(url_runtime(config,papel='friedman_indexador'),escopo=workspace,
        certificado=certificado or ROOT/'deploy/supabase-ca.crt',modo='indexacao')
    busca=BuscaSemantica(ROOT/'output/pdf/regras_credito_v1.pdf',backend=backend,indice=indice,escopo=workspace)
    return {'status':'confirmado','provedor':'pgvector','workspace':workspace,'trechos':len(busca.documento.trechos),
            'indice_sha256':busca.chave,'fonte_sha256':busca.documento.assinatura,
            'embeddings':'CPU_local_pesos_fixos','armazenamento':'Supabase_remoto',
            'gemini_chamado':False}
