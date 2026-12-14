"""Preparação offline de OIDC nativo; arquivos reais ficam fora do Git."""
import json
import os
from pathlib import Path
import re
import secrets
import sys
import tempfile
import tomllib
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT/'.tools/segredos/login-google.json'
METADATA = 'https://accounts.google.com/.well-known/openid-configuration'
LOCAL = 'http://localhost:8501/oauth2callback'
CAMPOS = {'client_id', 'client_secret', 'redirect_uris', 'email', 'workspace',
          'cookie_secret', 'session_secret'}
OPCIONAIS = {'session_secret_previous'}


def _cliente(web):
    if not isinstance(web, dict): raise ValueError('login_invalido: use o JSON de um cliente OAuth Web')
    cid, secret, uris = (web.get(k) for k in ('client_id', 'client_secret', 'redirect_uris'))
    if not isinstance(cid, str) or not re.fullmatch(r'[0-9]+-[A-Za-z0-9_-]+\.apps\.googleusercontent\.com', cid):
        raise ValueError('login_invalido: Client ID Web inválido')
    if not isinstance(secret, str) or not 8 <= len(secret) <= 4096 or any(not 33 <= ord(c) <= 126 for c in secret):
        raise ValueError('login_invalido: Client Secret inválido')
    if (not isinstance(uris, list) or not 1 <= len(uris) <= 100
            or any(not isinstance(uri, str) or not 1 <= len(uri) <= 2048 for uri in uris)):
        raise ValueError('login_invalido: registre ao menos uma URI de redirecionamento no Google')
    return {'client_id': cid, 'client_secret': secret, 'redirect_uris': list(dict.fromkeys(uris))}


def _validar(config):
    if not isinstance(config, dict) or not CAMPOS <= set(config) or set(config)-CAMPOS-OPCIONAIS:
        raise ValueError('login_invalido: configuração privada inválida')
    web = _cliente(config)
    email, scope = config['email'], config['workspace']
    if not isinstance(email, str) or len(email) > 254 or not re.fullmatch(r'[A-Za-z0-9.!#$%&\x27*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?\.[A-Za-z]{2,}', email):
        raise ValueError('login_invalido: informe o e-mail exato da conta que terá acesso')
    if not isinstance(scope, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,99}', scope):
        raise ValueError('login_invalido: workspace inválido')
    keys=('cookie_secret','session_secret')+tuple(k for k in OPCIONAIS if k in config)
    for key in keys:
        if not isinstance(config[key], str) or not re.fullmatch(r'[A-Za-z0-9_-]{43,128}', config[key]):
            raise ValueError('login_invalido: configuração de identidade inválida; restaure o arquivo privado')
    if len({config[k] for k in keys})!=len(keys):
        raise ValueError('login_invalido: os segredos de identidade devem ser diferentes')
    return {**config, **web}


def carregar(caminho=CONFIG):
    try: return _validar(json.loads(Path(caminho).read_text(encoding='utf-8')))
    except (ValueError, OSError, UnicodeError):
        raise ValueError('login_invalido: configuração ausente ou ilegível; use configurar-login ou restaure o arquivo privado') from None


def _gravar(path, text, atualizar=True):
    path = Path(path)
    temporary = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix='login-', suffix='.tmp', dir=path.parent)
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        if atualizar:
            os.replace(temporary, path)
        else:
            # Mesmo filesystem: publica arquivo completo sem substituir um
            # destino criado por outro processo entre a leitura e a gravação.
            os.link(temporary, path)
    except OSError:
        raise ValueError('login_gravacao_indisponivel: não foi possível salvar o arquivo privado') from None
    finally:
        if temporary: Path(temporary).unlink(missing_ok=True)


def importar(origem, email, workspace='demonstracao', *, caminho=CONFIG, atualizar=False):
    path = Path(caminho)
    if path.exists() and not atualizar:
        raise ValueError('ja_configurado: use --atualizar para corrigir o login')
    old = carregar(path) if path.exists() else {}
    try:
        # Limite antes de decodificar; não reproduzir o conteúdo em erros.
        with Path(origem).open('rb') as stream: raw = stream.read(65537)
        if len(raw) > 65536: raise ValueError()
        document = json.loads(raw.decode('utf-8-sig'))
        if not isinstance(document, dict) or set(document) != {'web'}: raise ValueError()
    except (ValueError, OSError, UnicodeError, TypeError):
        raise ValueError('login_invalido: selecione o JSON baixado do cliente OAuth Web') from None
    config = _validar({**_cliente(document['web']), 'email': email, 'workspace': workspace,
        'cookie_secret': old.get('cookie_secret') or secrets.token_urlsafe(48),
        'session_secret': old.get('session_secret') or secrets.token_urlsafe(48),
        **({k:old[k] for k in OPCIONAIS if k in old})})
    _gravar(path, json.dumps(config, ensure_ascii=False, indent=2)+'\n', atualizar=bool(old))


