"""Checagens determinísticas adicionais; não são prova de toda prosa financeira."""
from decimal import Decimal
import re


def percentuais(texto):
    for match in re.finditer(r'([+-]?\d+(?:[.,]\d+)?)\s*%',texto):
        clause=re.split(r'[;\n]|(?<=[.!?])\s+',texto[:match.start()])[-1]
        negado=bool(re.search(r'\bn[aã]o\s+(?:foi|era|[eé]|[eé] de)\s*$',clause,re.I))
        yield match.group(1),negado

def percentuais_afirmados(texto):
    return (value for value,negado in percentuais(texto) if not negado)


def associacoes_conferidas(texto,evidencias,tipo):
    if tipo in ('sem_evidencia','esclarecimento','recusa'):
        # Um rótulo escolhido pelo modelo não autoriza afirmar um resultado sem fonte.
        if re.search(r'\b(?:foi|era|registrou|totalizou|[eé])\s+(?:de\s+)?(?:R\$|[+-]?\d+(?:[.,]\d+)?\s*%|zero\b)',texto,re.I):
            return False
    if tipo!='resposta': return True
    consultas=[e for e in evidencias if e['ferramenta']=='consultar_carteira']
    for match in re.finditer(r'\b(numerador|denominador)\b[^R$\n;]{0,60}?R\$\s*([+-]?\d[\d.,]*)',texto,re.I):
        key=match.group(1).lower()+'_centavos'
        conhecidos={r[key] for e in consultas for r in e['resultado'].get('linhas',[]) if key in r}
        try: value=int(Decimal(match.group(2).rstrip('.,').replace('.','').replace(',','.'))*100)
        except Exception: return False
        if value not in conhecidos: return False
    if list(percentuais_afirmados(texto)) and consultas:
        allowed={e['argumentos'].get('filtros',{}).get('publico') for e in consultas}
        if None not in allowed:
            for public in {'PF','PJ'}-allowed:
                if re.search(r'\b'+public+r'\b[^;\n.]{0,80}?[+-]?\d+(?:[.,]\d+)?\s*%',texto,re.I):
                    return False
    return True
