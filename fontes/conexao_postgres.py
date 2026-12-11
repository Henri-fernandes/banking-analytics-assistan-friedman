"""Validação compartilhada de conexão PostgreSQL; sem opções implícitas na URI."""
from pathlib import Path
import re
import ssl
from urllib.parse import urlsplit


def certificado_tls(certificado=None):
    if certificado is None: return 'system'
    try:
        path=Path(certificado).resolve(strict=True)
        ssl.create_default_context(cafile=str(path))
        return str(path)
    except (OSError,ValueError,RuntimeError):
        raise ValueError('postgres_certificado_invalido: certificado CA ausente ou ilegível') from None


def parametros_postgres(dsn,papel='friedman_app'):
    if not isinstance(dsn,str) or not dsn.startswith(('postgres://','postgresql://')):
        raise ValueError('configuracao_nuvem_incompleta: URL PostgreSQL obrigatória')
    if papel not in ('friedman_app','friedman_indexador'):
        raise ValueError('configuracao_nuvem_incompleta: papel limitado não permitido')
    try:
        from psycopg.conninfo import conninfo_to_dict
        url=urlsplit(dsn)
        if url.query or url.fragment: raise ValueError()
        params=conninfo_to_dict(dsn)
        if set(params)-{'host','port','user','password','dbname'}: raise ValueError()
        if not re.fullmatch(re.escape(papel)+r'(?:\.[a-z0-9]+)?',params.get('user','')): raise ValueError()
        if not re.fullmatch(r'[a-zA-Z0-9.-]+',params.get('host','')): raise ValueError()
        if not params.get('password') or not params.get('dbname'): raise ValueError()
        params.setdefault('port','5432')
        if not params['port'].isdigit() or not 1<=int(params['port'])<=65535: raise ValueError()
    except (ValueError,ImportError):
        raise ValueError('configuracao_nuvem_incompleta: use o papel limitado '+papel) from None
    except Exception:
        raise ValueError('configuracao_nuvem_incompleta: URL PostgreSQL inválida') from None
    return params
