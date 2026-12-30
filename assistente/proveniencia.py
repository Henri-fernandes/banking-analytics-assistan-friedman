"""Projeção de fonte para conferência, sem SQL ou parâmetros internos."""
from pathlib import Path

def fontes_publicas(evidencias):
    result=[];seen=set()
    for evidence in evidencias.values():
        output=evidence.get('resultado',{})
        if (evidence.get('argumentos', {}).get('ferramenta')=='contratos_gold'
                and output.get('status')=='ok'):
            result.append({'tipo':'dados','fonte':output['fonte'],
                           'consultado_em':output['consultado_em'],'indicador':'contratos_gold',
                           'recorte':{k:v for k,v in output.get('filtros',{}).items() if k == 'filial'}})
            continue
        version=output.get('fonte_sha256')
        if not isinstance(version,str) or len(version)!=64: continue
        for chunk in output.get('trechos',[]):
            key=(version,chunk['id'])
            if key in seen: continue
            seen.add(key)
            result.append({'tipo':'documento','fonte':Path(chunk['documento']).name,
                'secao':chunk['secao'],'paginas':chunk['paginas'],'versao':chunk['versao'],
                'versao_fonte':version})
        if evidence.get('ferramenta')=='consultar_carteira':
            filters=output.get('filtros',{})
            result.append({'tipo':'dados','fonte':Path(output['fonte']).name,'versao_fonte':version,
                'indicador':evidence['argumentos']['ferramenta'],'status':output['status'],
                'recorte':{k:v for k,v in filters.items() if k in {
                    'referencia','inicio','fim','publico','filial','limiar','limiares','mob','safras'}},
                **({'produto':output['nome_produto']} if output.get('nome_produto') else {})})
    return result
