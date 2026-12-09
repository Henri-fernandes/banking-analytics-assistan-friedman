# Banking Analytics Assistant

Assistente conversacional para análise de crédito de clientes PF e PJ. Consulta dados de carteira em uma planilha, recupera regras de um PDF e apresenta respostas, tabelas e gráficos na conversa.

A versão atual funciona localmente com Python e uma interface em HTML, CSS e JavaScript. A geração de respostas utiliza a API do Gemini. Autenticação e publicação da aplicação na nuvem são etapas pendentes.

A interface Friedman reúne a conversa, os gráficos e o acesso aos materiais em um ambiente com menu lateral e mascote animado. O histórico lateral permite buscar e reabrir conversas separadas; o movimento pode ser pausado. Os recursos visuais são servidos pela própria aplicação, sem fontes ou bibliotecas externas.

## Funcionalidades

- Consultas de saldo, inadimplência, contratos, concessões, propostas, renegociações e safras por ferramentas de leitura.
- Recuperação textual de regras com documento, seção, páginas e versão; as referências ficam recolhidas em **Fontes consultadas**.
- Busca híbrida opcional: BM25/FTS5, embeddings locais, fusão RRF, índice Qdrant local e reranker em CPU.
- Continuação de perguntas por indicador, período, público e filial.
- Gráficos de linhas e colunas agrupadas, com PF/PJ no mesmo painel ou em painéis separados. Painéis da mesma resposta compartilham a escala, ajustada a partir de zero, com rótulos e valores por mês. Linhas são o padrão para evolução temporal; colunas, para comparação em uma referência.
- Histórico local de mensagens, gráficos e contexto, preservado ao atualizar a página ou reiniciar o servidor. Retenção de sete dias de inatividade.
- Proteção contra reenvio duplicado de perguntas, validação da versão das fontes e rastros locais de execução sem texto de conversa ou credenciais.

O agente consulta somente as fontes disponibilizadas à aplicação. Não possui busca na internet nem ferramenta para executar SQL livre. As consultas são fixas e parametrizadas; a conexão analítica é somente leitura.

## Dados e regras

- [Regras de crédito e carteira](output/pdf/regras_credito_v1.pdf): concessão, saldo devedor, pagamentos, inadimplência, renegociação e safras.
- [Base de crédito](outputs/base-inicial/base_credito_v1.xlsx): clientes, produtos, propostas, contratos, parcelas, pagamentos, renegociações e posições mensais.

A amostra contém 28 clientes fictícios, 30 propostas e 26 contratos, com posições de janeiro a junho de 2026. Os produtos iniciais são crédito pessoal parcelado PF e capital de giro parcelado PJ.

Todos os indicadores Over usam limiar inclusivo: `dias_atraso >= N`. O cálculo considera o saldo principal elegível de cada posição, preservando a distinção entre principal, juros vencidos e saldo devedor. Posições mensais não são somadas como se fossem fluxos.

Os dados são sintéticos e as políticas são fictícias, preparados para estudo e demonstração. Não representam uma instituição real ou política regulatória.

## Executar localmente

