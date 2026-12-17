# 03 · Conferência, estoque, pedidos e espera

[Índice](README.md) · [Próximo · Telas](04-telas-navegacao.md)

**Cada perfil tem seu próprio pedido em cada live.** Se uma cliente usa dois perfis na mesma transmissão, a equipe vê dois pedidos. O vínculo permite identificar a cliente sem unir as duas posições de compra.

## Como conferir uma live

1. Aguarde a consulta de estoque e confira a data da leitura. Se o Bling foi conectado depois da importação, use **Reprocessar**.
2. Em **Exceções**, vincule o perfil à cliente com contato no Bling. Revise código, variação, quantidade e avisos de possível duplicidade. Confira se uma repetição significava uma compra adicional antes de alterar o total.
3. Em **Ambíguos**, inclua os itens que faltarem e depois clique em **Marcar como revisado**. Adicionar item e concluir a revisão são ações independentes. Para mensagens sem autor, confirme o perfil antes de associar a compra.
4. Em **Lista de espera**, abra **Ver fila** para entender quem recebeu saldo e quanto falta. A equipe decide como negociar a espera.
5. Confira novamente os totais e o que mudou após as correções. Se a venda estiver liberada, revise a seleção inteira antes de confirmar.

Uma linha incluída a partir de um comentário ambíguo herda a posição desse comentário. A inclusão avulsa vai para o fim. Editar preserva a prioridade. A lógica fica em [edicao.py](../back-end/loja/conferencia/edicao.py).

## Consulta de produtos e saldos

[fluxo.py](../back-end/loja/conferencia/fluxo.py) agenda `resolver_estoque` após a interpretação ou uma alteração com itens abertos e conexão disponível. A publicação verifica a reserva, a versão e a autorização usada na consulta.

- [catalogo.py](../back-end/loja/conferencia/catalogo.py) consulta códigos e IDs de saldo em lotes de até 40. Em produtos com variações, busca os detalhes e exige uma única opção ativa compatível com o rótulo, nome ou código indicado.
- Cada peça resolvida recebe o ID do produto ou da variação, nome e preço. A variação só herda o preço do produto pai quando a resposta indica essa herança. Preço ausente ou negativo exige correção.
- O cálculo usa `saldoVirtualTotal`, inclusive quando vale zero. Se ausente, tenta `saldoFisicoTotal`. Uma leitura válida sem saldo informado para a peça resulta em zero. Uma falha na consulta gera um aviso próprio.
- `pendente` indica consulta por concluir. `sem_bling`, `erro_bling`, `nao_encontrado` e `variacao` exigem verificar conexão, resposta, código ou escolha da variação. Nenhum desses estados comprova falta de estoque.

## Prioridade e exemplo de cálculo

[alocacao.py](../back-end/loja/conferencia/alocacao.py) separa os saldos pelo ID do produto ou variação no Bling. A ordem usa `primeira_sequencia`, depois criação do item e UUID. Antes de redistribuir, desconta as unidades alocadas a pedidos protegidos. Essa regra pode reduzir a disponibilidade exibida quando a baixa já aparece no saldo do ERP.

Exemplo fictício com três unidades disponíveis da mesma peça a R$ 20,00. Os perfis estão identificados e não há outras pendências.

| Ordem | Solicitadas | Alocadas | Faltam | Item | Posição na espera | Valor no total |
| --- | ---: | ---: | ---: | --- | --- | ---: |
| 1ª | 2 | 2 | 0 | `atendido` | — | R$ 40,00 |
| 2ª | 3 | 1 | 2 | `parcial` | 1ª | R$ 0,00 |
| 3ª | 1 | 0 | 1 | `espera` | 2ª | R$ 0,00 |

A fila tem **duas linhas e três unidades faltantes**. O painel registra duas peças integralmente atendidas. A linha parcial deixa o segundo pedido em exceção. A posição na fila informa a prioridade dentro da live. Não há reserva no ERP, transferência automática para outra live ou aviso automático à cliente.

## Como se forma o estado do pedido

- `excecao` prevalece quando faltam cliente ou contato, há comentário ambíguo, duplicidade pendente, item parcial, problema de consulta ou total inválido.
- `valido` exige pelo menos uma linha integralmente atendida e ausência de exceções. Pode haver outra linha inteiramente em espera. Só as linhas `atendido` compõem o total e seguem para a venda.
- `espera` indica que nenhuma linha foi integralmente atendida e não restou outra exceção. Sem itens e sem ambiguidades, o grupo aberto é removido no recálculo.
- `enviando`, `enviado` e `erro` registram o ciclo de envio. Uma criação incerta permanece protegida mesmo quando aparece em falhas.

## Do clique à confirmação no Bling

As [condições de liberação](06-integracao-bling.md) são verificadas no servidor. O modo automático continua exigindo confirmação na Conferência.

1. [envio.js](../front-end/js/envio.js) apresenta uma ação individual ou um lote com os pedidos elegíveis da live, inclusive fora do filtro visível. As situações pendentes são tratadas individualmente.
2. [api.py](../back-end/loja/vendas/api.py) confere a versão da live, a revisão de cada pedido, o acesso e a seleção completa antes de enfileirar. Usa contato, itens, quantidades e preços do banco. Uma seleção inválida impede o agendamento do lote.
3. [fluxo.py](../back-end/loja/vendas/fluxo.py) processa cada pedido em ordem e salva o progresso. A chave estável combina o UUID da live e o SHA-256 do perfil normalizado. Ela é enviada em `numeroLoja` e pesquisada por `numerosLojas[]` antes de criar uma venda.
4. [bling.py](../back-end/loja/vendas/bling.py) só reaproveita uma venda compatível com a referência, o contato e o total dos produtos. Antes de criar, consulta o saldo novamente. A data da nova venda é a data local do envio.
5. A identificação da venda e o bloqueio dos itens são gravados antes de uma eventual mudança de situação. Uma falha em outro pedido preserva os sucessos do lote.

| Resultado | Próxima ação |
| --- | --- |
| Saldo mudou ou houve recusa explícita | Confira o motivo, corrija, reprocesse quando necessário e revise o pedido antes de confirmar de novo. |
| A criação ficou sem resposta conclusiva | Use **Localizar venda no Bling**. Com `criacao_incerta` o servidor apenas consulta a referência. Se houver divergência, confira a venda no ERP. |
| Venda confirmada com `SITUACAO_PENDENTE` | Use **Atualizar situação no Bling**. O servidor confere a situação existente antes de solicitar a mudança. Preserve o pedido enviado. |

[regras.py](../back-end/loja/vendas/regras.py) permite concluir a live quando existe pelo menos um pedido enviado, todos estão enviados sem erro e não há ambiguidades por revisar. Um pedido exclusivamente em espera ainda impede essa condição. Arquivamento é uma ação separada no Histórico.

**Testes de referência** · [Conferência](../back-end/loja/test_conferencia.py) e [vendas](../back-end/loja/test_vendas.py).
