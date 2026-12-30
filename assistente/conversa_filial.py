"""Fluxo de contagem da Gold para sessões com uma filial autorizada."""
import re


PERGUNTA = re.compile(
    r'quantos contratos (?:temos|há|existem) (?:'
    r'na gold (?:de crédito )?do databricks|na minha filial|na filial (?P<filial>FIL-[0-9]{3}))'
    r'[?.!]?', re.I,
)


class ConversaFilial:
    def __init__(self, contratos):
        self.contratos = contratos

    def exportar_estado(self):
        # A interface guarda as mensagens por filial. O piloto não usa estado de modelo.
        return None

    def perguntar(self, pergunta):
        pedido = PERGUNTA.fullmatch(pergunta.strip())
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
        return {
            'status': 'ok',
            'resposta': {'tipo': 'resposta', 'mensagem': f'Contratos na filial {filial}: {quantidade}.'},
            'evidencias': {'gold': {'argumentos': {'ferramenta': 'contratos_gold'}, 'resultado': dados}},
        }