Requisitos: Python 3.12 e uma chave de projeto Gemini no plano gratuito, sem faturamento habilitado. No PowerShell, a partir da pasta do projeto:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m assistente configurar
.\.venv\Scripts\python.exe -m assistente servir
```

A configuração solicita a chave com entrada oculta e a grava no `.env`, ignorado pelo Git. Execute `configurar` somente na primeira configuração. O aplicativo não verifica o plano da conta no provedor; cotas esgotadas interrompem a consulta, sem repetição automática.

Abra [http://localhost:8501](http://localhost:8501) e mantenha o processo em execução. Para iniciar novamente, basta executar o último comando. Uma porta alternativa pode ser indicada com `--porta 8502`.

Use sempre o mesmo navegador e endereço para recuperar suas conversas: `localhost` e `127.0.0.1` possuem cookies separados. **Nova conversa** inicia uma análise separada e preserva a anterior no histórico lateral. Reabrir uma conversa restaura mensagens, gráficos e contexto. Cada conversa tem retenção de sete dias de inatividade. O histórico fica em `.tools/chat/conversas.sqlite`, também ignorado pelo Git.

## Exemplos de perguntas

```text
Qual o Over60 PJ em junho de 2026?
E PF?
E em maio?
Explique a regra de inadimplência do PDF.
Crie gráficos de colunas dos Overs 30, 60 e 90 para todos os meses da base,
um para PF e outro para PJ.
```

Envie as continuações separadamente. Os três primeiros resultados de referência são, respectivamente, 9,05%, 71,46% e 63,54%.

A camada de dados também pode ser consultada sem chamar o modelo:

```powershell
.\.venv\Scripts\python.exe -m fontes consultar over --referencia 2026-06-30 --publico PJ --limiar 90
.\.venv\Scripts\python.exe -m fontes buscar "Como funciona a renegociação?"
```

O primeiro comando retorna numerador de R$ 28.800,00 e denominador de R$ 318.300,00, com taxa aproximada de 9,05%. Valores monetários no JSON da ferramenta estão em centavos.

## Estrutura

| Caminho | Responsabilidade |
|---|---|
| `assistente/` | Orquestração, transporte Gemini, histórico e servidor local |
| `assistente/static/` | Interface de conversa e renderização dos gráficos |
| `fontes/` | Leitura do PDF, importação da planilha e consultas parametrizadas |
| `output/pdf/` | Documento de regras |
| `outputs/base-inicial/` | Planilha da carteira |

Dependências principais: `openpyxl` e `pypdf`, com SQLite e HTTP da biblioteca padrão do Python. A busca documental padrão é textual. Os módulos opcionais de busca semântica utilizam `requirements-embeddings.txt` e pesos preparados separadamente; não são necessários para executar o chat.

## Recuperação opcional

Para experimentar a recuperação híbrida no mesmo chat:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-rag.txt
.\.venv\Scripts\python.exe -m fontes preparar-modelo
.\.venv\Scripts\python.exe -m fontes preparar-reranker
.\.venv\Scripts\python.exe -m assistente servir --metodo-busca hibrida --qdrant-local --rerank
```

A preparação baixa pesos públicos de revisões fixas e registra seus hashes em `.tools/modelos/`. A consulta utiliza esses pesos locais; não baixa modelos silenciosamente nem pesquisa na web. O cross-encoder opcional ocupa cerca de 570 MB só em pesos e exige memória adicional durante a execução. Para usar a busca híbrida sem reranker, omita sua preparação e `--rerank`.

O Qdrant deste comando funciona em memória, com índice reconstruído das fontes locais. IDs estáveis evitam duplicação no reprocessamento; filtros restringem a consulta ao escopo e à versão configurados. Isso não implementa autenticação ou RLS corporativo. Qdrant Cloud ainda não foi conectado.

Em uma comparação local com oito perguntas adicionais, o reranker colocou a seção esperada em primeiro lugar em sete casos, com mediana de aproximadamente 2,6 segundos por busca. Os três métodos recuperaram a seção esperada entre os três primeiros resultados nos oito casos. É uma amostra pequena; o método textual permanece como padrão. A recuperação densa ainda não possui limiar de abstenção calibrado.

## Memória e execução

O histórico persistido guarda a conversa completa dentro de seu limite. Para montar o contexto do modelo, o agente seleciona os últimos três turnos e um recorte estruturado das consultas citadas. As versões dos arquivos são conferidas antes e durante a pergunta; uma troca de fonte invalida a continuação em vez de misturar versões.

Preferências confirmadas de formato e unidade monetária possuem API local própria (`/api/preferencias`), com validação, exclusão e validade máxima de 90 dias. Elas são vinculadas ao perfil do navegador e não viram fatos financeiros. Ainda não há controles visuais para essas preferências, identidade entre dispositivos ou aprendizagem automática de memória semântica. Os procedimentos ficam no código, identificados por versão.

O transporte Gemini usa temperatura zero e saída limitada a 2.048 tokens por chamada. A aplicação limita a entrada estimada a 12.000 tokens por chamada, o turno a quatro chamadas de modelo e seis ferramentas, com prazo de 60 segundos. A estimativa de contexto não substitui a contagem do provedor e não garante custo de uma conta com faturamento habilitado.

