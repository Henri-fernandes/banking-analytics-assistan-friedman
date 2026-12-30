"""Consulta agregada de leitura à Gold de crédito do Databricks."""
from base64 import b64encode
from datetime import datetime, timezone
import json
import logging
import re
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

FONTE = 'gold.credito.ft_contrato'
FONTE_FILIAL = 'gold.credito.ft_contrato_filial'
LOGGER = logging.getLogger(__name__)
SQL = f'SELECT COUNT(*) AS quantidade FROM {FONTE}'
SQL_FILIAL = f'SELECT COUNT(*) AS quantidade FROM {FONTE_FILIAL} WHERE cd_filial = :filial'
CONFIG = ('DATABRICKS_HOST', 'DATABRICKS_WAREHOUSE_ID', 'DATABRICKS_CLIENT_ID',
          'DATABRICKS_CLIENT_SECRET', 'DATABRICKS_PILOT_WORKSPACE')
UUID = re.compile(r'[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}')


def filial_valida(valor):
    return isinstance(valor, str) and re.fullmatch(r'FIL-[0-9]{3}', valor) is not None


def validar_databricks(config):
    modo_filial = config.get('DATABRICKS_FILIAL_MODE', False)
    if type(modo_filial) is not bool or (modo_filial and not all(k in config for k in CONFIG)):
        raise ValueError('configuracao_nuvem_incompleta: configure o modo por filial do Databricks.')
    if not any(k in config for k in CONFIG):
        return
    if any(not isinstance(config.get(k), str) or not config[k].strip() for k in CONFIG):
        raise ValueError('configuracao_nuvem_incompleta: configure os cinco campos do Databricks.')
    if not re.fullmatch(r'https://[a-z0-9-]+[.]cloud[.]databricks[.]com/?', config['DATABRICKS_HOST']):
        raise ValueError('configuracao_nuvem_incompleta: host Databricks inválido.')
    if not re.fullmatch(r'[a-f0-9]{16}', config['DATABRICKS_WAREHOUSE_ID']):
        raise ValueError('configuracao_nuvem_incompleta: identificador do warehouse inválido.')


class SemRedirecionamento(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class ContratosDatabricks:
    def __init__(self, config, *, filial=None):
        validar_databricks(config)
        if (config.get('DATABRICKS_FILIAL_MODE', False) or filial is not None) and not filial_valida(filial):
            raise ValueError('acesso_negado: filial inválida')
        self.filial = filial
        self.host = config['DATABRICKS_HOST'].rstrip('/')
        self.warehouse = config['DATABRICKS_WAREHOUSE_ID']
        client_id, secret = config['DATABRICKS_CLIENT_ID'], config['DATABRICKS_CLIENT_SECRET']
        if filial is not None:
            sufixo = filial.replace('-', '_')
            client_id = config.get(f'DATABRICKS_CLIENT_ID_{sufixo}')
            secret = config.get(f'DATABRICKS_CLIENT_SECRET_{sufixo}')
            if (not isinstance(client_id, str) or not UUID.fullmatch(client_id)
                    or client_id == config['DATABRICKS_CLIENT_ID']
                    or not isinstance(secret, str) or not secret.strip()):
                raise ValueError('configuracao_nuvem_incompleta: credencial própria da filial obrigatória.')
            if sum(valor == client_id for chave, valor in config.items()
                   if chave.startswith('DATABRICKS_CLIENT_ID_FIL_')) != 1:
                raise ValueError('configuracao_nuvem_incompleta: credencial compartilhada entre filiais.')
        credencial = client_id + ':' + secret
        self._basic = b64encode(credencial.encode()).decode()

    def _post(self, path, dados, headers, timeout):
        requisicao = Request(self.host + path, data=dados, headers=headers)
        etapa = 'oauth' if path == '/oidc/v1/token' else 'sql'
        try:
            with build_opener(SemRedirecionamento()).open(requisicao, timeout=timeout) as resposta:
                return json.loads(resposta.read(65_536))
        except HTTPError as erro:
            LOGGER.warning('databricks_gold etapa=%s falha=http codigo=%d', etapa, erro.code)
            raise
        except OSError:
            LOGGER.warning('databricks_gold etapa=%s falha=transporte', etapa)
            raise
        except ValueError:
            LOGGER.warning('databricks_gold etapa=%s falha=resposta_invalida', etapa)
            raise

    def contar(self):
        token = self._post('/oidc/v1/token',
                           urlencode({'grant_type':'client_credentials','scope':'sql:restricted-query'}).encode(),
                           {'Authorization':'Basic ' + self._basic,
                            'Content-Type':'application/x-www-form-urlencoded'}, 5)['access_token']
        corpo = {'warehouse_id': self.warehouse, 'statement': SQL,
                 'wait_timeout':'20s', 'on_wait_timeout':'CANCEL',
                 'format':'JSON_ARRAY', 'disposition':'INLINE'}
        fonte, filtros = FONTE, {}
        if self.filial is not None:
            fonte, filtros = FONTE_FILIAL, {'filial': self.filial}
            corpo['statement'] = SQL_FILIAL
            corpo['parameters'] = [{'name': 'filial', 'value': self.filial, 'type': 'STRING'}]
        resposta = self._post('/api/2.0/sql/statements', json.dumps(corpo).encode(),
                              {'Authorization':'Bearer ' + token, 'Content-Type':'application/json'}, 25)
        if resposta['status']['state'] != 'SUCCEEDED':
            LOGGER.warning('databricks_gold etapa=sql falha=consulta_nao_concluida')
            raise ValueError('consulta Databricks não concluída')
        matriz = resposta['result']['data_array']
        if (len(matriz) != 1 or len(matriz[0]) != 1 or not isinstance(matriz[0][0], str)
                or not re.fullmatch(r'[0-9]{1,19}', matriz[0][0])):
            raise ValueError('contagem Databricks inválida')
        return {'status':'ok','fonte':fonte,'filtros':filtros,
                'consultado_em':datetime.now(timezone.utc).isoformat(timespec='seconds'),
                'linhas':[{'quantidade':int(matriz[0][0])}]}
