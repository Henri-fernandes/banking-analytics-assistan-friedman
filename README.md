# Banking Analytics Assistant

Assistente conversacional para análise de crédito de clientes PF e PJ. Consulta dados de carteira em uma planilha, recupera regras de um PDF e apresenta respostas, tabelas e gráficos na conversa.

A aplicação usa Python, Streamlit e uma interface em HTML, CSS e JavaScript. A geração de respostas utiliza a API do Gemini. O fluxo autenticado já foi executado localmente com login Google, histórico PostgreSQL, índice pgvector no Supabase e traces no Langfuse. A publicação da aplicação inteira na nuvem ainda precisa de validação.

A interface Friedman reúne a conversa, os gráficos e o acesso aos materiais em um ambiente com menu lateral e mascote animado. O histórico lateral permite buscar e reabrir conversas separadas; o movimento pode ser pausado. Os recursos visuais são servidos pela própria aplicação, sem fontes ou bibliotecas externas.

## Funcionalidades

- Consultas de saldo, inadimplência, contratos, concessões, propostas, renegociações e safras por ferramentas de leitura.
- Recuperação textual de regras com documento, seção, páginas e versão; as referências ficam recolhidas em **Fontes consultadas**.
- Busca híbrida: BM25/FTS5, embeddings, fusão RRF, índice pgvector remoto e reranker em CPU no fluxo autenticado. O adaptador Qdrant também permite comparação local.
- Continuação de perguntas por indicador, período, público e filial.
- Gráficos de linhas e colunas agrupadas, com PF/PJ no mesmo painel ou em painéis separados. Painéis da mesma resposta compartilham a escala, ajustada a partir de zero, com rótulos e valores por mês. Linhas são o padrão para evolução temporal; colunas, para comparação em uma referência.
- Histórico de mensagens, gráficos e contexto em PostgreSQL no fluxo autenticado e SQLite na prévia HTTP local. Retenção de sete dias após a última mensagem; abrir uma conversa não prolonga o prazo.
- Proteção contra reenvio duplicado de perguntas, validação da versão das fontes e rastros sanitizados locais ou no Langfuse.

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

Use sempre o mesmo navegador e endereço para recuperar suas conversas: `localhost` e `127.0.0.1` possuem cookies separados. **Nova conversa** inicia uma análise separada e preserva a anterior no histórico lateral. Reabrir uma conversa restaura mensagens, gráficos e contexto. Cada conversa é mantida por sete dias após a última mensagem respondida; consultar o histórico não renova esse prazo. Ao abrir ou recarregar o app após dez minutos sem uma nova mensagem, a tela inicial é apresentada e a conversa anterior continua disponível no histórico dentro dos sete dias. O histórico da prévia fica em `.tools/chat/conversas.sqlite`, também ignorado pelo Git.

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

As versões de FastEmbed, ONNX Runtime e tokenizers fazem parte da identidade do índice. `requirements-embeddings.txt` fixa essas versões e as dependências numéricas usadas na preparação atual. Mudanças nesse conjunto exigem revalidar o runtime e a versão publicada do índice.

O Qdrant deste comando funciona em memória, com índice reconstruído das fontes locais. IDs estáveis evitam duplicação no reprocessamento; filtros restringem a consulta ao escopo e à versão configurados. Isso não implementa autenticação ou RLS corporativo. Qdrant Cloud ainda não foi conectado.

Em uma comparação local com oito perguntas adicionais, o reranker colocou a seção esperada em primeiro lugar em sete casos, com mediana de aproximadamente 2,6 segundos por busca. Os três métodos recuperaram a seção esperada entre os três primeiros resultados nos oito casos. É uma amostra pequena; o método textual permanece como padrão. A recuperação densa ainda não possui limiar de abstenção calibrado.

## Memória e execução

O histórico persistido guarda a conversa completa dentro de seu limite. Para montar o contexto do modelo, o agente seleciona os últimos três turnos e um recorte estruturado das consultas citadas. As versões dos arquivos são conferidas antes e durante a pergunta; uma troca de fonte invalida a continuação em vez de misturar versões.

Preferências confirmadas de formato e unidade monetária possuem API própria (`/api/preferencias`), com validação, exclusão e validade máxima de 90 dias. São vinculadas ao perfil local na prévia HTTP e à identidade autorizada no fluxo Streamlit; não viram fatos financeiros. Ainda não há controles visuais para essas preferências ou aprendizagem automática de memória semântica. Os procedimentos ficam no código, identificados por versão. O uso entre dispositivos exige validação adicional.

O transporte Gemini usa temperatura zero e saída limitada a 2.048 tokens por chamada. A aplicação limita a entrada estimada a 12.000 tokens por chamada, o turno a quatro chamadas de modelo e seis ferramentas, com prazo de 60 segundos. A estimativa de contexto não substitui a contagem do provedor e não garante custo de uma conta com faturamento habilitado.

