# Back-end do Vizalis

O [guia da raiz](../README.md) descreve como iniciar o sistema local. Este diretório contém a aplicação Django. O código do navegador continua em [front-end](../front-end).

## Comunicação

O navegador usa `VZ.api.requisicao` em [api.js](../front-end/js/api.js). Cada resposta da API traz dados em `data` ou um erro com `error.code`, `error.message` e `error.request_id`. O identificador também aparece no cabeçalho `X-Request-ID`. O cliente envia os cookies de mesma origem e obtém um token CSRF antes de gravar.

| Rota | Função |
| --- | --- |
| `GET /api/v1/health` | Confere a configuração inicial no PostgreSQL e o último sinal do processador. Retorna 503 quando o banco ou a configuração está indisponível |
| `GET /api/v1/bootstrap` | Retorna o token CSRF. Na máquina local também prepara a sessão de diagnóstico |
| `POST /api/v1/diagnostics` | Enfileira o teste local e retorna 202 com o identificador da tarefa |
| `GET /api/v1/diagnostics/<uuid>` | Consulta o teste da mesma sessão |

O diagnóstico só aceita requisições locais no ambiente de desenvolvimento. Uma repetição durante o processamento retorna a mesma tarefa. Uma nova tentativa nos cinco segundos seguintes à criação pode retornar 429. Em produção, as duas rotas de diagnóstico ficam desabilitadas.

## Contas e permissões

As rotas abaixo usam o prefixo `/api/v1/`. Todos os envios exigem CSRF. A sessão é mantida pelo Django e o cookie é HttpOnly. Os formulários enviam os dados em JSON.

| Método e rota | Comportamento |
| --- | --- |
| `GET auth/inicial` | Indica se o cadastro local será o primeiro |
| `POST auth/cadastro` | Recebe nome, e-mail, senha e confirmação. Atribui o papel no servidor |
| `POST auth/login`, `POST auth/logout` | Abre ou encerra a sessão |
| `GET me` | Mostra nome, e-mail, papel e estado de aprovação da própria conta |
| `POST auth/recuperar-senha` | Agenda a mensagem de recuperação. A resposta é igual para endereços existentes e desconhecidos |
| `POST auth/redefinir-senha` | Valida identificador e token e troca a senha. As sessões anteriores deixam de valer |
| `POST auth/alterar-senha` | Exige sessão aprovada e senha atual. Preserva apenas a sessão atual |
| `GET admin/team` | Lista as contas para administradores |
| `POST admin/team/<uuid>/staff-access` | Recebe o booleano `ativo`. Apenas administradores podem aprovar, revogar ou restaurar membros |
| `GET admin/atividades` | Retorna as últimas 30 operações de conta para administradores |

O servidor restringe os cadastros pendentes à própria sessão. Use `@exigir_acesso()` nas próximas rotas de operação e `@exigir_acesso(admin=True)` nas administrativas. A verificação de login isolada não garante que a conta está aprovada. As tentativas de acesso são limitadas por dez minutos, com contadores no PostgreSQL.

Em produção, o cadastro público cria apenas contas pendentes. Antes de liberar a aplicação, crie o administrador inicial pelo terminal privado do servidor com `python manage.py createsuperuser` no ambiente de produção. A conta administrativa automática é exclusiva do primeiro cadastro local por endereço de loopback.

### E-mail de recuperação

Defina a origem pública em `VIZALIS_PUBLIC_URL`, por exemplo `https://sistema.exemplo.com`. Configure `EMAIL_HOST`, `EMAIL_PORT`, `DEFAULT_FROM_EMAIL`, `EMAIL_HOST_USER` e `EMAIL_HOST_PASSWORD` no ambiente do servidor e do worker. O padrão é STARTTLS na porta 587. Para TLS implícito use `EMAIL_USE_SSL=true` e a porta informada pelo provedor. A configuração de produção sem remetente, servidor SMTP ou origem pública retorna indisponibilidade ao pedir recuperação.

