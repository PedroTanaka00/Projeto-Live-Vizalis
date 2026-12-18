# 02 · Da criação da live à interpretação dos comentários

[Índice](README.md) · [Próximo · Pedidos e espera](03-estoque-pedidos-espera.md)

A equipe organiza as mensagens antes de colá-las em **Importar comentários**. O sistema recebe texto manualmente. A sequência das mensagens no texto determina quem tem prioridade na disputa por uma peça. O Vizalis não captura a transmissão nem busca horários no Instagram.

## Como preparar o texto

**Ao copiar do Instagram**, cole os blocos na ordem original. Um bloco como o seguinte vira uma única linha em **Comentários classificados**, com `@perfil_teste.7` na coluna **Perfil** e `TC005 2 unidades` em **Comentário**.

```text
Foto do perfil de perfil_teste.7\
perfil_teste.7\
TC005 2 unidades\
Responder
```

O leitor remove as barras finais da cópia, ignora avisos de entrada e separa os blocos pelos cabeçalhos e por **Responder**. O nome repetido e a legenda da foto não são enviados ao Gemini como comentários. Uma menção dentro da mensagem mantém o autor do bloco. Se os nomes do cabeçalho divergirem, confira o texto antes de processar. O original fica salvo para consulta.

Para uma live já importada com todos os registros sem perfil, abra **Importar comentários** e confira o texto salvo. Use **Reimportar comentários** para refazer a leitura. Essa operação consome cota de IA quando há perfis identificados e substitui as correções manuais após o sucesso. **Reprocessar** na Conferência preserva a leitura anterior.

### Formato manual

Exemplo fictício, em ordem de chegada.

```text
@perfil_a: quero 2 BR001 dourado
@perfil_b: quero 1 BR001 dourado
@perfil_a: mude BR001 dourado para 3 unidades
@perfil_c
quero AN007 tamanho 18
BR009
```

O leitor identifica cinco mensagens. A linha isolada `@perfil_c` atribui a quarta mensagem ao perfil. A última contém um possível código sem autor e vai para revisão. Se a terceira mensagem for interpretada como alteração, o pedido de `perfil_a` passa a três unidades e mantém a prioridade da primeira mensagem. O tamanho do anel precisa ser conferido como variação.

[leitura.py](../back-end/loja/importacao/leitura.py) ignora linhas vazias, aceita formas como `@perfil: mensagem` e `perfil: mensagem` e normaliza o perfil para minúsculas sem arroba. O campo `sequencia` começa em 1. Um perfil isolado vale para a próxima mensagem sem identificação própria. Uma linha sem autor recebe `ambiguo` quando parece conter código, ou `ignorar` nos demais casos. Ela não segue para o Gemini nem cria pedido automaticamente.

## O que cada ação faz

| Ação | Caminho no servidor | Resultado |
| --- | --- | --- |
| **Nova live** | `POST /api/v1/lives` | Valida título de até 100 caracteres e data, registra o criador e inicia em `rascunho`. Uma `chave` opcional permite recuperar a mesma criação ao repetir os mesmos dados pela mesma conta. |
| **Salvar rascunho** | `PATCH /api/v1/lives/{live}` | Salva até 150.000 caracteres em uma live ainda sem execução, comentários ou pedidos. Não consome IA. |
| **Processar comentários** | `POST /api/v1/lives/{live}/prepare` | Recebe `versao` e, opcionalmente, `texto`. Sem texto usa o que foi salvo. Cria a tarefa `interpretar_live`. |
| **Acompanhar** | `GET /api/v1/lives/{live}/processing` | Informa tentativas, mensagens, lotes concluídos, sinal do worker e resultado ou motivo da falha. |
| **Reimportar comentários** | Mesmo `prepare` com `reimportar: true` | Exige confirmação se já há comentários ou pedidos. Recria os dados da conferência somente após validar a nova interpretação. |
| **Reprocessar** | `POST /api/v1/lives/{live}/resolve` | Recalcula vínculos, preços, estoque e filas a partir dos itens existentes. Preserva as correções manuais e dispensa o Gemini. |

As telas [nova-live.js](../front-end/js/nova-live.js) e [importacao.js](../front-end/js/importacao.js) iniciam as operações. A pessoa pode sair da página e retomar pelo Histórico. Evite reenviar uma importação enquanto a anterior estiver na fila.

## Como a IA é usada

1. [fluxo.py](../back-end/loja/importacao/fluxo.py) bloqueia a linha da live, verifica a versão e as permissões e divide as mensagens identificadas em lotes. Com algum lote, exige chave e modelo válidos. Registra a execução e muda a live para `interpretando`.
2. [interpretador.py](../back-end/loja/importacao/interpretador.py) limita cada lote a 60 mensagens e a 32.000 unidades UTF-16, contando instruções e entrada. Troca os autores por números e tenta ocultar e-mails, menções e números longos. Remova dados pessoais desnecessários antes de processar, pois o filtro pode deixar outros dados no texto.
3. O worker usa `GEMINI_API_KEY` e `GEMINI_MODEL` na API direta do Google. O padrão do código é `gemini-3.1-flash-lite`. Cada chamada recebe apenas o lote atual. O PostgreSQL coordena a vez dos workers com um bloqueio de sessão durante a chamada.
4. O servidor exige JSON com eventos para todas as sequências do lote. Rejeita sequências estranhas, tipos inválidos e campos inesperados. Uma quantidade explícita fora de 1 a 99 ou que não seja inteira torna o evento ambíguo.
5. O worker cifra e salva os lotes validados. Falhas transitórias de conexão, disponibilidade ou limite permitem nova tentativa a partir do próximo lote pendente. Se o Gemini devolver uma resposta inválida para mais de dez mensagens, o sistema tenta partes de até dez, preservando a numeração. A nova tentativa após falha de conexão também usa partes menores. Cada chamada consome cota. Só um lote completo e validado avança a contagem.

