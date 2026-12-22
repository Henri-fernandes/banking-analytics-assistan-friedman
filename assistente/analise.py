"""Conferência dos recortes de Over e projeção de fatos para a conversa."""
from decimal import Decimal, ROUND_HALF_UP
import re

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


def resumo_contribuicao(resultado, mostrar_saldos):
    filtros = resultado['filtros']
    periodo = f"De {mes(filtros['inicio'],filtros['fim'])} a {mes(filtros['fim'])}"
    filial = f" na filial {filtros['filial']}" if filtros.get('filial') else ''
    pf, pj, total = resultado['linhas']
    def pontos(linha):
        valor = numero(linha['contribuicao_pp']) + ' p.p.'
        if mostrar_saldos:
            variacao = linha['variacao_saldo_centavos']
            sentido = 'queda' if variacao < 0 else 'alta' if variacao else 'variação'
            valor += f' ({sentido} de {reais(abs(variacao))} no saldo em atraso)'
        return valor
    return (f"{periodo}, o Over{filtros['limiar']}{filial} teve uma variação de {pontos(total)}. "
            f"Desse total, PF contribuiu com {pontos(pf)} e PJ com {pontos(pj)}.\n\n"
            "A conta considera o peso de cada público na carteira de cada mês.")


def conferir_analise(pergunta, mensagem, evidencias):
    """Usa apenas recortes identificáveis. Preserva respostas abertas e comparações múltiplas."""
    consultas = [e for e in evidencias if e['ferramenta'] == 'consultar_carteira']
    contribuicoes = [e for e in consultas if e['argumentos']['ferramenta'] == 'contribuicao_over']
    if len(contribuicoes) == 1 and re.search(r'contribu|participaç|peso', pergunta, re.I):
        return resumo_contribuicao(contribuicoes[0]['resultado'], re.search(r'saldo|reais|R\$', pergunta, re.I))
    if len(consultas) != 1:
        return mensagem
    consulta = consultas[0]
    operacao = consulta['argumentos']['ferramenta']
    resultado = consulta['resultado']
    filtros = resultado['filtros']
    linhas = resultado['linhas']
    recorte = ' '.join(str(filtros[k]) for k in ('publico','filial') if filtros.get(k))
    recorte = f' ({recorte})' if recorte else ''
    if (operacao == 'over' and 'contratos_over' in linhas[0]
            and re.search(r'saldo|reais|R\$', pergunta, re.I)
            and re.search(r'quant(?:os|idade)|número de contratos', pergunta, re.I)
            and 'contrato' in pergunta.lower()):
        fatos = resumo_over(linhas[0])
        return (f"Em {mes(filtros['referencia'])}{recorte}, {fatos['contratos_over']} dos "
                f"{fatos['contratos_carteira']} contratos estavam em Over{filtros['limiar']}. "
                f"Eles somavam {fatos['saldo_over']}, ou {fatos['taxa_over']} dos "
                f"{fatos['saldo_carteira']} da carteira.")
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
