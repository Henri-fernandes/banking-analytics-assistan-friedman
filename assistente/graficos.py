"""Projeção visual calculada exclusivamente a partir de uma consulta de série."""
from decimal import Decimal

def grafico_over(evidence,tipo=None):
    if tipo is not None and tipo not in ('linhas','colunas'):
        raise ValueError('resposta_nao_fundamentada: tipo de gráfico não suportado')
    output=evidence['resultado']
    operation=evidence['argumentos'].get('ferramenta')
    if evidence['ferramenta']!='consultar_carteira' or operation not in ('serie_over','over') or output['status']!='ok':
        raise ValueError('resposta_nao_fundamentada: gráfico exige série consultada')
    rows=output['linhas']
    if operation=='over':
        rows=[{**r,'referencia':output['filtros']['referencia'],'limiar':output['filtros']['limiar']} for r in rows]
    if not rows or len(rows)>180: raise ValueError('resposta_nao_fundamentada: série vazia ou excessiva')
    series=[]
    for limit in sorted({r['limiar'] for r in rows}):
        points=[]
        for row in rows:
            if row['limiar']!=limit: continue
            den=row['denominador_centavos'];num=row['numerador_centavos']
            if type(den) is not int or type(num) is not int or not 0<=num<=den:
                raise ValueError('resposta_nao_fundamentada: componentes da série inválidos')
            points.append({'referencia':row['referencia'],'valor':float(Decimal(num)*100/Decimal(den)) if den else None})
        series.append({'nome':f'Over{limit}','pontos':points})
    filters=output['filtros']
    temporal=len({p['referencia'] for s in series for p in s['pontos']})>1
    return {'tipo':tipo or ('linhas' if temporal else 'colunas'),
            'titulo':'Evolução dos indicadores Over' if temporal else 'Indicadores Over na referência','series':series,
            'publico':filters.get('publico') or 'PF e PJ','filial':filters.get('filial')}

def comparar_publicos(evidences,tipo=None):
    if len(evidences)!=2: raise ValueError('resposta_nao_fundamentada: comparação exige duas fontes')
    charts=[grafico_over(e,tipo) for e in evidences]
    if {g['publico'] for g in charts}!={'PF','PJ'} or charts[0]['filial']!=charts[1]['filial']:
        raise ValueError('resposta_nao_fundamentada: públicos ou filiais incompatíveis')
    signature=lambda g:[(s['nome'],[p['referencia'] for p in s['pontos']]) for s in g['series']]
    if signature(charts[0])!=signature(charts[1]) or sum(len(g['series']) for g in charts)>6:
        raise ValueError('resposta_nao_fundamentada: comparação exige os mesmos indicadores e datas')
    charts.sort(key=lambda g:g['publico'])
    return {**charts[0],'titulo':'Comparação dos indicadores Over por público','publico':'PF e PJ',
            'series':[{**s,'nome':s['nome']+' · '+g['publico']} for g in charts for s in g['series']]}
