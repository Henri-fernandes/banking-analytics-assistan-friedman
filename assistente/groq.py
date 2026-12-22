"""Provedor de reserva para a conversa financeira."""
import json
import logging
import time
import urllib.error
import urllib.request

from assistente.gemini import Gemini, SemRedirecionamento
from assistente.limites import verificar_cota, erro_http


MODELO = 'openai/gpt-oss-20b'
URL = 'https://api.groq.com/openai/v1/chat/completions'
LOGGER = logging.getLogger(__name__)


def mensagens_groq(contents, instrucao):
    mensagens = [{'role': 'system', 'content': instrucao}]
    pendentes = []
    for turno in contents:
        partes = turno['parts']
        chamadas = [p['functionCall'] for p in partes if 'functionCall' in p]
        respostas = [p['functionResponse'] for p in partes if 'functionResponse' in p]
        texto = ''.join(p.get('text', '') for p in partes if not p.get('thought'))
        if chamadas:
            chamadas_groq = []
            for chamada in chamadas:
                identificador = f'call_{len(mensagens)}_{len(chamadas_groq)}'
                chamadas_groq.append({'id': identificador, 'type': 'function',
                    'function': {'name': chamada['name'], 'arguments': json.dumps(chamada.get('args', {}))}})
                pendentes.append((identificador, chamada['name']))
            mensagens.append({'role': 'assistant', 'content': texto or None, 'tool_calls': chamadas_groq})
        elif respostas:
            if [r['name'] for r in respostas] != [nome for _, nome in pendentes]:
                raise ValueError('resposta_modelo_invalida: histórico de ferramentas incompatível')
            for resposta, (identificador, _) in zip(respostas, pendentes):
                mensagens.append({'role': 'tool', 'tool_call_id': identificador,
                    'content': json.dumps(resposta['response'], ensure_ascii=False)})
            pendentes.clear()
        elif texto:
            mensagens.append({'role': 'assistant' if turno['role'] == 'model' else 'user', 'content': texto})
    return mensagens


class Groq:
    def __init__(self, chave):
        self.chave = chave
        self.uso = {}
        self.modelo_efetivo = MODELO

    def gerar(self, contents, declaracoes, instrucao, timeout, finalizar=False):
        identificador = verificar_cota('groq', self.chave)
        payload = {'model': MODELO, 'messages': mensagens_groq(contents, instrucao),
                   'temperature': 0, 'max_completion_tokens': 2048}
        if not finalizar:
            payload.update(tools=[{'type': 'function', 'function': d} for d in declaracoes], tool_choice='auto')
        request = urllib.request.Request(URL, data=json.dumps(payload).encode(),
            headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + self.chave})
        self.uso = {}
        try:
            with urllib.request.build_opener(SemRedirecionamento()).open(request, timeout=timeout) as response:
                raw = response.read(1_000_001)
        except urllib.error.HTTPError as exc:
            LOGGER.warning('groq_reserva_falha http=%d', exc.code)
            codigo = erro_http(identificador, exc)
            exc.close()
            raise ValueError(codigo + ': provedor de reserva indisponível') from None
        except OSError as exc:
            causa = exc.reason if isinstance(exc, urllib.error.URLError) else exc
            motivo = 'tempo_excedido' if isinstance(causa, TimeoutError) else 'falha_rede'
            LOGGER.warning('groq_reserva_falha motivo=%s', motivo)
            raise ValueError('tempo_modelo_excedido: tempo excedido' if motivo=='tempo_excedido'
                             else 'falha_rede: erro de conexão') from None
        try:
            if len(raw) > 1_000_000:
                raise ValueError()
            resultado = json.loads(raw)
            escolha = resultado['choices'][0]
            mensagem = escolha['message']
            chamadas = mensagem.get('tool_calls') or []
            if chamadas and not finalizar and escolha['finish_reason'] == 'tool_calls':
                partes = [{'functionCall': {'name': c['function']['name'],
                           'args': json.loads(c['function']['arguments'])}} for c in chamadas]
            elif not chamadas and escolha['finish_reason'] == 'stop' and isinstance(mensagem.get('content'), str):
                partes = [{'text': mensagem['content']}]
            else:
                raise ValueError()
            uso = resultado.get('usage') or {}
            self.uso = {destino: uso[origem] for origem, destino in (
                ('prompt_tokens', 'promptTokenCount'), ('completion_tokens', 'candidatesTokenCount'),
                ('total_tokens', 'totalTokenCount')) if type(uso.get(origem)) is int}
            return {'role': 'model', 'parts': partes}
        except (KeyError, IndexError, AttributeError, TypeError, ValueError):
            raise ValueError('resposta_modelo_invalida: resposta do provedor de reserva inválida') from None


class GeminiComReserva(Gemini):
    def __init__(self, chave_groq, **kwargs):
        super().__init__(**kwargs)
        self.reserva = Groq(chave_groq)

    def gerar(self, contents, declaracoes, instrucao, timeout=20, finalizar=False):
        from assistente.gemini import MODELO as MODELO_GEMINI

        inicio = time.monotonic()
        self.modelo_efetivo = MODELO_GEMINI
        self.uso = {}
        try:
            return super().gerar(contents, declaracoes, instrucao, timeout=min(timeout, 12), finalizar=finalizar)
        except ValueError as exc:
            restante = timeout - (time.monotonic() - inicio)
            if not str(exc).startswith(('modelo_indisponivel:', 'tempo_modelo_excedido:', 'falha_rede:')) or restante <= 0.5:
                raise
        self.modelo_efetivo = self.reserva.modelo_efetivo
        resposta = self.reserva.gerar(contents, declaracoes, instrucao, restante, finalizar=finalizar)
        self.uso = self.reserva.uso
        LOGGER.warning('groq_reserva_ok modelo=%s', self.modelo_efetivo)
        return resposta