O worker gera o link na hora de enviar. Ele ignora solicitações atrasadas mais de dez minutos ou invalidadas por uma troca de senha, entrada posterior ou revogação de acesso. Os tokens ficam no fragmento da URL e são enviados no corpo da redefinição. A caixa local em `.local/emails` é usada apenas em desenvolvimento sem SMTP.

## Integrações

O módulo `loja/integracoes` usa HTTPS diretamente com os provedores. Veja as [instruções de configuração e teste](../README.md). O desenvolvimento lê `.local/integracoes.env`. A produção recebe as variáveis do ambiente. O segredo do aplicativo, os tokens e a chave Gemini ficam no servidor. Não registre a query string do callback nos logs do proxy.

As rotas abaixo usam `/api/v1/`. As consultas exigem um membro aprovado. Alterações e testes são exclusivos de administradores e usam POST com CSRF.

| Método e rota | Comportamento |
| --- | --- |
| `GET settings`, `GET bling/status` | Estado local e resultados persistidos. A leitura da tela não consulta os provedores |
| `POST bling/authorization` | Inicia a autorização vinculada à conta, à sessão e ao aplicativo, com validade de dez minutos |
| `POST bling/disconnect` | Solicita a revogação do token de renovação, limpa a conexão e volta ao modo de teste |
| `POST bling/tests/<etapa>` | Executa uma das etapas `autenticacao`, `clientes`, `produtos`, `estoque` e `situacoes`. As duas consultas da peça usam o campo `codigo` |
| `POST settings/sales-status` | Recebe `id` como texto. Um valor vazio indica o padrão do Bling |
| `POST settings/automatic-mode`, `POST settings/test-mode` | Valida e salva a escolha. Não dispara pedidos |
| `POST gemini/test` | Envia um exemplo fixo ao Gemini e valida o código e a quantidade retornados |
| `GET operation-logs` | Últimas 30 operações das integrações |

O retorno OAuth é `GET /api/public/bling/callback`, fora do prefixo da API. A origem configurada em `VIZALIS_PUBLIC_URL` precisa corresponder à sessão que iniciou a autorização. A equipe deve manter o endereço cadastrado no aplicativo. A troca de tokens solicita JWT. O servidor cifra os tokens com AES-GCM usando uma chave derivada de `VIZALIS_FIELD_KEY`. Preserve essa chave e `DJANGO_SECRET_KEY` entre reinícios.

As leituras e renovações usam o bloqueio de linha do PostgreSQL. As chamadas do Vizalis ao Bling respeitam o intervalo mínimo de 400 ms, com uma nova tentativa após renovação por 401 e até duas repetições por 429. Uma falha de validação restaura o modo de teste. Trocar o produto exige consultar o estoque novamente. A escrita de vendas exige também a liberação do servidor.

## Tarefas e auditoria

O comando `python manage.py worker` consulta a fila do PostgreSQL. O sinal é atualizado a cada cinco segundos e vale por trinta segundos. Para um ciclo isolado, use `python manage.py worker --once`.

A reserva é transacional e expira após 90 segundos. Se o processo for interrompido, outro pode assumir a tarefa vencida. Cada tarefa admite até três tentativas. Só o detentor da reserva atual pode confirmar o resultado. Novos processadores devem tolerar repetições e renovar a reserva entre lotes com `infra.fila.renovar`. Se a renovação falhar, interrompa o trabalho.

A fila executa o diagnóstico, a entrega dos links de recuperação, a interpretação de lives, a consulta de estoque e o envio de vendas. O envio à fila, o início, as novas tentativas e o resultado ficam em `infra_atividade`. O comando `python manage.py atividades --limite 30` mostra horário, ação, tarefa, rastreio e código de falha. Os registros não incluem parâmetros, tokens ou conteúdo de pedidos.

## Preparação de produção

