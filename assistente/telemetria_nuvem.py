"""Projeção sanitizada de execução para o SDK atual do Langfuse."""
from assistente.observabilidade import CHAVES,_limpar


class ObservadorLangfuse:
    def __init__(self,client): self.client=client
    def __call__(self,event):
        data=_limpar(event,CHAVES)
        root=self.client.start_observation(name='friedman.turno',as_type='agent',
            trace_context={'trace_id':data['trace_id']},metadata=data,version=data.get('procedimento'))
        try:
            for stage in data.get('modelos',[]):
                span=root.start_observation(name='modelo',as_type='generation',model=stage.get('modelo'),metadata=stage)
                span.end()
            for stage in data.get('passos',[]):
                span=root.start_observation(name=stage.get('ferramenta','tool'),as_type='tool',metadata=stage)
                span.end()
        finally: root.end()
