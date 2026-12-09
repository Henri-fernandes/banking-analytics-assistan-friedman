"""Comandos locais; a chave é configurada diretamente no terminal do autor."""
import argparse
import sys

def main(argv=None):
    parser=argparse.ArgumentParser(description='Assistente local de crédito')
    parser.add_argument('acao',choices=['configurar','configurar-langfuse','testar-langfuse','configurar-postgres','testar-postgres','preparar-postgres','conversar','servir','fila','worker','mcp'])
    parser.add_argument('--json',action='store_true',help='Exibe resposta estruturada, resultados e rastros de execução')
    parser.add_argument('--porta',type=int,default=8501,help='Porta da prévia de chat local')
    parser.add_argument('--metodo-busca',choices=['textual','semantica','hibrida'],default='textual')
    parser.add_argument('--qdrant-local',action='store_true',help='Índice Qdrant reconstruível em memória')
    parser.add_argument('--rerank',action='store_true',help='Reordena trechos com cross-encoder local preparado')
    parser.add_argument('--tarefa',choices=['avaliar_fontes','reindexar_regras','limpar_memorias'],default='avaliar_fontes')
    parser.add_argument('--chave',help='Chave idempotente da tarefa administrativa')
    parser.add_argument('--uma',action='store_true',help='Processa no máximo uma tarefa e encerra')
    parser.add_argument('--atualizar',action='store_true',help='Atualiza configuração privada existente com entrada oculta')
    parser.add_argument('--certificado',help='Arquivo CA do Supabase para testar-postgres com verificação TLS completa')
    parser.add_argument('--renovar-senha',action='store_true',help='Renova a credencial privada do runtime em preparar-postgres')
    args=parser.parse_args(argv)
    try:
        if args.acao=='preparar-postgres':
            from assistente.configuracao_postgres import carregar,ROOT
            from assistente.preparacao_postgres import preparar
            import json
            if not args.certificado: raise ValueError('postgres_certificado_invalido: informe --certificado com a CA do Supabase')
            result=preparar(carregar(),args.certificado,renovar=args.renovar_senha)
            path=ROOT/'.tools/nuvem-v3/postgres-preparacao.json';path.parent.mkdir(parents=True,exist_ok=True)
            path.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
            print(json.dumps(result,ensure_ascii=False,indent=2))
        elif args.acao in ('configurar-postgres','testar-postgres'):
            from assistente.configuracao_postgres import configurar,carregar,verificar,ROOT
            if args.acao=='configurar-postgres':
                configurar(atualizar=args.atualizar);print('Configuração privada salva em .tools/segredos/postgres-admin.json, ignorada pelo Git. Nenhuma conexão foi feita.')
            else:
                import json
                result=verificar(carregar(),certificado=args.certificado)
                path=ROOT/'.tools/nuvem-v3/postgres-conexao.json';path.parent.mkdir(parents=True,exist_ok=True)
                path.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
                print(json.dumps(result,ensure_ascii=False,indent=2))
        elif args.acao in ('configurar-langfuse','testar-langfuse'):
            from assistente.configuracao_langfuse import configurar,carregar,verificar,ROOT
            if args.acao=='configurar-langfuse':
                configurar(atualizar=args.atualizar);print('Configuração privada salva em .tools/segredos/langfuse.json, ignorada pelo Git. Nenhuma chamada foi feita.')
            else:
                import json
                result=verificar(carregar())
                path=ROOT/'.tools/nuvem-v3/langfuse-conexao.json';path.parent.mkdir(parents=True,exist_ok=True)
                path.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
                print(json.dumps(result,ensure_ascii=False,indent=2))
        elif args.acao=='mcp':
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
