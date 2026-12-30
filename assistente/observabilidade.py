"""Traces locais sanitizados; nenhum texto de conversa ou credencial."""
import json
from pathlib import Path
import threading

CAMINHO=Path(__file__).resolve().parents[1]/'.tools/traces/execucoes.jsonl'
_LOCK=threading.Lock()
CHAVES={'trace_id','instante','status','duracao_segundos','chamadas_modelo','ferramentas',
        'hash_pdf','hash_planilha','instrucao_sha256','procedimento','parametros_modelo','modelos','passos','uso_modelo','memoria','contexto'}
NESTED={'modelo','duracao_segundos','ferramenta','evidencia_id','status','metodo','trechos',
        'promptTokenCount','candidatesTokenCount','totalTokenCount','turnos','mensagens','evidencias',
        'bytes','tokens_estimados','orcamento_tokens_estimados','temperature','maxOutputTokens','reranker_sha256',
        'provedor_indice','comparacao_qdrant','comuns','principal','qdrant'}

def _limpar(value,allowed):
    if isinstance(value,dict): return {k:_limpar(v,NESTED) for k,v in value.items() if k in allowed}
    if isinstance(value,list): return [_limpar(v,allowed) for v in value[:100]]
    if value is None or type(value) in (int,float,bool): return value
    if isinstance(value,str): return value[:200]
    return None

class ObservadorLocal:
    def __init__(self,path=CAMINHO,max_bytes=5_000_000):
        if type(max_bytes) is not int or max_bytes<200: raise ValueError('limite de trace inválido')
        self.path=Path(path);self.max_bytes=max_bytes
    def __call__(self,event):
        line=json.dumps(_limpar(event,CHAVES),ensure_ascii=False,allow_nan=False)+'\n'
        with _LOCK:
            self.path.parent.mkdir(parents=True,exist_ok=True)
            if self.path.exists() and self.path.stat().st_size+len(line.encode('utf-8'))>self.max_bytes:
                self.path.replace(self.path.with_suffix(self.path.suffix+'.1'))
            with self.path.open('a',encoding='utf-8') as stream: stream.write(line)
