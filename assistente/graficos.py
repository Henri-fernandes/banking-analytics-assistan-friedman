"""Projeção visual calculada exclusivamente a partir de uma consulta de série."""
from datetime import date
from decimal import Decimal, ROUND_HALF_UP


def destaques_mensais(linhas):
    """Maior movimento por indicador, arredondado apenas após a subtração."""
    grupos={}
    for linha in linhas:
        valor=linha['taxa_percentual']
        taxa=None if valor is None else Decimal(valor)
        grupos.setdefault(linha['limiar'],[]).append((date.fromisoformat(linha['referencia']),taxa))

    destaques=[]
    for limiar,pontos in grupos.items():
        pontos.sort()
        if len(pontos)<2 or any(taxa is None for _,taxa in pontos):
            continue
        meses=[d.year*12+d.month for d,_ in pontos]
        if any(b-a!=1 for a,b in zip(meses,meses[1:])):
            continue
        variacoes=[b-a for (_,a),(_,b) in zip(pontos,pontos[1:])]
        pico=max(map(abs,variacoes))
        if not pico.quantize(Decimal('0.01'),rounding=ROUND_HALF_UP):
            destaques.append({'limiar':limiar,'estavel_na_precisao_exibida':True})
            continue
        indices=[i for i,v in enumerate(variacoes) if abs(v)==pico]
        i=indices[-1]
        item={'limiar':limiar,'de':pontos[i][0].isoformat(),'ate':pontos[i+1][0].isoformat(),
              'variacao_pp':str(variacoes[i].quantize(Decimal('0.01'),rounding=ROUND_HALF_UP)),'empate':len(indices)>1}
        posteriores=variacoes[i+1:]
        if (len(posteriores)>=2 and all(v*variacoes[i]>0 for v in posteriores)
                and all(abs(b)<abs(a) for a,b in zip(variacoes[i:],posteriores))):
            item['ritmo_desde_entao']='altas cada vez menores' if variacoes[i]>0 else 'quedas cada vez menores'
        destaques.append(item)
    return destaques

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
    produtos=[e['resultado'].get('nome_produto') for e in evidences]
    if charts[0]['filial']!=charts[1]['filial']:
        raise ValueError('resposta_nao_fundamentada: filiais incompatíveis')
    if any(produtos):
        filtros=[e['resultado']['filtros'] for e in evidences]
        if not all(produtos) or filtros[0].get('produto')==filtros[1].get('produto') or filtros[0].get('publico')!=filtros[1].get('publico'):
            raise ValueError('resposta_nao_fundamentada: produtos ou públicos incompatíveis')
        titulo='Comparação dos indicadores Over por tipo de crédito'
    else:
        if {g['publico'] for g in charts}!={'PF','PJ'}:
            raise ValueError('resposta_nao_fundamentada: públicos incompatíveis')
        charts.sort(key=lambda g:g['publico'])
        produtos=[g['publico'] for g in charts]
        titulo='Comparação dos indicadores Over por público'
    signature=lambda g:[(s['nome'],[p['referencia'] for p in s['pontos']]) for s in g['series']]
    if signature(charts[0])!=signature(charts[1]) or sum(len(g['series']) for g in charts)>6:
        raise ValueError('resposta_nao_fundamentada: comparação exige os mesmos indicadores e datas')
    publico=charts[0]['publico'] if charts[0]['publico']==charts[1]['publico'] else 'PF e PJ'
    return {**charts[0],'titulo':titulo,'publico':publico,
            'series':[{**s,'nome':s['nome']+' · '+rotulo}
                      for g,rotulo in zip(charts,produtos) for s in g['series']]}