def _callback(uri, registrados):
    try:
        url = urlsplit(uri)
        allowed = (uri == LOCAL or
            (url.scheme == 'https' and re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.streamlit\.app', url.hostname or '')
             and url.port is None and not url.username and not url.password
             and url.path == '/oauth2callback' and not url.query and not url.fragment))
    except (ValueError, TypeError): allowed = False
    if not allowed or uri not in registrados:
        raise ValueError('login_callback_invalido: registre a URI exata local ou Streamlit no cliente Google e atualize o JSON')
    return uri


def adicionar_callback(uri, *, caminho=CONFIG):
    """Registra confirmação local do operador, sem editar o cadastro Google."""
    config = carregar(caminho)
    _callback(uri, [uri])
    config['redirect_uris'] = list(dict.fromkeys(config['redirect_uris']+[uri]))
    _validar(config)
    _gravar(caminho, json.dumps(config, ensure_ascii=False, indent=2)+'\n')


def montar_segredos(login, redirect, *, gemini, gratuito, postgres, langfuse):
    from assistente.configuracao_langfuse import validar as validar_langfuse
    from assistente.configuracao_postgres import validar as validar_postgres
    from assistente.preparacao_postgres import url_runtime
    from assistente.nuvem import validar_configuracao
    login = _validar(login)
    redirect = _callback(redirect, login['redirect_uris'])
    pg = validar_postgres(postgres)
    if not pg['user'].startswith('friedman_app.'):
        raise ValueError('login_runtime_invalido: a implantação exige o papel limitado friedman_app')
    config = validar_configuracao({**validar_langfuse(langfuse),
        'GEMINI_API_KEY': gemini, 'GEMINI_FREE_TIER_CONFIRMED': gratuito,
        'DATABASE_URL': url_runtime(pg), 'DATABASE_SSLROOTCERT': 'deploy/supabase-ca.crt',
        'VECTOR_BACKEND': 'pgvector', 'SESSION_SECRET': login['session_secret'],
        **({'SESSION_SECRET_PREVIOUS':login['session_secret_previous']}
           if 'session_secret_previous' in login else {})})
    auth = {'redirect_uri': redirect, 'cookie_secret': login['cookie_secret'],
            'client_id': login['client_id'], 'client_secret': login['client_secret'],
            'server_metadata_url': METADATA}
    sections = [('auth', auth), ('friedman', config),
                ('autorizacao', {'emissor': 'https://accounts.google.com', 'administradores': [login['email']]}),
                ('autorizacao.usuarios', {login['email']: login['workspace']})]
    # JSON strings/booleans/arrays are also TOML values for these fixed fields.
    content = '\n\n'.join('['+name+']\n'+'\n'.join(
        json.dumps(key)+' = '+json.dumps(value, ensure_ascii=False) for key, value in values.items())
        for name, values in sections)+'\n'
    tomllib.loads(content)
    return content


def salvar_segredos(content, caminho):
    try: tomllib.loads(content)
    except (ValueError, TypeError): raise ValueError('login_invalido: exportação TOML inválida') from None
    _gravar(caminho, content)


def configurar(atualizar=False):
    if not sys.stdin.isatty(): raise ValueError('terminal_interativo_obrigatorio: use o terminal do VS Code')
    if CONFIG.exists() and not atualizar: raise ValueError('ja_configurado: use --atualizar para corrigir o login')
    old = carregar() if CONFIG.exists() else {}
    origem = input('Caminho do JSON OAuth Web baixado do Google (não cole seu conteúdo): ').strip().strip('"')
    email = input('E-mail exato autorizado (Enter mantém o atual): ').strip() or old.get('email', '')
    workspace = input('Workspace [demonstracao; Enter mantém o atual]: ').strip() or old.get('workspace', 'demonstracao')
    importar(origem, email, workspace, atualizar=atualizar)


def exportar(redirect=LOCAL):
    from assistente.configuracao_langfuse import carregar as langfuse
    from assistente.configuracao_postgres import carregar as postgres
    from assistente.gemini import Gemini
    login = carregar()
    model = Gemini()  # carrega e valida a configuração, sem chamada de inferência
    content = montar_segredos(login, redirect, gemini=model.chave, gratuito=True,
        postgres=postgres(ROOT/'.tools/segredos/postgres-runtime.json'), langfuse=langfuse())
    nome = 'streamlit-local.toml' if redirect == LOCAL else 'streamlit-cloud.toml'
    destino = CONFIG.parent/nome
    salvar_segredos(content, destino)
    return '.tools/segredos/'+nome
