"""Conferência dos recortes de Over e projeção de fatos para a conversa."""
from calendar import monthrange
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import re
import unicodedata

from assistente.graficos import destaques_mensais


MESES = ('janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho',
         'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro')


def numero(valor):
    arredondado = Decimal(valor).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    return f'{arredondado:,.2f}'.translate(str.maketrans(',.', '.,'))


def reais(centavos):
    return 'R$ ' + numero(Decimal(centavos) / 100)


def mes(data, contexto=None):
    nome = MESES[int(data[5:7])-1]
    return nome if contexto and data[:4] == contexto[:4] else nome + ' de ' + data[:4]


def resumo_over(linha):
    return {'saldo_carteira': reais(linha['denominador_centavos']),
            'saldo_over': reais(linha['numerador_centavos']),
            'contratos_carteira': linha['contratos_elegiveis'],
            'contratos_over': linha['contratos_over'],
            'taxa_over': numero(linha['taxa_percentual']) + '%'}


def evolucao(linhas):
    """Preserva o marco temporal do ritmo e calcula diferenças antes de arredondar."""
    destaques = destaques_mensais(linhas)
    for destaque in destaques:
        pontos = sorted((r['referencia'], Decimal(r['taxa_percentual']))
                        for r in linhas if r['limiar'] == destaque['limiar'])
        deltas = [(a, b, y-x) for (a, x), (b, y) in zip(pontos, pontos[1:])]
        destaque['primeira_alta'] = next((b for _, b, v in deltas if v > 0), None)
        if 'ritmo_desde_entao' in destaque:
            destaque['ritmo_apos'] = destaque['ate']
        if len(pontos) == 2:
            inicial = pontos[0][1]
            delta = deltas[0][2]
            destaque['variacao_relativa_percentual'] = numero(delta*100/inicial) if inicial else None
    return destaques


def continuar_contribuicao(pergunta, recorte):
    """Só resolve pedidos inequívocos no recorte ativo. Outras mudanças ficam com o modelo."""
    if not recorte or recorte['ferramenta'] != 'contribuicao_over' or len(recorte['consultas']) != 1:
        return None
    filtros = dict(recorte['filtros'])
    texto = pergunta.lower().strip().rstrip('?.!')
    if re.fullmatch(r'(?:e )?em (?:valores monetários|reais|dinheiro|r\$)', texto):
        return filtros
    pedido = re.fullmatch(
        r'(?:agora,? )?(?:faça |repita )?(?:essa |a )?mesma análise (?:entre |de )'
        r'(\w+) (?:e|a) (\w+)(?: de (\d{4}))?', texto)
    if not pedido:
        return None
    primeiro, ultimo, ano = pedido.groups()
    if primeiro not in MESES or ultimo not in MESES:
        return None
    if not ano and filtros['inicio'][:4] != filtros['fim'][:4]:
        return None
    ano = int(ano or filtros['fim'][:4])
    if not ano or MESES.index(primeiro) >= MESES.index(ultimo):
        return None
    for campo, nome in [('inicio', primeiro), ('fim', ultimo)]:
        n = MESES.index(nome) + 1
        filtros[campo] = f'{ano:04}-{n:02}-{monthrange(ano, n)[1]:02}'
    return filtros


def impacto_contribuicao(resultado):
    pf, pj, total = resultado['linhas']
    delta = Decimal(total['contribuicao_pp'])
    if not delta:
        return 'As contribuições se compensaram e a taxa consolidada não mudou.'
    ranking = sorted((pf, pj), key=lambda r: Decimal(r['contribuicao_pp']), reverse=delta > 0)
    maior, menor = ranking
    if maior['contribuicao_pp'] == menor['contribuicao_pp']:
        return f"PF e PJ tiveram o mesmo impacto, com {numero(maior['contribuicao_pp'])} p.p. cada."
    movimento = 'alta' if delta > 0 else 'queda'
    return (f"{maior['publico']} teve mais peso na {movimento} do Over{resultado['filtros']['limiar']}. "
            f"A contribuição foi de {numero(maior['contribuicao_pp'])} p.p. para {maior['publico']} "
            f"e de {numero(menor['contribuicao_pp'])} p.p. para {menor['publico']}.")


