"""Memória de trabalho e preferências explícitas; mensagens não viram fatos."""
import copy

PROCEDIMENTO='friedman-2026-12-02.1'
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

def recorte_das_evidencias(evidencias,anterior):
    calls=[copy.deepcopy(e['argumentos']) for e in evidencias if
           e['ferramenta']=='consultar_carteira' and e['resultado']['status']=='ok']
    if not calls: return copy.deepcopy(anterior)
    return {**calls[-1],'consultas':calls}
