"""Move um namespace de histórico numa transação já aberta pelo armazenamento."""
import json
import math
import re
import time

from assistente.historico import RETENCAO,ID_CONVERSA,validar
from assistente.memoria import PREFERENCIAS

MAX_LINHAS=500
MAX_CARACTERES=5_000_000  # No máximo ~20 MiB de texto UTF-8 antes da decodificação.
CAMPOS={
    'sessoes':('atualizado','conteudo'),
    'conversas':('id','atualizado','titulo','conteudo'),
    'requisicoes':('conversa','id','assinatura','atualizado','resposta'),
    'preferencias':('nome','valor','expira'),
}


def _validar_linha(tabela,campos,row,agora):
    data=dict(zip(campos,row))
    clock=data.get('atualizado',data.get('expira'))
    if type(clock) not in (int,float) or not math.isfinite(clock) or clock<0:
        raise ValueError('Data inválida')
    if clock<(agora if tabela=='preferencias' else agora-RETENCAO):return False
    if tabela in ('sessoes','conversas'):
        if not isinstance(data['conteudo'],str) or len(data['conteudo'])>2_000_000:raise ValueError()
        state=validar(json.loads(data['conteudo']))
        if tabela=='conversas' and (not re.fullmatch(ID_CONVERSA,data['id'])
                or state.get('conversa_id',data['id'])!=data['id']):raise ValueError()
    elif tabela=='requisicoes':
        if (not re.fullmatch(ID_CONVERSA,data['conversa'])
                or not re.fullmatch(r'[A-Za-z0-9_-]{16,64}',data['id'])
                or not re.fullmatch(r'[0-9a-f]{64}',data['assinatura'])
                or not isinstance(data['resposta'],str) or len(data['resposta'])>2_000_000):raise ValueError()
        response=json.loads(data['resposta'])
        if (not isinstance(response,dict) or not isinstance(response.get('mensagem'),str)
                or response.get('conversa_id')!=data['conversa']):raise ValueError()
    elif data['nome'] not in PREFERENCIAS or data['valor'] not in PREFERENCIAS[data['nome']]:
        raise ValueError('Preferência inválida')
    return True


def _remover_origem(conn,key):
    for tabela in CAMPOS:
        conn.execute(f'DELETE FROM {tabela} WHERE chave=?',(key,))


def migrar(conn,origem,destino,definir_identidade,bloquear):
    # Identificadores e nomes de tabela nunca vêm do modelo ou do iframe.
    for key in sorted((origem,destino)):bloquear(conn,key)
    definir_identidade(conn,origem)
    linhas=caracteres=0
    for tabela,campos in CAMPOS.items():
        textos=[c for c in campos if c not in ('atualizado','expira')]
        tamanho='+'.join('COALESCE(length('+c+'),0)' for c in textos)
        count,size=conn.execute(f'SELECT count(*),COALESCE(sum({tamanho}),0) FROM {tabela} WHERE chave=?',(origem,)).fetchone()
        linhas+=count;caracteres+=size
        if linhas>MAX_LINHAS or caracteres>MAX_CARACTERES:raise ValueError('Limite de migração')
    snapshot={}
    agora=time.time()
    for tabela,campos in CAMPOS.items():
        rows=conn.execute(f'SELECT {",".join(campos)} FROM {tabela} WHERE chave=?',(origem,)).fetchall()
        snapshot[tabela]=[row for row in rows if _validar_linha(tabela,campos,row,agora)]
    counts={t:len(rows) for t,rows in snapshot.items()}
    if any(counts.values()):
        definir_identidade(conn,destino)
        for tabela in CAMPOS:
            if conn.execute(f'SELECT count(*) FROM {tabela} WHERE chave=?',(destino,)).fetchone()[0]:
                raise ValueError('Destino de migração ocupado')
        for tabela,rows in snapshot.items():
            fields=('chave',)+CAMPOS[tabela]
            placeholders=','.join('?' for _ in fields)
            # Até 896 parâmetros por lote: reduz roundtrips e respeita até
            # instalações SQLite com o limite histórico de 999 parâmetros.
            for start in range(0,len(rows),128):
                lote=rows[start:start+128]
                values=','.join('('+placeholders+')' for _ in lote)
                args=tuple(value for row in lote for value in (destino,*row))
                conn.execute(f'INSERT INTO {tabela} ({",".join(fields)}) VALUES {values}',args)
    definir_identidade(conn,origem)
    _remover_origem(conn,origem)
    definir_identidade(conn,destino)
    return {'status':'migrado' if any(counts.values()) else 'sem_origem','registros':counts}