def pontos_atencao(linhas):
    """Compara faixas sobrepostas sem inferir migração individual."""
    taxas = {}
    for r in linhas:
        if r['taxa_percentual'] is None:
            return None
        taxas.setdefault(r['referencia'], {})[r['limiar']] = Decimal(r['taxa_percentual'])
    datas = sorted(taxas)
    if len(datas) < 2 or any(set(t) != {30, 60, 90} for t in taxas.values()):
        return None
    if len(destaques_mensais(linhas)) != 3:
        return None
    fim = taxas[datas[-1]]
    saldos = {r['limiar']:r['numerador_centavos'] for r in linhas if r['referencia'] == datas[-1]}
    delta = fim[60] - taxas[datas[-2]][60]
    sentido = 'subiu' if delta > 0 else 'caiu'
    variacao = f'{sentido} {numero(abs(delta))} p.p.' if abs(delta) >= Decimal('0.005') else 'ficou estável'
    textos = [
        f"1. Em {mes(datas[-1])}, o Over30 representava {numero(fim[30])}% da carteira. "
        f"São {reais(saldos[30])} em contratos com 30 dias ou mais de atraso.",
        f"2. De {mes(datas[-2], datas[-1])} a {mes(datas[-1])}, o Over60 {variacao} "
        f"e fechou em {numero(fim[60])}%.",
        f"3. O Over90 chegou a {numero(fim[90])}% da carteira."
    ]
    if saldos[30]:
        parcela = Decimal(saldos[90]) * 100 / saldos[30]
        textos[-1] += f" Isso equivale a {numero(parcela)}% do saldo em Over30."
    return '\n\n'.join(textos)


def planejar_serie(pergunta, referencias):
    """Resolve séries com período e público explícitos. Qualificadores desconhecidos ficam com o modelo."""
    if len(referencias) < 2:
        return None
    texto = unicodedata.normalize('NFD', pergunta.casefold())
    texto = ''.join(c for c in texto if not unicodedata.combining(c))
    limites = [int(n) for n in re.findall(r'\bover\s*(30|60|90)\b', texto)]
    if not limites:
        return None
    resto = re.sub(r'\bover\s*(30|60|90)\b', ' ', texto)
    todos = re.search(r'\btodos os meses(?: disponiveis)?\b', resto)
    if todos:
        inicio, fim = referencias[0], referencias[-1]
        resto = resto[:todos.start()] + resto[todos.end():]
    else:
        periodo = re.search(r'\b(?:entre|de)\s+([a-z]+)\s+(?:e|a|ate)\s+([a-z]+)\s+de\s+(\d{4})\b', resto)
        if not periodo:
            return None
        a, b, ano = periodo.groups()
        meses = [m.replace('ç','c') for m in MESES]
        if a not in meses or b not in meses:
            return None
        fechamentos = {d[:7]:d for d in referencias}
        inicio, fim = (fechamentos.get(f'{ano}-{meses.index(m)+1:02}') for m in (a,b))
        if not inicio or not fim or inicio >= fim:
            return None
        resto = resto[:periodo.start()] + resto[periodo.end():]
    if re.search(r'[^a-z\s,.?!]', resto):
        return None
    segmento = re.search(r'\b(?:so|somente|apenas|exclusivamente)\s+(?:para\s+)?(pf|pj)\b', resto)
    publico = segmento[1].upper() if segmento else None
    if segmento:
        resto = resto[:segmento.start()] + resto[segmento.end():]
    palavras = set(re.findall('[a-z]+', resto))
    comuns = set('a o e os as do da de dos das em na no com um uma por favor para mostre mostra quero traga analise faca carteira credito indicadores considerando base'.split())
    if (not publico and {'compare', 'pf', 'pj'} <= palavras
            and palavras <= comuns | {'compare','pf','pj','ao','longo','entre'}):
        filtros = {'inicio':inicio, 'fim':fim, 'limiares':sorted(set(limites))}
        return 'comparacao', [{'ferramenta':'serie_over', 'filtros':{**filtros, 'publico':p}}
                              for p in ('PF','PJ')]
    if (not publico and set(limites) == {30,60,90} and 'diagnostico' in palavras
            and palavras <= comuns | {'diagnostico','consolidado','consolidada'}):
        tipo = 'diagnostico'
    elif (len(limites) == 1 and palavras & {'saldo','saldos','emprestado','emprestamos'}
          and palavras <= comuns | set('saldo saldos emprestado emprestamos quanto tinhamos estava mes mensal mensais evolucao valores reais total principal'.split())):
        tipo = 'saldos'
    else:
        return None
    filtros = {'inicio':inicio, 'fim':fim, 'limiares':sorted(set(limites))}
    if publico:
        filtros['publico'] = publico
    return tipo, [{'ferramenta':'serie_over','filtros':filtros}]


