"""Fluxo de contagem da Gold para sessões com uma filial autorizada."""
import re
import secrets
import time


PERFIS_DEMO = {'FIL-001': 'Paulista', 'FIL-003': 'Guaíba'}

PERGUNTA = re.compile(
    r'quantos contratos (?:temos|há|existem) (?:'
    r'na gold (?:de crédito )?do databricks|na minha filial|na filial (?P<filial>FIL-[0-9]{3}))'
    r'[?.!]?', re.I,
)


class ConversaFilial:
    def __init__(self, contratos, *, observador=None, criar_documental=None):
        self.contratos = contratos
        self.observador = observador
        self.criar_documental = criar_documental
        self.documental = None
        self.estado_documental = None
        self.preferencias = {}

    def exportar_estado(self):
        return self.documental.exportar_estado() if self.documental is not None else self.estado_documental

    def restaurar_estado(self, estado):
        self.estado_documental = estado

    def definir_preferencias(self, preferencias):
        self.preferencias = preferencias

    def _consultar_documento(self, pergunta):
        try:
            if self.documental is None:
                conversa = self.criar_documental()
                if self.estado_documental is not None:
                    conversa.restaurar_estado(self.estado_documental)
                self.documental = conversa
            self.documental.definir_preferencias(self.preferencias)
            return self.documental.perguntar(pergunta)
        except (OSError, ValueError) as exc:
            status = str(exc).split(':', 1)[0] if isinstance(exc, ValueError) else 'modelo_indisponivel'
            return {'status': status}

    def perguntar(self, pergunta):
        inicio = time.perf_counter()
        pedido = PERGUNTA.fullmatch(pergunta.strip())
        if pedido is None and self.criar_documental is not None:
            return self._consultar_documento(pergunta)
        resultado = self._contar(pedido)
        if self.observador is not None:
            duracao = time.perf_counter() - inicio
            executou = resultado['status'] in ('ok', 'databricks_indisponivel')
            passos = [{'ferramenta': 'contratos_gold', 'status': resultado['status'],
                       'duracao_segundos': duracao}] if executou else []
            try:
                self.observador({'trace_id': secrets.token_hex(16), 'status': resultado['status'],
                                'duracao_segundos': duracao, 'chamadas_modelo': 0,
                                'ferramentas': len(passos), 'passos': passos})
            except Exception:
                pass  # Telemetria não altera o resultado da consulta.
        return resultado

    def _contar(self, pedido):
        if pedido is None:
            return {'status': 'consulta_filial_nao_suportada'}
        filial_pedida = pedido['filial']
        filial = self.contratos.filial
        if filial_pedida and filial_pedida.upper() != filial:
            return {'status': 'acesso_filial_negado'}
        try:
            dados = self.contratos.contar()
        except (OSError, KeyError, IndexError, TypeError, ValueError):
            return {'status': 'databricks_indisponivel'}
        quantidade = dados['linhas'][0]['quantidade']
        nome = PERFIS_DEMO[filial]
        return {
            'status': 'ok',
            'resposta': {'tipo': 'resposta', 'mensagem': f'A filial {nome} tem {quantidade} contratos registrados.'},
            'evidencias': {'gold': {'argumentos': {'ferramenta': 'contratos_gold'}, 'resultado': dados}},
        }
