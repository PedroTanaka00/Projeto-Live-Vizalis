# 07 · Dados e API

[Índice](README.md) · [Próximo · Operação](08-ambiente-testes-operacao.md)

O Django acessa o PostgreSQL com seu ORM. O navegador trabalha com a API JSON do próprio site. Para entender uma alteração de estrutura, confira os modelos e as migrações de [contas](../back-end/contas/migrations), [loja](../back-end/loja/migrations) e [infra](../back-end/infra/migrations).

## Relações principais

```mermaid
erDiagram
    Usuario ||--o{ Live : cria
    Live ||--o{ Comentario : recebe
    Comentario ||--o{ EventoIA : origina
    Comentario }o--o{ ItemPedido : explica
    Live ||--o{ Pedido : agrupa
    Cliente ||--o{ PerfilInstagram : possui
    Cliente |o--o{ Pedido : identifica
    Pedido ||--o{ ItemPedido : contem
    Live ||--o| Importacao : acompanha
    Tarefa ||--o| Importacao : processa
    Importacao ||--o{ LoteInterpretado : armazena
    Configuracao ||--o| ConexaoBling : controla
```

Na leitura do diagrama, uma cliente pode ter vários perfis e um pedido pode existir antes de a cliente ser identificada. Uma linha de pedido pode guardar vários comentários de origem. O vínculo do pedido com o perfil é representado pelo grupo `h:perfil` da live e pelo campo `perfil` dos itens.

| Modelos | Dados e garantias |
| --- | --- |
| [Usuario e LimiteAcesso](../back-end/contas/models.py) | E-mail, papel, ativação, versão de acesso e contadores temporários. As sessões são gerenciadas pelo Django. |
| [Cliente e PerfilInstagram](../back-end/loja/models.py) | Nome e busca normalizada, documento cifrado com índice próprio, contato Bling único opcional e perfil único. |
| `Live` | UUID, criador, título, data, texto original, execução, arquivamento, horário da verificação e autorização usada na consulta de estoque. |
| `Comentario` e `EventoIA` | Sequência única dentro da live. Texto, linha, perfil, classificação, observação e revisão. Eventos ordenados com tipo e dados em JSON. |
| `Importacao` e `LoteInterpretado` | Uma importação atual por live e tarefa. Guarda o estado anterior, modelo e progresso. Eventos temporários cifrados e índice único por lote da importação. |
| `Pedido` | Um grupo por live e perfil. Total decimal, exceções, referência única, tentativas, resultado incerto, ID da venda e situação pretendida. Uma venda enviada exige identificação e data. |
| `ItemPedido` | Código, variação, preço decimal, quantidade de 1 a 99, alocação limitada ao solicitado, origens, prioridade, espera, duplicidade, edição manual e bloqueio. |
| `Configuracao` e `ConexaoBling` | Uma configuração da loja com ID 1, modo, resultados e situação. A conexão guarda assinatura do aplicativo, autorização, tokens cifrados, expiração e controle das chamadas. |
| [Tarefa, SinalWorker e Atividade](../back-end/infra/models.py) | Fila, reserva, tentativas, andamento, sinal de execução e histórico por ação, usuário, referências e rastreio. Só uma tarefa em espera ou execução por live. |

### Estados gravados

| Entidade | Valores |
| --- | --- |
| Conta | `pendente`, `equipe`, `admin`, `revogado` |
| Live | `rascunho`, `interpretando`, `conferencia`, `concluida`, `erro`. O campo `arquivada_em` é independente. |
| Tarefa | `aguardando`, `executando`, `concluida`, `falhou` |
| Item | `pendente`, `atendido`, `parcial`, `espera`, `nao_encontrado`, `variacao`, `sem_bling`, `erro_bling` |
| Pedido | `valido`, `excecao`, `espera`, `enviando`, `enviado`, `erro` |
| Loja | `teste` ou `automatico`. A liberação de escrita no ambiente é uma verificação adicional. |

## Convenções de comunicação

As rotas das tabelas usam o prefixo `/api/v1/` e não levam barra no fim. Substitua `{live}`, `{pedido}`, `{cliente}`, `{usuario}`, `{item}`, `{comentario}` e `{tarefa}` pelos respectivos UUIDs. `{perfil}` e `{etapa}` são textos.

- [api.js](../front-end/js/api.js) usa cookies da mesma origem. Antes de gravar, obtém `data.csrf` em `bootstrap` e envia `X-CSRFToken` e JSON. As rotas de operação exigem conta aprovada. As funções administrativas exigem `admin`.
- Sucesso retorna `data`. Falhas trazem `error.code`, `error.message` e `error.request_id`. O cabeçalho `X-Request-ID` permite correlacionar a requisição com [o registro do servidor](../back-end/config/middleware.py).
- Em alterações de live ou cliente que exigem `versao`, devolva o valor recebido na leitura mais recente. Em HTTP 409, confira o código do conflito antes de tentar de novo. A venda exige também uma `revisao` por pedido.
- O parâmetro `pagina` começa em 1. Clientes locais retornam até 20 registros por página. Comentários, itens, pedidos e atividades paginadas retornam até 25. A lista geral de lives devolve os resumos filtrados, e a tela organiza as páginas.

## Infraestrutura e acesso

Fontes em [config/urls.py](../back-end/config/urls.py) e [contas/urls.py](../back-end/contas/urls.py).

