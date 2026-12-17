# 09 · Decisões, limites e pontos a validar

[Índice](README.md) · [Ambientes e operação](08-ambiente-testes-operacao.md)

Este capítulo reúne as decisões que mais afetam a operação. Use-o para revisar mudanças que possam alterar a ordem das compras, o destinatário de uma venda ou o estoque.

## O que preservar

| Decisão adotada | Exemplo de consequência | Onde verificar |
| --- | --- | --- |
| A sequência do texto determina a prioridade. | Corrigir uma quantidade preserva a primeira posição. Uma inclusão sem comentário de origem entra no fim. | [Redução](../back-end/loja/importacao/reducao.py) e [edição](../back-end/loja/conferencia/edicao.py) |
| O grupo do pedido é a combinação de live e perfil. | Dois perfis da mesma cliente mantêm pedidos e referências de venda separados. Alterar a chave pode prejudicar a localização de vendas anteriores. | [Publicação](../back-end/loja/importacao/publicacao.py) e [vendas](../back-end/loja/vendas/bling.py) |
| A IA propõe eventos e o Django decide o que aplicar. | Um código sem confirmação no comentário ou uma alteração sem alvo único pede revisão. | [Importação](02-fluxo-live-interpretacao.md) |
| Reimportar substitui a conferência após sucesso. | Para atualizar saldos e manter correções, use **Reprocessar**. | [Fluxo de importação](../back-end/loja/importacao/fluxo.py) |
| Uma linha parcial exige revisão. | Se restou uma unidade para uma solicitação de três, duas entram na espera. O valor daquela linha fica fora do total. | [Estoque e espera](03-estoque-pedidos-espera.md) |
| A confirmação do pedido e a mudança de situação são etapas distintas. | Um pedido enviado com situação pendente aparece simultaneamente em enviados e pendências. | [Fluxo de vendas](../back-end/loja/vendas/fluxo.py) |
| A demonstração cobre parte do sistema. | Pelo servidor, uma pessoa pode efetivar um vínculo real mesmo estando em uma live de exemplo. | [Telas e navegação](04-telas-navegacao.md) |

## Limites importantes para o uso diário

**Importação.** O modelo recebe um lote de cada vez. Mudanças que dependem de mensagens distantes, abreviações e variações de tamanho ou cor podem exigir revisão mesmo após uma resposta válida. O texto definitivo fica no banco. Verifique os dados antes de enviá-los para interpretação.

**Estoque.** O cálculo reflete o instante da consulta e vale para uma live. Outras transmissões, o balcão e outros canais podem disputar o mesmo saldo. O recálculo conserva quantidades de pedidos protegidos e pode subestimar a disponibilidade depois de uma baixa no ERP. Verifique a hora da leitura e confira o saldo no Bling quando houver divergência.

**Espera e encerramento.** Um grupo com linhas atendidas e outras inteiramente em espera pode ter a venda das atendidas confirmada. Um grupo exclusivamente em espera impede a conclusão automática enquanto continuar nesse estado. A negociação de espera, contato com clientes e frete ficam com a equipe.

**Envio.** O PostgreSQL e o Bling confirmam operações separadamente. Uma interrupção após a criação pode deixar uma venda existente sem confirmação local. O sistema marca a incerteza e busca pela referência antes de qualquer nova criação. Se a consulta retornar dados divergentes, confira a empresa, referência, contato e valor no ERP. Evite criar uma segunda venda para contornar a falha.

## O que foi verificado e o que depende da loja

Registro da revisão de 17/12/2026, sobre o código da aplicação em `3428cd3`.

| Evidência | O que permite concluir |
| --- | --- |
| `python dev.py testar` em PostgreSQL local de testes | 134 testes passaram. A verificação de sistema do Django terminou sem problemas. Os testes de provedores usam respostas controladas. |
| Consulta ao site publicado após a configuração das credenciais | Login e recursos públicos responderam. A saúde indicou banco acessível e worker ativo. Rotas privadas verificadas exigiram sessão. Esse registro descreve aquele momento. |
| Configuração do servidor | As variáveis do Gemini e do aplicativo Bling foram cadastradas. A escrita de vendas ficou desativada. O estado atual da autorização deve ser consultado no painel. |

### Antes da primeira venda real

- [ ] Confirmar a empresa correta no Bling e obter **5 de 5 aprovados** nos testes de leitura.
- [ ] Comparar código, variação, preço e saldo de peças conhecidas com a conferência. Incluir um caso de duas pessoas disputando a mesma peça.
- [ ] Conferir a interpretação de uma amostra fictícia com mudança de quantidade, repetição e cancelamento. O teste do Gemini consome cota.
- [ ] Em conta de homologação autorizada, verificar permissões de inclusão e mudança de situação, localização por `numeroLoja` e efeito da situação sobre o estoque.
- [ ] Conferir que uma nova consulta ao pedido já criado recupera a mesma venda. Validar falhas de comunicação com simulações controladas.
- [ ] Confirmar a decisão da loja sobre situação de venda e liberação da escrita. Manter o modo Teste até essa decisão.

A recuperação de senha publicada também depende da configuração de SMTP e da confirmação de entrega em uma conta de teste. O recebimento de um arquivo na caixa local não comprova entrega de e-mail em produção.

## Como escolher os testes de uma mudança

| Área | Testes de referência em `back-end/` |
| --- | --- |
| Acesso, aprovação e limites | [contas/test_acesso.py](../back-end/contas/test_acesso.py) e [concorrência](../back-end/contas/test_concorrencia.py) |
| Dados da loja e perfis | [loja/tests.py](../back-end/loja/tests.py) e [test_clientes.py](../back-end/loja/test_clientes.py) |
| Lives, métricas e filtros | [test_lives.py](../back-end/loja/test_lives.py) e [test_painel.py](../back-end/loja/test_painel.py) |
| Comentários, prioridades e filas | [test_importacao.py](../back-end/loja/test_importacao.py) e [test_conferencia.py](../back-end/loja/test_conferencia.py) |
| Provedores e vendas | [test_integracoes.py](../back-end/loja/test_integracoes.py), [test_renovacao.py](../back-end/loja/test_renovacao.py) e [test_vendas.py](../back-end/loja/test_vendas.py) |
| Infraestrutura e inicialização | [infra/tests.py](../back-end/infra/tests.py), [concorrência](../back-end/infra/test_concorrencia.py) e [test_render.py](../back-end/infra/test_render.py) |

Para mudanças visuais, confira também as páginas afetadas no navegador com a sessão e o papel adequados. Ao revisar esta pasta, registre a data, o comportamento observado e os testes executados. Mantenha as evidências históricas separadas do estado atual da loja.
