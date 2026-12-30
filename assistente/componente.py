"""Empacota somente ativos públicos para a ponte bidirecional Streamlit."""
import base64
from pathlib import Path
import tempfile
import hashlib
import re

from assistente.web import ASSETS,STATIC
from fontes.previa import FILES

ARQUIVOS_PERFIL = ('perfil-filial.html', 'perfil-filial.js')

BOTOES_CARTEIRA = """<div class="acoes-carteira" role="group" aria-label="Fontes e filial">
  <button type="button" id="escopo" aria-haspopup="dialog" aria-controls="fontes">
    <svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M5 6h14v12H5zM5 10h14M10 10v8"/></svg>
    Fontes
  </button>
  <button type="button" id="trocar-filial" aria-haspopup="dialog" aria-controls="perfis-filial" hidden>
    <span id="filial-ativa"></span>
    <svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="m6 9 6 6 6-6"/></svg>
  </button>
</div>"""


def versao_componente():
    files=[Path(__file__)]+[STATIC/name for name,_ in ASSETS.values()]+[file for file,_ in FILES.values()]+[
        STATIC/name for name in ('ponte-streamlit.js', *ARQUIVOS_PERFIL)]
    key='|'.join(f'{p}:{p.stat().st_size}:{p.stat().st_mtime_ns}' for p in files)
    return hashlib.sha256(key.encode()).hexdigest()


def preparar_componente(destino=None, *, modo_filial=False, documental_filial=False):
    path=Path(destino) if destino is not None else Path(tempfile.mkdtemp(prefix='friedman-component-'))
    path.mkdir(parents=True,exist_ok=True)
    for name,mime in ASSETS.values():
        if name=='chat.html': continue
        dest=path/name;dest.parent.mkdir(parents=True,exist_ok=True)
        raw=(STATIC/name).read_bytes()
        if name.endswith(('.js','.css')): raw=raw.replace(b'/assets/',b'assets/')
        dest.write_bytes(raw)
    html=(STATIC/'chat.html').read_text(encoding='utf-8')
    if modo_filial:
        perfil_html = (STATIC/ARQUIVOS_PERFIL[0]).read_text(encoding='utf-8')
        html = html.replace('<body>', '<body class="aguardando-perfil">', 1).replace('</body>', perfil_html + '</body>', 1)
        html = re.sub(r'<button class="escopo" id="escopo"[^>]*>.*?</button>', BOTOES_CARTEIRA, html, count=1)
        html = html.replace('<script src="/chat.js" defer></script>',
                            '<script src="perfil-filial.js" defer></script>\n  <script src="/chat.js" defer></script>', 1)
        (path/ARQUIVOS_PERFIL[1]).write_bytes((STATIC/ARQUIVOS_PERFIL[1]).read_bytes())
        html = re.sub(r'<a\b[^>]*href="/(?:regras\.pdf|dados\.xlsx)"[^>]*>.*?</a>', '', html)
        sugestoes = ('<button type="button" data-pergunta="Quantos contratos há na minha filial?">'
                     'Consultar contratos da minha filial</button>')
        if documental_filial:
            sugestoes += ('<button type="button" data-pergunta="Como funciona a renegociação?">'
                          'Entender a renegociação</button>')
        html = re.sub(r'(<div class="sugestoes"[^>]*>).*?(</div>)',
                      lambda m:m[1]+sugestoes+m[2], html)
        html = html.replace(
            'Materiais disponíveis para as consultas desta demonstração.',
            'Contratos da filial no Databricks e regras gerais de crédito no PDF.' if documental_filial
            else 'Contratos da filial autorizada, consultados no Databricks.')
        html = html.replace('Friedman · PF e PJ','Friedman · Dados por filial')
        dica = 'Pergunte sobre sua filial ou as regras de crédito…' if documental_filial else 'Pergunte sobre os contratos da sua filial…'
        html = html.replace('Pergunte ao Friedman sobre a carteira ou as regras…',dica)
    else:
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