def comparar_por_produto(pergunta, consultas, produtos):
    texto = pergunta.lower().strip().rstrip('?.!')
    if not re.fullmatch(r'(?:agora\s+)?(?:(?:por|pelo|por cada)\s+tipo de cr[ée]dito|'
                        r'(?:(?:faça|mostre)\s+(?:o|um)\s+comparativo|compare)\s+'
                        r'(?:de\s+)?(?:entre\s+)?(?:esses|os)\s+tipos de cr[ée]dito)', texto):
        return None
    if not consultas or any(c['ferramenta'] not in ('over','serie_over') for c in consultas):
        return None
    filtros = [c['filtros'] for c in consultas]
    def serie(filtro):
        referencia = filtro.get('referencia')
        return dict(inicio=filtro.get('inicio', referencia), fim=filtro.get('fim', referencia),
                    limiares=filtro.get('limiares', [filtro.get('limiar')]),
                    **({'filial':filtro['filial']} if filtro.get('filial') else {}))
    base = serie(filtros[0])
    if any(serie(f) != base for f in filtros) or not base['inicio'] or not base['fim']:
        return None
    publicos = {f.get('publico') for f in filtros}
    publico = next(iter(publicos)) if len(publicos)==1 else None
    codigos = {f['produto'] for f in filtros if f.get('produto')}
    elegiveis = [p['codigo'] for p in produtos
                 if (not publico or p['publico']==publico) and (not codigos or p['codigo'] in codigos)]
    if len(elegiveis)!=2:
        return None
    if publico:
        base['publico']=publico
    return 'comparacao', [
        {'ferramenta':'serie_over','filtros':{**base,'produto':codigo}} for codigo in elegiveis
    ]


def proximo_mes_de_concessoes(texto, consulta):
    if not re.fullmatch(r'(?:e )?(?:no|para o) (?:m[eê]s seguinte|pr[oó]ximo m[eê]s)', texto):
        return None
    filtros = consulta['filtros']
    if set(filtros) != {'inicio','fim'}:
        return None
    try:
        inicio, fim = (date.fromisoformat(filtros[k]) for k in ('inicio','fim'))
    except ValueError:
        return None
    if (inicio != fim.replace(day=1)
            or fim.day != monthrange(fim.year, fim.month)[1]):
        return None
    ano, mes_seguinte = divmod(inicio.year * 12 + inicio.month, 12)
    mes_seguinte += 1
    if ano > 9999:
        return None
    primeiro = date(ano, mes_seguinte, 1)
    ultimo = primeiro.replace(day=monthrange(ano, mes_seguinte)[1])
    return 'concessoes', [{'ferramenta':'concessoes','filtros':{
        'inicio':primeiro.isoformat(), 'fim':ultimo.isoformat()}}]


def resumo_concessoes(dados):
    filtros = dados['filtros']
    inicio, fim = (filtros.get(k) for k in ('inicio','fim'))
    periodo = f'De {mes(inicio, fim)} a {mes(fim)}' if inicio and fim else 'No período consultado'
    if inicio and fim and inicio[:7] == fim[:7]:
        periodo = f'Em {mes(fim)}'
    linhas = []
    for r in dados['linhas']:
        origem = {'NOVA':'Nova concessão','RENEGOCIACAO':'Renegociação'}.get(r['tipo_origem'],r['tipo_origem'])
        quantidade = r['contratos']
        contratos = 'contrato' if quantidade == 1 else 'contratos'
        linhas.append(f"- {origem} — {quantidade} {contratos}, "
                      f"{reais(r['principal_contratado_centavos'])} de principal contratado "
                      f"e {reais(r['desembolso_novo_centavos'])} de desembolso novo.")
    return f'{periodo}, os volumes por origem foram:\n\n' + '\n'.join(linhas)