Quando o turno já possui evidências consultadas com sucesso, a quarta chamada é reservada à síntese: novas chamadas de ferramentas são desabilitadas no Gemini. Citações e valores continuam sujeitos às mesmas validações. Isso evita encerrar um ciclo de consultas sem dar oportunidade de responder; não garante sucesso quando o modelo estiver indisponível ou faltar evidência.

O fundo animado continua ativo durante o chat e a espera por respostas. A animação do mascote fica restrita à tela inicial; pausa manual, movimento reduzido e aba oculta continuam respeitados.

Ao abrir ou recarregar a página, a interface aguarda o histórico mostrando “Carregando sua sessão…”. Nos primeiros dez minutos após uma resposta, retoma a conversa selecionada; depois desse intervalo abre a tela inicial sem apagar as conversas ainda retidas. O prazo é conferido na abertura, sem encerrar uma conversa que esteja em leitura na tela. Se a recuperação falhar, o erro fica visível e o envio permanece bloqueado; a falha não é apresentada como uma conversa nova. Mensagens não são copiadas para um cache no navegador por esse ajuste.

A página Streamlit usa o mesmo fundo claro do Friedman e o componente ocupa a largura e a altura disponíveis abaixo da barra superior. O botão **Sair** permanece acessível nessa barra; o encaixe também acompanha o redimensionamento em telas menores.

No serviço usado pelo Streamlit, a recuperação da sessão, sua renovação e a listagem de conversas usam uma única transação de banco. A renovação de uma sessão completa atualiza somente a validade e preserva conteúdo mais recente gravado durante uma recarga concorrente. Duas inicializações simultâneas da mesma identidade são coordenadas por lock transacional no PostgreSQL. Isso mantém os mesmos identificadores de sessão e as políticas de acesso; não representa serialização de todas as operações entre réplicas.

O cliente envia um identificador por pergunta. Resposta e histórico são gravados na mesma transação; repetir esse identificador recupera a resposta, e reutilizá-lo com outro conteúdo gera conflito. Essa garantia cobre o servidor local sequencial e respostas já persistidas. Uma interrupção antes do commit pode exigir nova chamada ao provedor; o identificador de reenvio pendente não é preservado ao fechar a página.

No modo local, os rastros em `.tools/traces/execucoes.jsonl` registram versões, etapas, duração e uso informado pelo modelo. Não incluem perguntas, respostas, SQL ou chaves. O arquivo gira em aproximadamente 5 MB, mantendo uma reserva. O fluxo configurado para nuvem envia metadados sanitizados ao Langfuse; os spans são uma projeção posterior à execução, sem comprovar instrumentação em tempo real de todas as etapas.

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

## Piloto Databricks

Com o piloto configurado, pergunte “Quantos contratos há na Gold de crédito do Databricks?” para consultar a contagem de `gold.credito.ft_contrato`. Se o chat indicar indisponibilidade, procure `databricks_gold` nos logs do Streamlit. O campo `etapa` indica se a integração estava desabilitada para a sessão ou se a chamada falhou na autenticação OAuth ou na execução SQL. Os logs registram o código HTTP quando disponível, sem credenciais ou corpo da resposta.

Para rodar os testes locais do adaptador e do fluxo da pergunta com respostas simuladas:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_databricks_friedman.py
```

O piloto por filial oferece os perfis simulados Paulista e Guaíba. Com `DATABRICKS_FILIAL_MODE`, a pessoa entra com o login já autorizado e escolhe o perfil na interface. A escolha não depende do e-mail. O filtro de leitura, a credencial do Databricks e a chave do histórico incluem a filial. Para consultar outro perfil, troque a filial no seletor. A contagem consulta a Gold e envia ao Langfuse o status e a duração da operação, sem enviar a contagem, a filial ou a pergunta.

Para habilitar as regras gerais do PDF no mesmo chat, configure `DATABRICKS_FILIAL_RAG = true` em `[friedman]`. O fluxo documental só declara a ferramenta de consulta ao PDF. A configuração `RERANK_ENABLED = true` habilita a reordenação por cross-encoder e pode exigir preparar os pesos pelo painel do administrador. A contagem Databricks pode ser usada enquanto os modelos documentais são preparados.

Com `VECTOR_BACKEND = "pgvector"` e `QDRANT_COMPARACAO_EM_MEMORIA = true`, o Streamlit compara o ranking vetorial do Supabase com uma cópia em memória no Qdrant. O pgvector fornece o ranking usado na resposta. A observação de busca no Langfuse inclui o número de resultados em comum. O Qdrant em memória roda no processo hospedado e reconstrói o índice a partir do documento e dos embeddings. Um cluster gerenciado no Qdrant Cloud tem configuração própria.

Ative o modo somente em uma implantação com `gold.credito.ft_contrato_filial` publicada e com o acesso restrito verificado para cada identidade técnica. Configure os campos conforme [o modelo de segredos](deploy/secrets.example.toml). Para testar o fluxo local com dois perfis e respostas Databricks simuladas:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_acesso_filial.py
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_filial_recuperacao_nuvem.py
```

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

