# Telas e navegação

As rotas autenticadas ficam em `src/routes/_authenticated/`; layout, menu e ações globais estão em `src/components/app-shell.tsx`. TanStack Query usa as chaves e chamadas em `src/lib/queries.ts`; `api-client.ts` envia bearer Supabase para `VITE_API_BASE_URL/api/v1`. O parâmetro de busca `live` seleciona a live em Importar, Conferência e Lista de Espera. Verifique estados de erro e carregamento no código de cada tela ao modificá-la.

| Tela | Arquivo e comportamento |
| --- | --- |
| Entrar/criar conta/esqueci senha | `src/routes/auth.tsx`. Supabase Auth por e-mail/senha, cadastro com nome, confirmação quando exigida e envio de link de recuperação. |
| Redefinir senha | `src/routes/reset-password.tsx`. Reage à sessão/evento de recuperação e chama `updateUser`; campo exige mínimo de oito caracteres na UI. |
| Aguardando aprovação | `route.tsx` autenticada consulta `/me`; sessão sem papel vê mensagem, opção de verificar novamente e sair. Usuário sem sessão vai para `/auth`. |
| Dashboard | `dashboard.tsx` consulta lives, todos os itens/pedidos e configurações; calcula indicadores no navegador e mostra cinco lives recentes com links para conferência. Contagens são agregações do estado armazenado, não auditoria financeira do Bling. |
| Nova Live | `nova-live.tsx`: título, data e criação via `POST /lives`; sucesso abre Importar com a live criada. |
| Importar comentários | `importar.tsx`: seleciona live, mostra texto salvo, recebe comentários, executa `prepare` → chunks → `finalize`, apresenta progresso, resumo e comentários classificados. Não dispara envio. |
| Conferir pedidos e exceções | `conferencia.tsx`: mostra exceções, válidos, enviados e apenas espera; reprocessa, vincula cliente, cria/edita/remove itens, confirma duplicidade e marca comentário ambíguo como revisado. No modo automático validado expõe envio manual em lote via endpoint Laravel. |
| Lista de espera | `lista-espera.tsx`: agrupa itens por produto/variação e exibe atendidas e aguardando por live; não negocia nem altera estoque. |
| Clientes | `clientes.tsx`: lista e filtra cadastros e perfis, mostra perfis ainda não vinculados a partir dos itens, permite associar e remover vínculos. |
| Histórico | `historico.tsx`: calcula números por live a partir de itens e pedidos; busca contagem de comentários por live e abre comentários, pedidos e espera. |
| Configurações e Bling | `configuracoes.tsx`: modo, estado OAuth, conectar/desconectar, cinco testes, administração de equipe e últimas 30 operações. Fluxo misto Laravel/Server Functions; detalhes abaixo. |

## Conferência e identificação

`LinkCustomerDialog` pesquisa contatos reais no Bling pela API Laravel, permite escolher cliente já salva ou cadastrar apenas nome. Um cadastro só com nome continua sem contato Bling, portanto não habilita envio. Um perfil pode ser associado permanentemente a uma cliente; uma cliente pode ter vários perfis. Alterações na conferência chamam `resolve` depois da mutação, mantendo o conteúdo manual. Itens bloqueados não podem ser editados/removidos pelos endpoints de edição.

Na lista de comentários ambíguos, a interface oferece adicionar um ou mais itens e marcar o comentário como revisado. A criação de item e a marcação do comentário são operações separadas; adicionar um item não encerra automaticamente a revisão. A conferência distingue envios confirmados, ignorados e falhas, e informa falhas de carregamento em vez de mostrá-las como ausência de pedidos.

## Configurações em detalhe

Os testes são autenticação, clientes, produtos, estoque e situação de vendas; produto/estoque recebem um código real. A tela mostra resultados de `app_settings.test_results`; testes fazem consultas reais quando acionados e registram resultado. Admin pode gerenciar acesso da equipe, conexão e modo; membros comuns podem consultar informações permitidas. O modo teste consulta serviços configurados, mas não deve criar pedido nem alterar estoque. O modo automático só pode ser ativado pela função legada após os cinco testes e conexão; a escrita Laravel tem flag adicional.

O status Bling vem de Laravel, enquanto iniciar OAuth, desconectar, testes e ativação automática usam funções TanStack. Voltar ao modo teste, equipe e logs usam Laravel. Não supor que o callback Laravel é o callback publicado. O texto visual que diz que pedidos seguem sozinhos ou são criados sem aprovação individual não descreve o fluxo atual da importação.

## Indicadores

No dashboard, lives são o total das lives retornadas; pedidos processados excluem `espera`; clientes atendidas são pares live/perfil com item `atendido`; peças atendidas somam `allocated_qty` apenas desses itens. Sem estoque e espera são derivados de `wait_position`; exceções incluem `excecao`/`erro`; enviados contam status `enviado`. Histórico usa cálculos próprios, inclusive soma de quantidades pedidas. Portanto esses números não são sinônimo de vendas faturadas ou de totais do ERP.