def continuacao_analitica(pergunta, consultas):
    """Retorna somente operações com escopo definido pela última resposta citada."""
    texto = pergunta.lower().strip().rstrip('?.!')
    if len(consultas) == 1 and consultas[0]['ferramenta'] == 'concessoes':
        return proximo_mes_de_concessoes(texto, consultas[0])
    if len(consultas) == 1 and consultas[0]['ferramenta'] == 'contribuicao_over':
        if re.fullmatch(r'qual (?:público|grupo) teve (?:o )?maior impacto(?: na (?:deterioração|alta|queda) da carteira(?: consolidada)?)?', texto):
            return 'impacto', consultas
    if not consultas or any(c['ferramenta'] != 'serie_over' for c in consultas):
        return None
    base = consultas[0]['filtros']
    def escopo(filtros):
        return (filtros.get('inicio'), filtros.get('fim'), filtros.get('filial'), sorted(filtros['limiares']))
    if any(escopo(c['filtros']) != escopo(base) for c in consultas):
        return None
    if len(consultas) == 1 and len(base['limiares']) == 1 and texto in ('quando esse comportamento começou', 'desde quando'):
        return 'inicio', consultas
    if (len(consultas) == 1 and len(base['limiares']) == 1 and re.fullmatch(
            r'como (?:o percentual (?:de inadimplência )?pode (?:aumentar|subir) enquanto o saldo (?:em atraso )?(?:diminui|cai)|(?:você )?explicaria (?:esses|estes) números para alguém que acha que a inadimplência caiu)', texto)):
        return 'efeito_saldos', consultas
    if set(base['limiares']) != {30, 60, 90}:
        return None
    publicos = {c['filtros'].get('publico') for c in consultas}
    if publicos not in ({None}, {'PF','PJ'}, {None,'PF','PJ'}):
        return None
    consolidado = {k:v for k,v in base.items() if k != 'publico'}
    if re.fullmatch(r'quais (?:são )?os (?:três|3) (?:principais )?pontos de atenção', texto):
        return 'pontos', [{'ferramenta':'serie_over', 'filtros':consolidado}]
    if re.fullmatch(r'(?:existe algum|qual) público (?:que )?merece (?:acompanhamento prioritário|prioridade)(?:\? justifique com números)?', texto):
        return 'prioridade', [{'ferramenta':'serie_over', 'filtros':{**consolidado, **f}}
                              for f in ({}, {'publico':'PF'}, {'publico':'PJ'})]
    if re.fullmatch(r'(?:prepare |faça )?(?:um )?resumo executivo(?: para (?:apresentar ao |a )?diretor(?:ia)? de crédito)?(?:, incluindo os principais riscos identificados e recomendações de investigação)?', texto):
        return 'executivo', [{'ferramenta':'serie_over', 'filtros':{**consolidado, **f}}
                             for f in ({}, {'publico':'PF'}, {'publico':'PJ'})]
    return None


def pedido_executivo(pergunta):
    return re.search(r'\b(?:executiv[oa]|diretor(?:ia)?|diagnóstico)\b', pergunta, re.I)


def pedido_saldos(pergunta):
    return re.search(r'saldo', pergunta, re.I) and re.search(r'evolução|evoluiu|evoluíram', pergunta, re.I)