## Como os eventos se tornam itens

[reducao.py](../back-end/loja/importacao/reducao.py) percorre a sequência completa por perfil. Assim pode relacionar um evento de alteração a uma linha de outro lote. Uma mesma mensagem pode gerar vários eventos.

| Evento sugerido | Regra aplicada em Python |
| --- | --- |
| `adicionar` | Exige um código presente na mensagem. Sem quantidade explícita assume 1. Guarda a primeira sequência e as origens. |
| `alterar` | Exige uma única peça anterior do perfil para aplicar a mudança. O campo `quantidade` define o novo total e `ajuste` indica quantas unidades somar ou retirar. Uma troca mantém a prioridade e, se o total for omitido, a quantidade anterior. Colisão com outro item ou destino incerto gera revisão. |
| `cancelar` | Verifica a intenção no texto. Uma indicação específica precisa selecionar um item. Um cancelamento geral explícito pode retirar todos os itens anteriores daquele perfil. |
| `repetido` | Mantém a quantidade. Uma nova solicitação da mesma peça e variação com texto diferente pode sinalizar possível duplicidade. Sem correspondência segura, exige revisão. |
| `ignorar` | Mantém o comentário para consulta, sem gerar item. |
| `ambiguo` | Leva o caso à conferência humana. Um perfil conhecido pode gerar uma exceção mesmo sem item definido. |

O Gemini interpreta o pedido em português. [comandos.py](../back-end/loja/importacao/comandos.py) confere frases curtas completas no texto original para evitar, por exemplo, que “mais 1” substitua o total. [reducao.py](../back-end/loja/importacao/reducao.py) aplica a mudança na ordem da live, mesmo se o pedido inicial veio em outro lote. O evento original do Gemini permanece registrado. A coluna **Classificação** mostra o que o servidor aplicou.

| Mensagens de um mesmo perfil, em ordem | Resultado |
| --- | --- |
| `quero duas do BR001` | 2 unidades de BR001 |
| `mais uma dessa` | 3 unidades de BR001 |
| `tira uma do BR001` | 2 unidades de BR001 |
| `retire BR001 e coloque CL005 no lugar` | 2 unidades de CL005, com a prioridade inicial |

Uma referência como “dessa” exige uma única peça possível do perfil. Quando há mais de uma, inclua o código e, se necessário, a variação. O sistema usa os comentários e não vê a peça mostrada na transmissão. Uma troca sem destino fica para conferência. Se a primeira menção for `CK341 mais 1`, o perfil começa com uma unidade de CK341.

`ajuste` aceita inteiros de −99 a −1 ou de 1 a 99. Não pode acompanhar `quantidade` nem uma troca no mesmo evento. Se o total chegar a zero, a peça sai do pedido. Totais negativos ou superiores a 99 ficam para revisão sem alterar a quantidade anterior.

A comparação de código admite diferenças de caixa e separadores, mas exige limites alfanuméricos. Por exemplo, `BR001` isolado pode corresponder a `BR-001`. O trecho `BR001` dentro de `BR0012` é recusado. Essa proteção ainda exige revisão da variação e da quantidade. Preço e saldo vêm do Bling.

## Publicação e recuperação

[publicacao.py](../back-end/loja/importacao/publicacao.py) grava comentários, eventos, pedidos, itens e vínculos com as origens em uma transação junto à conclusão da tarefa. Antes da troca, o worker confere o acesso, a execução, os lotes e as proteções da live. No sucesso, a live entra em `conferencia`. Havendo itens pendentes com o Bling conectado, uma segunda tarefa consulta o estoque.

Ao reimportar o mesmo texto, a tarefa guarda o resumo SHA-256 do original. O worker confere o conteúdo salvo antes de interpretar e novamente antes de publicar. Se o texto mudou nesse intervalo, interrompe a operação. Para uma entrada nova ou editada, o worker usa a cópia temporária cifrada.

Se a interpretação falhar em definitivo, o servidor restaura o estado e a execução anteriores e preserva a conferência já publicada. Os blocos temporários são removidos ao concluir ou falhar. O texto original e os comentários definitivos permanecem no banco.

Lives arquivadas, concluídas, em uso, com tentativas de envio, dados de venda ou itens bloqueados têm restrições de edição e reimportação. Consulte [permissoes](../back-end/loja/lives/servicos.py). Em conflito de versão, atualize a página e confira o que outra pessoa alterou antes de continuar.

**Testes de referência** · [Importação](../back-end/loja/test_importacao.py) e [gestão de lives](../back-end/loja/test_lives.py).