O backend suporta a renovação da chave de identificação do histórico sem alterar a identidade Google. Durante uma troca controlada, a configuração temporária `SESSION_SECRET_PREVIOUS` permite localizar o estado anterior da mesma identidade e workspace e transferi-lo para a chave atual. A cópia e a remoção acontecem na mesma transação, com locks e contextos de RLS próprios; datas, gráficos, preferências e respostas idempotentes são preservados. Registros expirados não são recuperados. Conflitos no destino ou volumes acima de 500 registros ou cinco milhões de caracteres interrompem a operação sem alterações parciais.

Não troque `SESSION_SECRET` isoladamente. Publique primeiro o suporte, interrompa escritas com a configuração antiga e atualize as credenciais de runtime junto dos Secrets. Depois de conferir login e histórico para os usuários autorizados, retire a chave anterior e reinicie as instâncias para descartar configurações em cache. A configuração normal não contém `SESSION_SECRET_PREVIOUS`; enquanto ela estiver presente, cada requisição faz uma verificação transacional adicional. Os testes controlados e a validação com dados sintéticos no Supabase não substituem a confirmação dessa troca no host.

O certificado público `deploy/supabase-ca.crt` foi baixado pelo autor no painel Supabase. A integração de nuvem fornece esse arquivo explicitamente; chamadas diretas ao adaptador também devem informar a CA do serviço. A credencial administrativa não deve ser copiada para a implantação.

Para preparar e publicar o índice documental no mesmo Supabase, depois do histórico e dos modelos locais:

```powershell
.\.venv\Scripts\python.exe -m assistente preparar-pgvector
.\.venv\Scripts\python.exe -m assistente publicar-pgvector --workspace demonstracao
```

Configure `VECTOR_BACKEND = "pgvector"` no servidor. O `DATABASE_URL` continua usando `friedman_app`, com apenas leitura no schema vetorial `friedman_busca`. O usuário `friedman_indexador` publica versões por uma rotina administrativa e tem credencial separada em `.tools/segredos/postgres-indexador.json`; essa credencial não deve ir para a interface. O workspace publicado precisa corresponder ao autorizado para o usuário. A preparação verifica migração, políticas, restrições e permissões; o login do indexador é comprovado pela publicação, não pela reaplicação estrutural isolada.

O índice atual contém nove trechos do PDF fictício, com embeddings de 384 dimensões e versão derivada da fonte e do modelo. A busca vetorial exata por cosseno é combinada com BM25/FTS5, RRF e o reranker existentes. Consulta e conferência do manifesto usam o mesmo snapshot; publicação e exclusão de uma versão usam o mesmo lock. Versões incompletas e falhas do serviço interrompem a consulta. O adaptador Qdrant permanece disponível com `VECTOR_BACKEND = "qdrant"` e suas credenciais específicas.

O Gemini recebe um schema de saída JSON com mensagem, tipo, citações e campos opcionais de gráficos. As ferramentas continuam limitadas às consultas internas; a validação de fontes e valores permanece no backend. O schema controla a estrutura, sem substituir a conferência do conteúdo.

Para a implantação no Streamlit Community Cloud, use o entrypoint `deploy/streamlit_app.py`. Seu `deploy/requirements.txt` inclui a cadeia de requisitos de nuvem para a instalação automática. O núcleo da interface continua em `app.py`, com componente bidirecional, autenticação, autorização e serviços remotos obrigatórios. O modelo de segredos está em `deploy/secrets.example.toml`; valores reais ficam exclusivamente no gerenciador de segredos. A configuração de empacotamento ainda depende de verificação hospedada.

