"""Memória de trabalho e preferências explícitas; mensagens não viram fatos."""
import copy
import json

PROCEDIMENTO='friedman-2026-12-28.1'
PREFERENCIAS={'formato_resposta':{'resumido','detalhado'},
              'unidade_monetaria':{'reais','milhares','milhoes'}}

def validar_preferencias(values):
    if not isinstance(values,dict) or any(not isinstance(k,str) or k not in PREFERENCIAS or not isinstance(v,str) or v not in PREFERENCIAS[k] for k,v in values.items()):
        raise ValueError('filtro_invalido: apenas preferências de apresentação confirmadas')
    return dict(values)

def contexto_recente(historico,turnos=3):
    starts=[i for i,m in enumerate(historico) if m.get('role')=='user' and
            any('text' in part for part in m.get('parts',[]))]
    start=starts[-turnos] if len(starts)>turnos else 0
    return copy.deepcopy(historico[start:])

def ultimo_contexto(historico, evidencias):
    """Deriva o assunto imediato das fontes citadas e do formato já exibido."""
    if not historico or historico[-1].get('role') != 'model':
        return {}
    partes = historico[-1]['parts']
    try:
        resposta = json.loads(''.join(p.get('text', '') for p in partes if not p.get('thought')))
    except (TypeError, ValueError):
        return {}
    if not isinstance(resposta, dict):
        return {}
    contexto = {'tipo_resposta': resposta.get('tipo'), 'fontes': []}
    if resposta.get('tipo') != 'resposta':
        return contexto
    citacoes = resposta.get('citacoes')
    if not isinstance(citacoes,list):
        return contexto
    for eid in dict.fromkeys(i for i in citacoes if isinstance(i,str)):
        evidencia = evidencias.get(eid)
        if not evidencia or evidencia['resultado']['status'] != 'ok':
            continue
        fonte = {'id': eid, 'ferramenta': evidencia['ferramenta']}
        if fonte['ferramenta'] == 'consultar_carteira':
            fonte['consulta'] = copy.deepcopy(evidencia['argumentos'])
        contexto['fontes'].append(fonte)
    if 'grafico' in resposta:
        contexto['graficos'] = [copy.deepcopy(resposta['grafico'])]
    elif 'graficos' in resposta:
        contexto['graficos'] = copy.deepcopy(resposta['graficos'])
    return contexto


def recorte_das_evidencias(evidencias,anterior):
    calls=[copy.deepcopy(e['argumentos']) for e in evidencias if
           e['ferramenta']=='consultar_carteira' and e['resultado']['status']=='ok']
    if not calls: return copy.deepcopy(anterior)
    return {**calls[-1],'consultas':calls}
