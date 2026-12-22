"""Espera compartilhada por provedor e credencial dentro de um processo."""
from email.utils import parsedate_to_datetime
from hashlib import sha256
from threading import Lock
import time


_esperas = {}
_lock = Lock()


def verificar_cota(provedor, chave):
    identificador = (provedor, sha256(chave.encode()).digest())
    with _lock:
        agora = time.monotonic()
        for item in list(_esperas):
            if _esperas[item] <= agora:
                del _esperas[item]
        if identificador in _esperas:
            raise ValueError('cota_esgotada: aguarde antes de tentar novamente')
    return identificador


def erro_http(identificador, erro):
    if erro.code != 429:
        return {400:'requisicao_modelo_invalida', 401:'credencial_invalida',
                403:'acesso_modelo_negado', 408:'tempo_modelo_excedido',
                504:'tempo_modelo_excedido'}.get(erro.code, 'modelo_indisponivel')
    valor = (erro.headers or {}).get('Retry-After', '').strip()
    try:
        segundos = int(valor) if valor.isdigit() else parsedate_to_datetime(valor).timestamp()-time.time()
    except (ValueError, TypeError, OverflowError, OSError):
        segundos = 30  # Pausa local, sem presumir o horário de renovação.
    with _lock:
        fim = time.monotonic() + max(1, min(segundos, 86400))
        _esperas[identificador] = max(fim, _esperas.get(identificador, 0))
    return 'cota_esgotada'
