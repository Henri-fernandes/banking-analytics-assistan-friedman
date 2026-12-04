"""Empacota somente ativos públicos para a ponte bidirecional Streamlit."""
import base64
from pathlib import Path
import tempfile
import hashlib

from assistente.web import ASSETS,STATIC
from fontes.previa import FILES


def versao_componente():
    files=[Path(__file__)]+[STATIC/name for name,_ in ASSETS.values()]+[file for file,_ in FILES.values()]+[STATIC/'ponte-streamlit.js']
    key='|'.join(f'{p}:{p.stat().st_size}:{p.stat().st_mtime_ns}' for p in files)
    return hashlib.sha256(key.encode()).hexdigest()


def preparar_componente(destino=None):
    path=Path(destino) if destino is not None else Path(tempfile.mkdtemp(prefix='friedman-component-'))
    path.mkdir(parents=True,exist_ok=True)
    for name,mime in ASSETS.values():
        if name=='chat.html': continue
        dest=path/name;dest.parent.mkdir(parents=True,exist_ok=True)
        raw=(STATIC/name).read_bytes()
        if name.endswith(('.js','.css')): raw=raw.replace(b'/assets/',b'assets/')
        dest.write_bytes(raw)
    html=(STATIC/'chat.html').read_text(encoding='utf-8')
    for url,(file,mime) in FILES.items():
        uri='data:'+mime+';base64,'+base64.b64encode(file.read_bytes()).decode()
        attrs='href="'+uri+'"'
        if mime.startswith('application/pdf'): attrs+=' download="'+file.name+'"'
        html=html.replace('href="'+url+'"',attrs)
    html=html.replace('src="/','src="').replace('href="/','href="')
    html=html.replace('<script src="formatacao.js"','<script src="ponte-streamlit.js"></script>\n  <script src="formatacao.js"',1)
    (path/'index.html').write_text(html,encoding='utf-8')
    (path/'ponte-streamlit.js').write_bytes((STATIC/'ponte-streamlit.js').read_bytes())
    return path
