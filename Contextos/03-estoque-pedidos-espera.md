# Estoque, pedidos e lista de espera

## Resolução de produtos

Após interpretar comentários, `LiveProcessingService::resolveExisting` lê itens não bloqueados, obtém token Bling e busca códigos distintos. `BlingApiClient` consulta produtos em lotes de 40; produtos com formato `V` exigem consulta de variações. A correspondência da variação normaliza caracteres e procura texto no nome/rótulo; só aceita um resultado único. Produto ausente vira `nao_encontrado`, variação sem correspondência única vira `variacao`.

Os saldos são consultados por ID de produto/variação; o cliente prefere `saldoVirtualTotal`, depois `saldoFisicoTotal` e usa zero se ausente. Campos e comportamento dependem da resposta efetiva do Bling: testes simulados não substituem homologação. Sem conexão, itens recebem `sem_bling`; numa falha de consulta, `erro_bling`. O sistema não inventa catálogo nem estoque para esses casos.

## Alocação e prioridade

`StockAllocator.php` e `allocate.ts` ordenam itens por `firstSeq` com desempate estável. Para cada chave de estoque (ID da peça/variação no Bling), distribuem o saldo disponível inteiro, sem contar uma unidade duas vezes dentro desse cálculo:

- `atendido`: quantidade integral disponível.
- `parcial`: parte disponível; recebe posição de espera para o restante e gera exceção no pedido.
- `espera`: nenhum saldo; recebe posição sequencial na espera.

Alterações do reducer mantêm a sequência inicial da linha. A lista é derivada do cálculo local de uma live, não é reserva no Bling nem coordenação garantida entre lives/processos externos. Ao recalcular, estoque e vínculos são consultados novamente. Verificar efeitos de itens já bloqueados e de operações externas antes de alterar a estratégia de alocação.

## Formação dos pedidos

O Laravel atual usa `OrderIdentity.php`: grupo `h:<instagram>` e chave determinística contendo UUID completo da live e hash do perfil. Assim, dois perfis ligados à mesma cliente geram grupos distintos. O TypeScript legado agrupava por cliente; a instrução da raiz menciona identidade por live+cliente. A diferença precisa de decisão contextual antes de ser alterada; veja [09](09-divergencias-cuidados.md).

Cada grupo consulta o vínculo de perfil e o cadastro da cliente. Exceções incluem cliente não identificada ou sem contato Bling, código não encontrado, variação não identificada, quantidade parcial, Bling indisponível, possível duplicidade não resolvida e comentário ambíguo não resolvido. Se houver exceções, o pedido é `excecao`; sem exceção e com ao menos um item integralmente atendido, `valido`; caso contrário, `espera`. Total soma quantidades alocadas dos itens `atendido` multiplicadas pelo preço. Itens `espera` não geram compra por si só. Frete não é automatizado.

`resolve` mantém pedidos `enviado`/`enviando` e itens bloqueados, e recria os demais grupos. A atualização envolve diversas chamadas e não é transacional. A conferência permite corrigir, excluir, incluir item, confirmar duplicidade, resolver comentário ou vincular cliente e então chama `resolve`.

## Envio

Na conferência, o botão aparece quando o modo está `automatico`, validado, e há pedidos `valido` ou `erro`. Ele chama `POST /api/v1/orders/{id}/send` sequencialmente. O endpoint exige também `BLING_ORDER_WRITES_ENABLED=true` no backend. O padrão documentado no `.env.example` é `false`. A importação não aciona esse botão nem faz envio automático: o texto de algumas telas descreve o objetivo futuro, não o fluxo atual.

`OrderSendingService.php` faz claim condicional de `valido`/`erro` para `enviando`, valida cliente e itens, procura previamente no Bling pelo `numeroLoja` correspondente à chave idempotente e reutiliza um pedido encontrado ou cria um novo pedido de venda. Tenta aplicar a situação configurada; registra ID, status, tentativa e bloqueia os itens. Se a situação falhar, o pedido pode ficar como `enviado` com erro/sinalização da situação. Falhas são registradas como `erro` quando possível. O claim e a consulta anterior reduzem duplicações, mas não provam atomicidade entre Bling e Supabase ou comportamento do provedor em todos os cenários de falha.

Código relacionado: `backend/app/Services/Bling/OrderSendingService.php`, `BlingOrderWriter.php`, `backend/tests/Feature/OrderSendApiTest.php` e `src/routes/_authenticated/conferencia.tsx`.

## Lista de espera

`lista-espera.tsx` consulta itens e clientes, agrupa atendidos/parciais/em espera por ID Bling ou fallback código/variação, apresenta situação, clientes e posição. É informativa e persiste como parte dos dados da live, sem transferência automática, alterações no Bling, envio de mensagem ou negociação. Itens sem consulta de estoque não devem ser apresentados como disponibilidade real.