def sintese_publicos(consultas, apenas_prioridade=False):
    if len(consultas) != 3 or any(e['argumentos']['ferramenta'] != 'serie_over' for e in consultas):
        return None
    series = {e['resultado']['filtros'].get('publico'): e['resultado'] for e in consultas}
    if set(series) != {None, 'PF', 'PJ'}:
        return None
    base = series[None]
    if len({r['filtros'].get('filial') for r in series.values()}) != 1:
        return None
    def pontos(r):
        return {(l['referencia'], l['limiar']): l['taxa_percentual'] for l in r['linhas']}
    consolidado = pontos(base)
    pf, pj = pontos(series['PF']), pontos(series['PJ'])
    if not consolidado or pf.keys() != consolidado.keys() or pj.keys() != consolidado.keys():
        return None
    data, n = max(consolidado)
    taxas = [p[data, n] for p in (pf, pj)]
    if None in taxas:
        return None
    filial = base['filtros'].get('filial')
    resumo = sintese_serie(base, f' ({filial})' if filial else '', True)
    if not resumo:
        return None
    a, b = map(Decimal, taxas)
    comparacao = f'Em {mes(data)}, o Over{n} ficou em {numero(a)}% em PF e {numero(b)}% em PJ.'
    if a != b:
        comparacao += f" Pela taxa de atraso, eu começaria por {'PF' if a > b else 'PJ'}."
    saldos = [next(l['numerador_centavos'] for l in series[publico]['linhas']
                   if (l['referencia'], l['limiar']) == (data, n)) for publico in ('PF', 'PJ')]
    comparacao += f' Em Over{n}, PF somava {reais(saldos[0])} e PJ, {reais(saldos[1])}.'
    return comparacao if apenas_prioridade else resumo + '\n\n' + comparacao


def explicar_taxa_e_saldo(linhas):
    if len(linhas) < 2 or any(r['taxa_percentual'] is None for r in linhas):
        return None
    serie = sorted(linhas, key=lambda r: r['referencia'])
    a, b = serie[0], serie[-1]
    total, fim = a['denominador_centavos'], b['denominador_centavos']
    atraso, atual = a['numerador_centavos'], b['numerador_centavos']
    if not (total > fim > 0 and atraso > atual and atual * total > atraso * fim):
        return None
    periodo = f"De {mes(a['referencia'], b['referencia'])} a {mes(b['referencia'])}"
    queda_saldo = numero(Decimal(atraso-atual)*100/atraso)
    queda_carteira = numero(Decimal(total-fim)*100/total)
    return (f"{periodo}, o saldo em Over{a['limiar']} caiu {queda_saldo}%, de {reais(atraso)} para {reais(atual)}. "
            f"A carteira encolheu {queda_carteira}%, de {reais(total)} para {reais(fim)}. "
            f"Como a carteira caiu mais depressa, a taxa subiu de {numero(a['taxa_percentual'])}% "
            f"para {numero(b['taxa_percentual'])}%.")


def resumo_comparacao(fontes):
    textos = []
    for fonte in fontes:
        dados = fonte['resultado']
        publico = dados.get('nome_produto') or dados['filtros']['publico']
        linhas = dados['linhas']
        referencia = max(r['referencia'] for r in linhas)
        valores = []
        for limiar in sorted({r['limiar'] for r in linhas}):
            pontos = sorted((r['referencia'], r['taxa_percentual']) for r in linhas
                            if r['limiar'] == limiar)
            ultimo = pontos[-1][1]
            if ultimo is None:
                continue
            primeiro_dia, primeiro = pontos[0]
            valor = f"Over{limiar} em {numero(ultimo)}%"
            if primeiro_dia != referencia and primeiro is not None:
                valor += f" (em {mes(primeiro_dia)}, {numero(primeiro)}%)"
            valores.append(valor)
        if not valores:
            return None
        textos.append(f"Em {mes(referencia)}, {publico} fechou com " + ', '.join(valores) + '.')
    return ' '.join(textos)


