# 01 · Visão geral e arquitetura

[Índice](README.md) · [Próximo · Importação](02-fluxo-live-interpretacao.md)

O Vizalis é uma aplicação web para uma equipe e uma loja. As pessoas trabalham nos mesmos cadastros e nas mesmas lives. O criador fica registrado para consulta. Cada pessoa entra com sua conta e recebe permissões de acordo com seu papel. A conexão com o Bling é compartilhada.

## Tecnologias em uso

| Camada | Implementação | Onde começar |
| --- | --- | --- |
| Interface | HTML, CSS e JavaScript sem framework. Páginas independentes e scripts carregados com `defer` | [front-end](../front-end/README.md) |
| Aplicação | Python 3.12 e Django 5.2.20. Rotas de páginas, API JSON, sessões e regras de negócio | [config/urls.py](../back-end/config/urls.py) e [dependências](../back-end/requirements.txt) |
| Banco | PostgreSQL com o ORM do Django e o driver psycopg 3. No desenvolvimento há uma instância local. Em produção o banco fica no Neon | [modelos da loja](../back-end/loja/models.py) |
| Processamento | Um processo Python chamado **worker** busca tarefas persistidas no PostgreSQL | [fila.py](../back-end/infra/fila.py) |
| Interpretação | Chamadas HTTPS do servidor à API do Google Gemini. O resultado é uma lista de eventos validada em Python | [interpretador.py](../back-end/loja/importacao/interpretador.py) |
| ERP | API v3 do Bling com OAuth. Fornece contatos, catálogo, preços, saldos, situações e operações de venda | [integrações](../back-end/loja/integracoes) |
| Publicação | Uma imagem Docker no Render. Waitress atende o Django via WSGI e WhiteNoise entrega recursos estáticos | [Dockerfile](../back-end/Dockerfile) e [render_start.py](../back-end/render_start.py) |

As referências do projeto anterior a React, TanStack, PHP/Laravel, Supabase e Lovable são históricas. O fluxo atual dispensa esses serviços e ferramentas, inclusive para autenticação, banco, IA e compilação da interface.

## Como os componentes se comunicam

```mermaid
flowchart TD
    A["Navegador da equipe"] -->|"HTML e API na mesma origem"| B["Django via Waitress"]
    B -->|"Sessões, cadastros e tarefas"| C[("PostgreSQL")]
    D["Worker Django"] -->|"Reserva tarefas e grava resultados"| C
    D -->|"Interpreta comentários"| E["Google Gemini"]
    D -->|"Catálogo, estoque e vendas autorizadas"| F["Bling"]
    B -->|"Autorização, testes e busca de contatos"| F
    B -->|"Teste administrativo"| E
    D -->|"Recuperação de senha, quando configurada"| G["SMTP"]
```

O navegador pede a página ao Django. [config/urls.py](../back-end/config/urls.py) verifica a sessão antes de devolver o HTML. WhiteNoise publica os recursos de `css/`, `js/` e `assets/`. O cliente [api.js](../front-end/js/api.js) chama `/api/v1/` na mesma origem, com cookies de sessão e proteção CSRF nas gravações.

**Em uma consulta simples**, como abrir o painel, o Django lê os dados e responde na própria requisição. **Em uma operação demorada**, como interpretar uma live, registra uma tarefa e devolve o andamento. O navegador pode ser fechado. Quando a pessoa volta, a página consulta o progresso salvo. O trabalho avança enquanto houver um worker ativo.

## Responsabilidades do código

Os caminhos abaixo partem de [back-end](../back-end).

| Módulo | Responsabilidade |
| --- | --- |
| [config](../back-end/config) | Ambientes, rotas, proteção das páginas, cabeçalhos e tratamento de falhas |
| [contas](../back-end/contas) | Usuários, aprovação, sessão, limite de tentativas e recuperação de senha |
| [loja/lives](../back-end/loja/lives) | Criação, rascunho, histórico, indicadores e regras de arquivamento |
| [loja/importacao](../back-end/loja/importacao) | Separação das mensagens, lotes para a IA, aplicação dos eventos e publicação da conferência |
| [loja/clientes](../back-end/loja/clientes) | Cadastro, busca, contatos do Bling e vínculo permanente de perfis |
| [loja/conferencia](../back-end/loja/conferencia) | Catálogo, alocação do saldo, edição, revisão e cálculo de exceções |
| [loja/integracoes](../back-end/loja/integracoes) | Cliente HTTP, autorização, renovação de tokens, testes e modo de operação |
| [loja/vendas](../back-end/loja/vendas) | Validação, envio, recuperação por referência e atualização de situação |
| [infra](../back-end/infra) | Fila, sinal do worker, auditoria, criptografia e diagnóstico |

## Onde uma mudança deve ser feita

Para alterar, por exemplo, o cálculo de uma quantidade parcial, comece em [alocacao.py](../back-end/loja/conferencia/alocacao.py). Verifique como [consultas.py](../back-end/loja/lives/consultas.py) soma as unidades, como [regras.py](../back-end/loja/vendas/regras.py) limita a venda e como [a fila na tela](../front-end/js/lista-espera.js) exibe o restante. Exercite os testes de conferência, painel e vendas. O simulador JavaScript tem regras próprias e deve ser revisado separadamente.

O [guia de operação](08-ambiente-testes-operacao.md) mostra como iniciar o conjunto e verificar a versão publicada. O [mapa de dados](07-dados-api.md) detalha as relações e as rotas.
