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
LOGGER = logging.getLogger(__name__)
SQL = f'SELECT COUNT(*) AS quantidade FROM {FONTE}'
CONFIG = ('DATABRICKS_HOST', 'DATABRICKS_WAREHOUSE_ID', 'DATABRICKS_CLIENT_ID',
          'DATABRICKS_CLIENT_SECRET', 'DATABRICKS_PILOT_WORKSPACE')


def validar_databricks(config):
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
    def __init__(self, config):
        validar_databricks(config)
        self.host = config['DATABRICKS_HOST'].rstrip('/')
        self.warehouse = config['DATABRICKS_WAREHOUSE_ID']
        credencial = config['DATABRICKS_CLIENT_ID'] + ':' + config['DATABRICKS_CLIENT_SECRET']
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
        resposta = self._post('/api/2.0/sql/statements', json.dumps(corpo).encode(),
                              {'Authorization':'Bearer ' + token, 'Content-Type':'application/json'}, 25)
        if resposta['status']['state'] != 'SUCCEEDED':
            LOGGER.warning('databricks_gold etapa=sql falha=consulta_nao_concluida')
            raise ValueError('consulta Databricks não concluída')
        matriz = resposta['result']['data_array']
        if (len(matriz) != 1 or len(matriz[0]) != 1 or not isinstance(matriz[0][0], str)
                or not re.fullmatch(r'[0-9]{1,19}', matriz[0][0])):
            raise ValueError('contagem Databricks inválida')
        return {'status':'ok','fonte':FONTE,'filtros':{},
                'consultado_em':datetime.now(timezone.utc).isoformat(timespec='seconds'),
                'linhas':[{'quantidade':int(matriz[0][0])}]}
