"""Comandos locais; a chave é configurada diretamente no terminal do autor."""
import argparse
import sys

def main(argv=None):
    parser=argparse.ArgumentParser(description='Assistente local de crédito')
    parser.add_argument('acao',choices=['configurar','conversar','servir','fila','worker','mcp'])
    parser.add_argument('--json',action='store_true',help='Exibe resposta estruturada, resultados e rastros de execução')
    parser.add_argument('--porta',type=int,default=8501,help='Porta da prévia de chat local')
    parser.add_argument('--metodo-busca',choices=['textual','semantica','hibrida'],default='textual')
    parser.add_argument('--qdrant-local',action='store_true',help='Índice Qdrant reconstruível em memória')
    parser.add_argument('--rerank',action='store_true',help='Reordena trechos com cross-encoder local preparado')
    parser.add_argument('--tarefa',choices=['avaliar_fontes','reindexar_regras','limpar_memorias'],default='avaliar_fontes')
    parser.add_argument('--chave',help='Chave idempotente da tarefa administrativa')
    parser.add_argument('--uma',action='store_true',help='Processa no máximo uma tarefa e encerra')
    args=parser.parse_args(argv)
    try:
        if args.acao=='mcp':
            from assistente.mcp_server import criar_mcp
            criar_mcp().run(transport='stdio')
        elif args.acao in ('fila','worker'):
            from assistente.fila import FilaLocal,handlers_locais
            import json,time
            from datetime import date
            queue=FilaLocal()
            if args.acao=='fila':
                key=args.chave or args.tarefa+':'+date.today().isoformat()
                print(json.dumps({'job_id':queue.adicionar(args.tarefa,{},chave=key)},ensure_ascii=False))
            else:
                handlers=handlers_locais()
                while True:
                    done=queue.executar_um(handlers)
                    if args.uma:
                        print(json.dumps({'processado':done}));break
                    if not done: time.sleep(1)
        elif args.acao=='configurar':
            from assistente.gemini import configurar
            configurar();print('Chave salva no .env local, ignorado pelo Git. Nenhuma chamada foi realizada.')
        elif args.acao=='servir':
            from assistente.web import servir
            servir(args.porta,metodo_busca=args.metodo_busca,qdrant_local=args.qdrant_local,rerank=args.rerank)
        else:
            from assistente.conversa import terminal
            return terminal(detalhes=args.json,metodo_busca=args.metodo_busca,qdrant_local=args.qdrant_local,rerank=args.rerank)
    except (ValueError,OSError) as exc:
        print(str(exc));return 2
    return 0

if __name__=='__main__':
    if hasattr(sys.stdout,'reconfigure'): sys.stdout.reconfigure(encoding='utf-8')
    raise SystemExit(main())