A publicação e as credenciais reais ficam para a etapa de hospedagem. O arquivo [.env.example](.env.example) lista as variáveis que devem ser injetadas pelo ambiente. A configuração de produção não lê a pasta local do desenvolvedor.

1. Configure `DJANGO_SETTINGS_MODULE=config.settings.production`, hosts explícitos, `DJANGO_SECRET_KEY` aleatória de pelo menos 50 caracteres e uma chave Fernet em `VIZALIS_FIELD_KEY`. Mantenha as chaves estáveis, privadas e iguais nos processos web e de tarefas.
2. Use um PostgreSQL dedicado com TLS. Prefira `sslmode=verify-full` com a cadeia de certificados do provedor. Para a migração, forneça em `DATABASE_URL` a conexão do proprietário. Para a aplicação, use um usuário separado com permissão de conexão e sem poderes administrativos.
3. Na pasta `back-end`, instale os pacotes com `python -m pip install -r requirements.txt`. Aplique `python manage.py migrate --noinput`. Execute o bloco abaixo com o proprietário no banco dedicado, após as migrações. O exemplo presume que o usuário de execução se chama `vizalis_app`.
4. Use a conexão restrita nos dois processos. Rode `python manage.py collectstatic --noinput` e `python manage.py check --deploy`. Suba `python servidor.py` e `python manage.py worker` em processos separados.
5. Configure um proxy HTTPS que acesse o Waitress por rede privada. Em `WEB_TRUSTED_PROXY`, informe o IP do proxy imediato que define `X-Forwarded-Proto`. A porta interna vem de `PORT`. Verifique redirecionamento HTTPS, cookies, arquivos estáticos e `/api/v1/health` pelo domínio final.

```sql
BEGIN;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO vizalis_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO vizalis_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO vizalis_app;
REVOKE INSERT, UPDATE, DELETE ON django_migrations FROM vizalis_app;
REVOKE UPDATE, DELETE ON infra_atividade FROM vizalis_app;
COMMIT;
```

A configuração padrão usa HTTPS obrigatório, cookies seguros e HSTS de uma hora. Os avisos W005 e W021 do Django indicam as opções de HSTS para subdomínios e pré-carregamento. Elas ficam desativadas até a validação do domínio e de todos os seus subdomínios.

### Imagem Docker opcional

Na raiz do projeto, rode `docker build -f back-end/Dockerfile -t vizalis .`. A imagem coleta os arquivos estáticos durante a construção e inicia o Waitress com usuário sem privilégios. O mesmo pacote pode executar as migrações e o worker com os respectivos comandos. Forneça as variáveis apenas na execução.

## Verificação local

Na raiz, use `python dev.py testar --noinput`. O comando usa uma conta com permissão para criar o banco temporário `test_vizalis`. Esse nome é reservado para os testes. A suíte verifica as restrições do banco, o fluxo da API, o isolamento de sessões, as respostas de erro, a fila concorrente, a recuperação após interrupções e a proteção dos dados.

As ferramentas de desenvolvimento estão em [requirements-dev.txt](requirements-dev.txt). Para revisar o código no Windows, execute na raiz

```powershell
.\.venv\Scripts\python.exe -m pip install -r back-end\requirements-dev.txt
.\.venv\Scripts\ruff.exe check back-end dev.py
.\.venv\Scripts\ruff.exe format --check back-end dev.py
```

## Clientes e Instagram

Em `/api/v1/`, as rotas de clientes exigem conta aprovada. Use JSON e CSRF nas alterações e nas pesquisas por POST. O front-end envia pesquisas no corpo para evitar expor nomes, documentos e perfis na URL.