O cliente envia um identificador por pergunta. Resposta e histórico são gravados na mesma transação; repetir esse identificador recupera a resposta, e reutilizá-lo com outro conteúdo gera conflito. Essa garantia cobre o servidor local sequencial e respostas já persistidas. Uma interrupção antes do commit pode exigir nova chamada ao provedor; o identificador de reenvio pendente não é preservado ao fechar a página.

Os rastros em `.tools/traces/execucoes.jsonl` registram versões, etapas, duração e uso informado pelo modelo. Não incluem perguntas, respostas, SQL ou chaves. O arquivo gira em aproximadamente 5 MB, mantendo uma reserva. Não há envio ao Langfuse nesta versão.

## Ferramentas e tarefas locais

O adaptador MCP expõe as mesmas ferramentas de leitura a outro cliente por `stdio`, sem abrir uma porta de rede ou exigir Gemini:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-mcp.txt
.\.venv\Scripts\python.exe -m assistente mcp
```

As tarefas administrativas usam uma fila SQLite separada. Por exemplo, para limpar registros expirados:

```powershell
.\.venv\Scripts\python.exe -m assistente fila --tarefa limpar_memorias --chave limpeza-local-01
.\.venv\Scripts\python.exe -m assistente worker --uma
```

A mesma chave não cria outro job. O worker renova sua reserva durante a execução, limita tentativas e recupera tarefas após interrupção. Os handlers disponíveis são limpeza, reconstrução do índice semântico e avaliação de fontes; este último depende dos materiais de avaliação mantidos no ambiente de desenvolvimento. A fila fica em `.tools/jobs/fila.sqlite`. Não há worker em nuvem.

## Limites da demonstração

Para configurar e verificar somente a conexão Langfuse, sem depender dos outros serviços:

```powershell
.\.venv\Scripts\python.exe -m assistente configurar-langfuse
.\.venv\Scripts\python.exe -m assistente testar-langfuse
```

A configuração solicita o Base URL do projeto e as duas chaves com entrada oculta em terminal interativo. Grava `.tools/segredos/langfuse.json`, ignorado pelo Git. Por padrão, não sobrescreve configuração existente; para corrigir, use `configurar-langfuse --atualizar`. Nesse modo, Enter mantém o campo atual e o arquivo só é substituído após validar todos os valores. Public Key e Secret Key devem ser os valores `pk-lf-…` e `sk-lf-…` do mesmo par, não o identificador do projeto. O teste envia um trace sintético sem chamar o Gemini e consulta a Observations API v2 para confirmar o recebimento. `aguardando_ingestao` indica que a leitura ainda não confirmou o trace; esse resultado não comprova integração completa do agente. Na implantação, as chaves continuam sendo configuradas diretamente nos segredos do servidor.

Para verificar o PostgreSQL do Supabase pelo Session pooler:

```powershell
.\.venv\Scripts\python.exe -m assistente configurar-postgres
.\.venv\Scripts\python.exe -m assistente testar-postgres --certificado .tools/certificados/supabase-ca.crt
```

Informe Host, porta 5432, banco, User completo e a senha com entrada oculta. Os valores são enviados ao driver como parâmetros separados; a senha não precisa ser codificada dentro de uma URI. A configuração fica em `.tools/segredos/postgres-admin.json`, ignorada pelo Git. O teste valida TLS e executa somente uma transação de leitura, sem criar tabelas. Essa credencial administrativa serve à configuração inicial; a implantação deve usar um papel com privilégios limitados, preparado e verificado separadamente. `--atualizar` permite corrigir a configuração sem sobrescrevê-la antes da validação.

Baixe o certificado CA em Database Settings → SSL Configuration no painel Supabase e salve-o no caminho indicado por `--certificado`. Esse arquivo é público; a senha permanece na configuração privada. O teste mantém `sslmode=verify-full`, verifica a cadeia de confiança e o nome do servidor e não tenta uma conexão menos segura em caso de falha. Sem `--certificado`, usa as autoridades do sistema, que podem não incluir a CA do pooler Supabase. O runtime de nuvem inclui a CA pública em `deploy/supabase-ca.crt`.

Para preparar o histórico no Supabase com a credencial administrativa já configurada:

```powershell
.\.venv\Scripts\python.exe -m assistente preparar-postgres --certificado deploy/supabase-ca.crt
```

O comando aplica migrações versionadas no schema privado `friedman`, cria o papel `friedman_app` com senha aleatória e guarda a credencial em `.tools/segredos/postgres-runtime.json`, ignorado pelo Git. O runtime recebe apenas `SELECT`, `INSERT`, `UPDATE` e `DELETE` nas quatro tabelas de histórico; não cria tabelas nem pode desativar RLS. A senha é transformada em verificador SCRAM no cliente antes do DDL. A reaplicação verifica os checksums, proprietários, políticas e permissões efetivas, e bloqueia divergências. Não edite uma migração já aplicada: acrescente a próxima versão.

A opção administrativa `--renovar-senha` gera uma nova credencial. Um arquivo privado pendente preserva a recuperação se o processo parar entre a alteração no banco e a atualização local; repita a mesma opção para concluir. Essa renovação exige atualizar o segredo do servidor caso exista uma implantação ativa.

As políticas de RLS restringem as linhas pela identidade derivada no backend autenticado, com contexto que termina na transação. Chaves vazias ou fora do formato SHA-256 são recusadas. Essa proteção cobre erros de filtro e acesso cruzado entre usuários; o backend e sua credencial continuam sendo componentes confiáveis. A retenção é aplicada por identidade em acessos e limpeza explícita; a execução periódica remota ainda depende do worker.

O certificado público `deploy/supabase-ca.crt` foi baixado pelo autor no painel Supabase. A integração de nuvem fornece esse arquivo explicitamente; chamadas diretas ao adaptador também devem informar a CA do serviço. A credencial administrativa não deve ser copiada para a implantação.

Para a implantação no Streamlit Community Cloud, use o entrypoint `deploy/streamlit_app.py`. Seu `deploy/requirements.txt` inclui a cadeia de requisitos de nuvem para a instalação automática. O núcleo da interface continua em `app.py`, com componente bidirecional, autenticação, autorização e serviços remotos obrigatórios. O modelo de segredos está em `deploy/secrets.example.toml`; valores reais ficam exclusivamente no gerenciador de segredos. A configuração de empacotamento ainda depende de verificação hospedada.

A ponte foi exercitada em navegador real local com nova conversa, envio, gráfico e recuperação após F5. Essa prova utilizou um modelo controlado; **não é evidência de implantação em nuvem**. As conexões isoladas com Langfuse e PostgreSQL foram confirmadas. Qdrant Cloud, configuração OIDC, recursos no host e validação com o computador desligado permanecem pendentes.

- A prévia atende uma consulta por vez, em loopback, sem autenticação ou controle de acesso por usuário. Não é uma implantação para uso corporativo.
- O limite atual é de dez turnos concluídos por conversa. Ao atingir esse limite, inicie uma nova conversa.
- Perguntas, histórico limitado, trechos e resultados consultados são enviados ao Gemini para gerar respostas. Utilize apenas os materiais fictícios desta demonstração.
- A interpretação do recorte, a escolha das ferramentas e o texto dependem do modelo. Referências válidas e formato correto não garantem fidelidade de toda resposta; os resultados devem ser conferidos nas fontes.
- Os guardrails conferem argumentos, versões, citações e alguns vínculos entre valores financeiros, campos e públicos. Não são uma prova de suporte semântico de toda frase nem uma defesa completa contra prompt injection.
- Sem chave, cota ou disponibilidade do provedor, o chat informa a limitação. As consultas diretas à camada `fontes/` continuam disponíveis.
- Publicação no Streamlit, identidade dos usuários, Qdrant Cloud e instrumentação completa com Langfuse permanecem pendentes de validação dentro do orçamento gratuito. A conexão Langfuse e a persistência isolada do histórico no PostgreSQL foram verificadas separadamente; isso não comprova a aplicação inteira hospedada.