| Método | Caminho | Uso |
| --- | --- | --- |
| GET | `health`, `bootstrap` | Saúde do banco e worker, ou token CSRF |
| POST | `diagnostics` | Teste da fila exclusivo do desenvolvimento local |
| GET | `diagnostics/{tarefa}` | Resultado do teste local da mesma sessão |
| GET | `auth/inicial`, `me` | Primeiro cadastro local ou dados da própria sessão, inclusive pendente |
| POST | `auth/cadastro`, `auth/login`, `auth/logout` | Cadastro, entrada e saída |
| POST | `auth/recuperar-senha`, `auth/redefinir-senha`, `auth/alterar-senha` | Enviar link, redefinir com token ou trocar com senha atual |
| GET | `admin/team`, `admin/atividades` | Administração da equipe e últimas 30 operações de acesso |
| POST | `admin/team/{usuario}/staff-access` | Administrador concede ou revoga acesso pelo booleano `ativo` |

## Clientes e vínculos

Rotas de [clientes/urls.py](../back-end/loja/clientes/urls.py).

| Método | Caminho | Uso |
| --- | --- | --- |
| GET, POST | `customers` | Listar ou cadastrar por nome ou contato |
| POST | `customers/search` | Pesquisar por `q`, `aba` e `pagina` no corpo da requisição |
| GET, PATCH, DELETE | `customers/{cliente}` | Detalhar, editar nome ou excluir cadastro elegível |
| POST | `customers/{cliente}/bling` | Associar `contato` com a `versao` do cadastro |
| POST | `customer-links` | Vincular o perfil por `cliente`, `nome` ou `contato`. Confirmação de transferência usa `anterior` |
| POST | `customer-links/resolve` | Resolver até 50 perfis por consulta |
| DELETE | `customer-links/unlink`, `customer-links/{perfil}` | Remover o vínculo identificado por `vinculo` |
| GET, POST | `bling/contacts` | Consultar contatos do ERP. Prefira o corpo do POST para dados pessoais |

## Lives, conferência e envio

Fontes em [lives/urls.py](../back-end/loja/lives/urls.py), [conferencia/api.py](../back-end/loja/conferencia/api.py) e [vendas/api.py](../back-end/loja/vendas/api.py).

| Método | Caminho | Uso |
| --- | --- | --- |
| GET | `dashboard`, `orders`, `order-items` | Indicadores e consultas globais. Pedidos e itens aceitam período e estado. Use `espera=1` em itens para a fila |
| GET, POST | `lives` | Listar por `q`, `inicio`, `fim`, `estado` e `arquivo` ou criar com título, data e chave opcional |
| GET, PATCH | `lives/{live}` | Obter detalhes com texto ou alterar dados permitidos, rascunho ou arquivo |
| GET | `lives/{live}/summary`, `lives/{live}/activities` | Resumo sem texto original e histórico de ações |
| POST | `lives/{live}/prepare` | Agendar interpretação ou reimportação confirmada |
| GET | `lives/{live}/processing` | Acompanhar a última interpretação |
| GET | `lives/{live}/comments`, `lives/{live}/comment-count` | Comentários em ordem, com filtro opcional `tipo`, ou contagem |
| GET | `lives/{live}/orders`, `lives/{live}/items` | Pedidos e itens da transmissão |
| GET | `lives/{live}/conference` | Conferência consolidada com revisão dos pedidos. `aguardar=1` permite consultar o andamento durante tarefas |
| POST | `lives/{live}/resolve` | Recalcular os itens existentes |
| POST | `lives/{live}/order-items` | Incluir item, opcionalmente com o comentário de origem |
| PATCH, DELETE | `lives/{live}/order-items/{item}` | Corrigir ou remover item aberto |
| POST | `lives/{live}/order-items/{item}/resolve-duplicate` | Confirmar revisão da duplicidade |
| POST | `lives/{live}/comments/{comentario}/resolve` | Encerrar revisão do comentário |
| POST | `orders/{pedido}/send` | Confirmar ação individual com `confirmar` verdadeiro, `versao` e `revisao` |
| POST | `lives/{live}/send` | Confirmar lote com `confirmar` verdadeiro, `versao` e mapa `pedidos` de UUID para revisão |

## Configurações e integrações

Em [integracoes/urls.py](../back-end/loja/integracoes/urls.py), os GET abaixo são da equipe aprovada. Os POST são administrativos.

| Método | Caminho | Uso |
| --- | --- | --- |
| GET | `settings`, `bling/status`, `operation-logs` | Configuração, conexão e últimas 30 atividades das integrações |
| POST | `bling/authorization`, `bling/disconnect` | Iniciar autorização ou desconectar |
| POST | `bling/tests/{etapa}` | `autenticacao`, `clientes`, `produtos`, `estoque` ou `situacoes` |
| POST | `settings/sales-status` | Definir situação por `id` em texto. Vazio mantém o padrão do Bling |
| POST | `settings/automatic-mode`, `settings/test-mode` | Alterar o modo compartilhado da loja |
| POST | `gemini/test` | Executar teste com uma mensagem fictícia e consumo de cota |

O retorno OAuth é a exceção ao prefixo. `GET /api/public/bling/callback` valida o estado e a sessão administrativa e redireciona para a interface. Veja o [fluxo de autorização](06-integracao-bling.md).