def sintese_serie(resultado, recorte, executivo):
    linhas = resultado['linhas']
    grupos = {}
    for linha in linhas:
        grupos.setdefault(linha['limiar'], []).append(linha)
    if not grupos or len(destaques_mensais(linhas)) != len(grupos):
        return None
    if not executivo and len(grupos) != 1:
        return None
    textos = []
    datas = sorted({r['referencia'] for r in linhas})
    periodo = f"De {mes(datas[0], datas[-1])} a {mes(datas[-1])}{recorte}"
    for n, serie in sorted(grupos.items()):
        serie.sort(key=lambda r: r['referencia'])
        if [r['referencia'] for r in serie] != datas:
            return None
        a, b = serie[0], serie[-1]
        textos.append(f"o Over{n} passou de {numero(a['taxa_percentual'])}% para {numero(b['taxa_percentual'])}%")
    partes = [f"{periodo}, " + ', '.join(textos) + '.']
    if len(grupos) == 1:
        serie = next(iter(grupos.values()))
        a, b = serie[0], serie[-1]
        n = a['limiar']
        total, fim = a['denominador_centavos'], b['denominador_centavos']
        atraso, atual = a['numerador_centavos'], b['numerador_centavos']
        if len(serie) <= 12:
            partes.append('\n'.join(
                f"- {mes(r['referencia']).capitalize()} — carteira de {reais(r['denominador_centavos'])}, "
                f"com {reais(r['numerador_centavos'])} em Over{n} ({numero(r['taxa_percentual'])}%)."
                for r in serie))
        else:
            partes.append(f"O saldo da carteira passou de {reais(total)} para {reais(fim)}. "
                          f"Nos contratos em Over{n}, passou de {reais(atraso)} para {reais(atual)}.")
        if total > fim > 0 and atraso > atual and atual * total > atraso * fim:
            partes.append(f"A taxa subiu porque a carteira encolheu {numero(Decimal(total-fim)*100/total)}%, "
                          f"mais que a queda de {numero(Decimal(atraso-atual)*100/atraso)}% no saldo em atraso.")
    if executivo:
        grave = max(grupos)
        serie = grupos[grave]
        delta = Decimal(serie[-1]['taxa_percentual']) - Decimal(serie[0]['taxa_percentual'])
        if len(grupos) > 1 and 30 in grupos:
            pico = next(d for d in destaques_mensais(linhas) if d['limiar'] == 30)
            if not pico.get('empate') and Decimal(pico.get('variacao_pp', 0)) > 0:
                partes.append(f"O maior aumento do Over30 foi de {mes(pico['de'], pico['ate'])} "
                              f"a {mes(pico['ate'])}, com alta de {numero(pico['variacao_pp'])} p.p.")
        if delta > 0:
            partes.append(f"O atraso de {grave} dias ou mais ganhou {numero(delta)} p.p. na carteira. "
                          "Vale conferir quanto dessa alta veio da mudança no saldo total.")
        partes.append(f"Eu acompanharia os contratos mês a mês para ver quais chegaram ao Over{grave} "
                      "e separaria pagamentos e renegociações. As taxas sozinhas não mostram esse movimento.")
    return '\n\n'.join(partes)


def resumo_contribuicao(resultado, mostrar_saldos):
    filtros = resultado['filtros']
    periodo = f"De {mes(filtros['inicio'],filtros['fim'])} a {mes(filtros['fim'])}"
    filial = f" na filial {filtros['filial']}" if filtros.get('filial') else ''
    pf, pj, total = resultado['linhas']
    def pontos(linha):
        valor = numero(linha['contribuicao_pp']) + ' p.p.'
        if mostrar_saldos:
            variacao = linha['variacao_saldo_centavos']
            valor += f' (variação de {reais(variacao)} no saldo em atraso)'
        return valor
    return (f"{periodo}, o Over{filtros['limiar']}{filial} variou {pontos(total).rstrip('.')}. "
            f"PF contribuiu com {pontos(pf)} e PJ com {pontos(pj).rstrip('.')}.")