| Rota | Operação |
| --- | --- |
| `GET customers` ou `POST customers/search` | Filtra por `q`, `aba` (todas ou pendentes) e `pagina`, com 20 registros por página |
| `POST customers` | Recebe `nome` ou `contato` e reutiliza o cadastro com o mesmo ID Bling |
| `GET customers/<uuid>` | Retorna detalhes, versão, perfis e identificadores dos vínculos |
| `PATCH customers/<uuid>` | Recebe `nome` e `versao` |
| `DELETE customers/<uuid>` | Exige `versao` e ausência de perfis e pedidos |
| `GET` ou `POST bling/contacts` | Pesquisa no Bling por `q` e `pagina` |
| `POST customers/<uuid>/bling` | Associa o ID `contato` ao cadastro local com a `versao` informada |
| `POST customer-links` | Recebe `perfil` e uma opção entre `nome`, `cliente` ou `contato` |
| `POST customer-links/resolve` | Resolve até 50 entradas em `perfis` sem retornar documentos |
| `DELETE customer-links/unlink` | Recebe `perfil` e o UUID atual do `vinculo` |

Se o perfil pertencer a outra cliente, o servidor responde com HTTP 409 e `CONFIRMAR_TRANSFERENCIA`. Somente após confirmação, repita com o ID de `error.vinculo.id` no campo `anterior`. Uma transferência gera outro UUID. O cadastro local, o vínculo e a atualização de pedidos abertos formam uma transação. Pedidos já enviados, em envio, com erro ou com itens bloqueados são preservados.

O servidor confere o ID do contato diretamente no Bling. A busca exata por documento usa HMAC e o conteúdo recuperável fica cifrado. Preserve a chave de campos nos backups. As atividades registram ação, usuário, referência interna e rastreio, sem copiar os dados da cliente.

## Gestão de lives

As rotas em `/api/v1/` exigem conta aprovada. Os integrantes da equipe compartilham as transmissões. A API aceita as operações abaixo.

| Rota | Operação |
| --- | --- |
| `POST lives` | Cria o rascunho com `titulo` de até 100 caracteres e `data` no formato AAAA-MM-DD. A interface envia um UUID em `chave` para repetir a operação sem duplicar o cadastro |
| `GET lives` | Traz as lives ativas com seus indicadores, ordenadas por data e criação. Aceita `arquivo` (ativas, arquivadas ou todas), `estado`, `q`, `inicio` e `fim` |
| `GET lives/<uuid>` | Mostra dados da live, texto, versão, permissões e resumo |
| `PATCH lives/<uuid>` | Requer `versao`. Altera título e/ou data, grava `texto` ou define `arquivada` em ações separadas |
| `GET lives/<uuid>/comments` | Comentários classificados em ordem de chegada, com filtro opcional `tipo` |
| `GET lives/<uuid>/comment-count` | Quantidade de comentários registrados |
| `GET lives/<uuid>/orders` | Pedidos da live, com filtro opcional `estado` |
| `GET lives/<uuid>/items` | Itens da live. Use `espera=1` para consultar somente os que têm posição na fila |

As consultas de comentários, pedidos e itens usam `pagina`, com 25 registros por página. Alterações usam bloqueio da linha e conferência de versão. Um conflito de versão retorna HTTP 409. Apenas rascunhos sem comentários processados, pedidos ou execução podem receber texto de até 150.000 caracteres. Uma operação de gravação registra atividade com referência da live, usuário e rastreio. O texto fica fora da listagem do painel e da auditoria.

O arquivamento é reversível e preserva o estado e os vínculos. Está disponível para lives concluídas e para rascunhos ou lives com erro sem pedidos, fora de processamento. A interface de gestão não aceita alteração direta de estado, criador ou pedidos.

### Painel e histórico

Todas as rotas abaixo exigem uma conta aprovada. As consultas globais excluem as lives arquivadas e usam a data da transmissão. A ordenação no histórico começa pelas lives mais recentes.