O login usa OpenID Connect nativo do Streamlit com Google. Crie um cliente OAuth do tipo **Aplicativo da Web**, separado da chave Gemini. Para o primeiro teste, registre a URI `http://localhost:8501/oauth2callback`, configure seu próprio e-mail como usuário de teste quando aplicável e baixe o JSON oferecido na criação. Guarde esse arquivo privado: o Google pode não disponibilizar novamente o segredo. Não envie o JSON ao GitHub ou à conversa. [Google OAuth Web](https://developers.google.com/identity/protocols/oauth2/web-server#creatingcred), [autenticação Streamlit](https://docs.streamlit.io/develop/concepts/connections/authentication).

Com Gemini gratuito, Langfuse e PostgreSQL runtime já configurados, importe o arquivo pelo terminal e gere a configuração local:

```powershell
.\.venv\Scripts\python.exe -m assistente configurar-login
.\.venv\Scripts\python.exe -m assistente gerar-segredos
.\.venv\Scripts\python.exe -m streamlit run deploy/streamlit_app.py --server.address localhost --server.port 8501 --secrets.files .tools/segredos/streamlit-local.toml
```

O importador solicita o caminho do JSON, o e-mail autorizado e o workspace (`demonstracao` para o índice atual). Não exibe Client Secret. A configuração é guardada em `.tools/segredos/login-google.json`; a exportação fica em `.tools/segredos/streamlit-local.toml`. Ambos são ignorados pelo Git. A exportação usa somente `friedman_app`, nunca as credenciais administrativas ou do indexador, e não chama serviços externos. `configurar-login --atualizar` permite corrigir a configuração preservando os segredos de cookie e de identidade do histórico. Não apague essas chaves para reexportar.

Depois de confirmar a URL pública, registre também `https://SEU-APP.streamlit.app/oauth2callback` no mesmo cliente Google. Em seguida, atualize somente a lista local e gere o arquivo de nuvem, preservando a credencial já importada:

```powershell
.\.venv\Scripts\python.exe -m assistente adicionar-callback --redirect-uri https://SEU-APP.streamlit.app/oauth2callback
.\.venv\Scripts\python.exe -m assistente gerar-segredos --redirect-uri https://SEU-APP.streamlit.app/oauth2callback
```

`adicionar-callback` registra sua confirmação apenas na configuração privada local; não altera ou verifica o cadastro no Google. A exportação exige que o callback esteja nessa lista. Copie o conteúdo do arquivo privado `streamlit-cloud.toml` exclusivamente para os segredos do Streamlit. Autorizar outras pessoas exige uma alteração explícita na lista de usuários e seus workspaces. [Segredos no Community Cloud](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management).

Os testes do importador, da exportação e do bloqueio antes da autorização usam credenciais fictícias. O login Google real também foi concluído pelo autor, com a sessão recuperada após F5. Uma cópia pública isolada, com imports da aplicação, modelos, serviços remotos e busca híbrida/rerank, atingiu aproximadamente 1,8 GiB de memória residente no Windows. Essa medição não comprova capacidade ou consumo no host Linux gratuito; embeddings e reranker precisam passar pela verificação hospedada antes de confirmar a publicação.

A ponte foi exercitada em navegador real local com nova conversa, envio, gráfico e recuperação após F5 usando modelo controlado. O autor também concluiu login e pergunta real pelo fluxo Streamlit. Essas provas locais não demonstram implantação hospedada. Qdrant Cloud, recursos no host e validação com o computador desligado permanecem pendentes.

O índice pgvector foi publicado e consultado no Supabase, com testes de isolamento, atomicidade e concorrência. Na comparação de desenvolvimento, pgvector remoto e Qdrant em memória recuperaram as mesmas seções nas 14 perguntas, encontrando 18 das 19 seções esperadas; uma lacuna conhecida permanece. Embeddings e reranking executaram em CPU local. A pergunta real sobre Over90 PJ de junho retornou 9,05% com a regra do PDF e trace no Langfuse; uma continuação PF que repetia consultas motivou a reserva da última chamada para síntese. O teste real isolado posterior respondeu 65,78% para PF. Esses resultados não comprovam a aplicação inteira hospedada nem eliminam a dependência da disponibilidade do modelo.

- A prévia HTTP pelo comando `servir` atende uma consulta por vez, em loopback, sem autenticação. O fluxo Streamlit exige identidade Google autorizada. Nenhum dos testes locais comprova prontidão para uso corporativo.
- O limite atual é de dez turnos concluídos por conversa. Ao atingir esse limite, inicie uma nova conversa.
- Perguntas, histórico limitado, trechos e resultados consultados são enviados ao Gemini para gerar respostas. Utilize apenas os materiais fictícios desta demonstração.
- A interpretação do recorte, a escolha das ferramentas e o texto dependem do modelo. Referências válidas e formato correto não garantem fidelidade de toda resposta; os resultados devem ser conferidos nas fontes.
- Os guardrails conferem argumentos, versões, citações e alguns vínculos entre valores financeiros, campos e públicos. Não são uma prova de suporte semântico de toda frase nem uma defesa completa contra prompt injection.
- Sem chave, cota ou disponibilidade do provedor, o chat informa a limitação. As consultas diretas à camada `fontes/` continuam disponíveis.
- Publicação no Streamlit, uso entre dispositivos, Qdrant Cloud, worker remoto e instrumentação completa com Langfuse permanecem pendentes de validação dentro do orçamento gratuito. A composição de recursos precisa ser exercitada no host; conexões remotas e login local não comprovam operação com o computador desligado.