def conferir_analise(pergunta, mensagem, evidencias):
    """Usa apenas recortes identificáveis. Preserva respostas abertas e comparações múltiplas."""
    consultas = [e for e in evidencias if e['ferramenta'] == 'consultar_carteira']
    contribuicoes = [e for e in consultas if e['argumentos']['ferramenta'] == 'contribuicao_over']
    if len(contribuicoes) == 1 and re.search(r'contribu|participaç|peso', pergunta, re.I):
        return resumo_contribuicao(contribuicoes[0]['resultado'], re.search(r'saldo|reais|R\$', pergunta, re.I))
    executivo = pedido_executivo(pergunta)
    if executivo and consultas and all(e['argumentos']['ferramenta'] == 'serie_over' for e in consultas):
        # Preserve uma síntese do modelo que já cobre os indicadores e recomenda uma investigação.
        limites = {r['limiar'] for e in consultas for r in e['resultado']['linhas']}
        if (limites and all(re.search(rf'\bover\s*{n}\b', mensagem, re.I) for n in limites)
                and '%' in mensagem and re.search(r'investig|recomend|acompan|verific|avaliar', mensagem, re.I)):
            return mensagem
    if pedido_saldos(pergunta) and not executivo:
        series = [e for e in consultas if e['argumentos']['ferramenta']=='serie_over']
        if len(series)==1 and all(e['argumentos']['ferramenta'] in ('serie_over','saldo','over') for e in consultas):
            consultas = series
    if len(consultas) != 1:
        if executivo:
            return sintese_publicos(consultas) or mensagem
        return mensagem
    consulta = consultas[0]
    operacao = consulta['argumentos']['ferramenta']
    resultado = consulta['resultado']
    filtros = resultado['filtros']
    linhas = resultado['linhas']
    recorte = ' '.join(str(filtros[k]) for k in ('publico','filial') if filtros.get(k))
    recorte = f' ({recorte})' if recorte else ''
    if (operacao == 'concessoes'
            and re.search(r'volumes? contratad|principal contratado|desembolso', pergunta, re.I)):
        return resumo_concessoes(resultado)
    if (operacao == 'over' and 'contratos_over' in linhas[0]
            and re.search(r'saldo|reais|R\$', pergunta, re.I)
            and re.search(r'quant(?:os|idade)|número de contratos', pergunta, re.I)
            and 'contrato' in pergunta.lower()):
        fatos = resumo_over(linhas[0])
        return (f"Em {mes(filtros['referencia'])}{recorte}, {fatos['contratos_over']} dos "
                f"{fatos['contratos_carteira']} contratos estavam em Over{filtros['limiar']}. "
                f"Eles somavam {fatos['saldo_over']} de saldo em Over{filtros['limiar']}, ou {fatos['taxa_over']} dos "
                f"{fatos['saldo_carteira']} da carteira.")
    if operacao == 'serie_over' and (executivo or pedido_saldos(pergunta)):
        return sintese_serie(resultado, recorte, executivo) or mensagem
    if operacao != 'serie_over' or len(filtros.get('limiares',[])) != 1:
        return mensagem
    dados = evolucao(linhas)
    if not dados:
        return mensagem
    d = dados[0]
    nome = f"Over{d['limiar']}{recorte}"
    if len(linhas) == 2 and re.search(r'relativ|variação percentual', pergunta, re.I):
        relativa = d['variacao_relativa_percentual']
        final = (f"A variação relativa foi de {relativa}%." if relativa is not None else
                 "Como a taxa inicial era zero, não dá para calcular a variação relativa.")
        return (f"De {mes(linhas[0]['referencia'],linhas[1]['referencia'])} a {mes(linhas[1]['referencia'])}, "
                f"o {nome} variou {numero(d.get('variacao_pp',0))} p.p. {final}")
    inicio = re.search(r'quando.*(?:começou|iniciou)|desde quando', pergunta, re.I)
    ritmo = re.search(r'aceler|desaceler|cada vez menor|ritmo|perdeu força', mensagem, re.I)
    # Não confundir o começo de uma sequência com o mês de maior variação.
    if not (inicio or ritmo):
        return mensagem
    if d.get('estavel_na_precisao_exibida'):
        return f'O {nome} ficou estável nas taxas exibidas nesse período.'
    delta = Decimal(d['variacao_pp'])
    textos = []
    if inicio and d['primeira_alta'] and delta > 0:
        textos.append(f"A primeira alta do {nome} foi em {mes(d['primeira_alta'])}.")
    movimento = 'subiu' if delta > 0 else 'caiu'
    periodo = f"de {mes(d['de'],d['ate'])} a {mes(d['ate'],d['primeira_alta'] if textos else None)}"
    if textos and not d['empate']:
        textos.append(f"O maior salto foi {periodo}, com alta de {numero(delta)} p.p.")
    else:
        textos.append(f"O {nome} {movimento} {numero(abs(delta))} p.p. {periodo}.")
    if d.get('ritmo_apos'):
        textos.append(f"Depois de {mes(d['ritmo_apos'],d['ate'])}, houve {d['ritmo_desde_entao']}.")
    if not inicio and not filtros.get('publico') and 'PF' in mensagem and 'PJ' in mensagem and '?' in mensagem:
        textos.append('Quer comparar PF e PJ nesses dois meses?')
    return ' '.join(textos)