| Rota em `/api/v1/` | Resultado |
| --- | --- |
| `GET dashboard` | Resumos, data da leitura e indicadores do período completo (`0`) ou dos últimos `7`, `30` e `90` dias. Os intervalos fechados incluem hoje e trazem os totais dos dias anteriores de igual duração |
| `GET orders` | Pedidos por `estado`, `inicio` e `fim`. O filtro `excecao` inclui erros de envio. O filtro `erro` isola essas falhas |
| `GET order-items` | Itens da equipe com os mesmos filtros de data, estado do item e `espera=1` para a fila, inclusive itens parciais |
| `GET lives/<uuid>/summary` | Resumo, permissões, versão e indicação de texto salvo, sem o conteúdo original |
| `GET lives/<uuid>/activities` | Ações da equipe e do sistema vinculadas à live, com horário, autoria e código. Exclui transições internas das tarefas |

Pedidos, itens e atividades aceitam `pagina` e retornam até 25 registros. Os totais do painel usam consultas separadas para evitar que o número de comentários multiplique as quantidades dos itens. `espera` conta linhas na fila e `faltantes` soma as unidades restantes dessas linhas. `pendencias` combina pedidos em exceção ou erro, comentários ambíguos sem perfil e pedidos enviados com a situação ainda pendente. As falhas de envio já estão incluídas nesse total.

Os testes em `loja/test_painel.py` exercitam os limites de data, permissões, arquivo, agrupamento, filtros, paginação e privacidade. Para executar, use `python dev.py testar loja.test_painel` a partir da raiz.

## Interpretação de comentários

O módulo `loja/importacao` usa o cliente HTTPS do projeto, a API direta do Gemini e a fila PostgreSQL. Configure `GEMINI_API_KEY` e `GEMINI_MODEL` no servidor web e no worker. A interface de equipe utiliza as seguintes rotas autenticadas.

| Rota em `/api/v1/` | Função |
| --- | --- |
| `POST lives/<uuid>/prepare` | Recebe `versao` e opcionalmente `texto`. Sem texto usa o rascunho salvo. A substituição de dados anteriores exige `reimportar` igual a `true` |
| `GET lives/<uuid>/processing` | Retorna o estado da última tarefa, progresso, tentativas, resultado e mensagem de erro sanitizada |
| `GET lives/<uuid>` | Inclui o campo `processamento` para retomar o acompanhamento ao reabrir a tela |
| `GET lives/<uuid>/comments`, `orders` e `items` | Permitem conferir comentários classificados, pedidos preliminares e itens em páginas de 25 registros |

O worker executa a interpretação e a finalização. Cada lote contém até 60 comentários identificados, respeitando 32.000 unidades UTF-16 para instrução e entrada. Sequências ausentes ou externas ao lote invalidam a resposta. A fila faz até três tentativas por tarefa em falhas transitórias. A reserva é renovada entre lotes. A espera de uma chamada ao Gemini ocorre fora da transação de publicação.

Os lotes temporários ficam cifrados. A substituição dos comentários, eventos, itens e pedidos é atômica com a confirmação da tarefa. Os dados temporários são limpos ao concluir ou falhar em definitivo. A auditoria guarda referências internas, contadores e códigos de falha. O conteúdo definitivo dos comentários e o texto original ficam no PostgreSQL, acessíveis para a equipe aprovada.

A primeira sequência de cada item define sua prioridade. Uma alteração preserva essa origem. Repetições não somam unidades automaticamente. Um comentário ambíguo exige conferência. A conferência valida catálogo e estoque em uma tarefa separada. A importação não escreve no Bling.


## Conferência de pedidos

Rotas relativas a `/api/v1/lives/<uuid da live>/`. A equipe precisa de sessão aprovada. Toda alteração usa JSON, CSRF e a `versao` recebida na última consulta. Em caso de conflito HTTP 409, consulte novamente a live.

| Método | Caminho | Operação |
| --- | --- | --- |
| GET | `conference` | Pedidos, itens, origens, comentários, vínculos, saldos e horário da consulta. Com `?aguardar=1`, devolve só o andamento enquanto há uma tarefa ativa. |
| POST | `resolve` | Recalcula os itens existentes sem interpretar o texto. |
| POST | `order-items` | Inclui um item com `perfil`, `codigo`, `quantidade`, `variacao` e, opcionalmente, o UUID de um `comentario` ambíguo. |
| PATCH, DELETE | `order-items/<item>` | Corrige código, variação ou quantidade de 1 a 99, ou remove o item. |
| POST | `order-items/<item>/resolve-duplicate` | Confirma uma possível duplicidade. |
| POST | `comments/<comentario>/resolve` | Conclui uma revisão sem criar novas linhas. |

A tarefa `resolver_estoque` é agendada ao concluir a interpretação e em cada alteração com itens abertos e conexão ativa. O worker consulta o catálogo por código e saldos por ID em lotes de até 40, lê os detalhes dos produtos com variações e exige uma correspondência única. O saldo virtual tem preferência, inclusive se for zero. Na ausência desse campo é usado o saldo físico. Sem ambos, o saldo é zero. Falhas da API deixam as linhas pendentes de conferência, sem preço ou disponibilidade fictícios.

A publicação verifica a reserva da tarefa, o acesso do solicitante e a versão da live. O cálculo prioriza sequência inicial, data de criação e UUID. A equipe pode atualizar os vínculos sem perder a correção manual. Cada produto ou variação possui uma fila local. Como a consulta não informa quais pedidos protegidos já deram baixa, as unidades deles são descontadas antes da redistribuição. Essa escolha conservadora pode reduzir a disponibilidade mostrada se a baixa já estiver refletida no saldo retornado. Não há coordenação de reservas entre lives.

Para validar a integração em uma conta autorizada, conecte o Bling, use códigos conhecidos com e sem variação e compare os preços e saldos com os valores do ERP no instante da consulta. Os testes automatizados usam respostas fictícias.


## Envio de pedidos

Consulte o [guia de operação](../README.md#envio-de-vendas-ao-bling) antes de habilitar `BLING_ORDER_WRITES_ENABLED`. A opção começa desativada. A aplicação web e o worker conferem conexão, configuração, cinco verificações, modo automático, autorização da pessoa que solicitou a operação e acesso à escrita. Uma nova autorização do Bling invalida a consulta de estoque anterior.

O `GET /api/v1/lives/<live>/conference` inclui `versao` da live, disponibilidade e resultado do último lote em `envio` e a revisão de cada pedido em `pedidos[].envio.revisao`. A sessão da equipe e a proteção CSRF continuam obrigatórias para solicitar envios.

| Método e caminho | Campos JSON |
| --- | --- |
| `POST /api/v1/orders/<pedido>/send` | `confirmar` igual a `true`, `versao` e `revisao` do pedido. A ação depende do estado persistido. |
| `POST /api/v1/lives/<live>/send` | `confirmar` igual a `true`, `versao` e `pedidos` como objeto com UUIDs de pedido e suas revisões. |

A API bloqueia a live, valida toda a seleção e grava uma tarefa de envio. O worker executa os pedidos em sequência e salva o progresso individual. IDs, quantidades, preços e contato da venda vêm do banco. A chave por live e perfil é enviada em `numeroLoja` e consultada pelo filtro `numerosLojas[]`. O sistema confere a referência, o contato e o total dos produtos antes de reutilizar uma venda. Uma falha de rede após iniciar a criação deixa um marcador durável de resultado incerto. O sistema não repete a criação nesse estado. A API externa e o PostgreSQL não compartilham uma transação.

A identificação da venda e o bloqueio dos itens são persistidos antes de uma eventual alteração de situação. A falha nessa alteração mantém o pedido enviado com aviso. A atividade registra referências internas, responsável, rastreio e código, sem incluir os corpos das requisições ou credenciais. A situação no ERP pode causar efeitos de estoque. O Vizalis não envia uma movimentação de estoque separada.

Os testes em `loja.test_vendas` substituem o transporte HTTP. A homologação na conta autorizada ainda precisa confirmar o formato da referência, os escopos, o retorno da API e os efeitos da situação selecionada.
