# Fluxo da live e interpretação

## Criação e importação

`src/routes/_authenticated/nova-live.tsx` cria uma live por `POST /api/v1/lives` com título e data e navega para Importar. O backend valida os campos, associa o criador ao usuário autenticado e grava no Supabase com o JWT desse usuário.

Em `importar.tsx`, a equipe cola o texto previamente organizado. Ao processar, o navegador chama sequencialmente `prepare`, `interpret-chunk` para cada índice e `finalize`, mostrando progresso. Isso limita a duração de cada requisição; fechar/interromper o navegador pode interromper o fluxo. A importação atual não envia pedidos automaticamente.

`LivePreparationService` verifica que a live existe e bloqueia nova interpretação quando já há pedido `enviado` ou `enviando`. Faz parse e exige a chave de IA antes de apagar dados se houver comentários com perfil; em seguida apaga pedidos, itens e comentários existentes da live, grava comentários em lotes de 500, salva texto bruto, novo `run_id` e status `interpretando`, e registra operação. A presença da chave não garante que o gateway esteja acessível. As chamadas PostgREST são sequenciais, sem transação única: falha intermediária pode deixar estado parcial. O fluxo aceita texto até o limite validado na request; confira `PrepareLiveRequest` antes de alterá-lo.

## Parser e ordem

`backend/app/Services/LiveShop/CommentParser.php` e `src/lib/liveshop/parse.ts` separam linhas não vazias, atribuindo `seq` crescente. Aceitam `@perfil: texto`, formas com separadores e `perfil: texto`; um `@perfil` isolado associa a próxima linha não vazia. Uma linha sem perfil permanece com `instagram=null`. O handle é normalizado para minúsculas e sem `@`. O campo `raw_comments` conserva o texto colado; `raw_line` guarda a representação por comentário após o tratamento das linhas, não uma cópia byte a byte de todo o arquivo original.

Sequência é a ordem do texto importado, não um timestamp recuperado do Instagram. Por isso a ordenação do documento fornecido é parte da regra comercial. Comentário com aparência de código e sem perfil é sinalizado como ambíguo na finalização; não cria pedido automaticamente.

## Interpretação por IA

O frontend chama `POST /lives/{id}/interpret-chunk` em sequência. `LiveInterpretationService` lê até 60 comentários com perfil, por ordem de `seq`, e grava os eventos por comentário. Reinterpretar um bloco retorna seus comentários a `resolved=false`. O cliente PHP `backend/app/Services/Gemini/CommentInterpreter.php` chama o gateway Lovable com `LOVABLE_API_KEY`, limita o prompt a 32.000 unidades UTF-16, usa JSON estruturado, valida sequência e tipo de evento e exige ao menos um evento por comentário. Tem até três tentativas para falhas transitórias e serializa chamadas usando cache/lock. O modelo padrão é `google/gemini-3.8-flash`; a integração real ainda precisa ser validada com a configuração do projeto.

O prompt pede eventos `adicionar`, `alterar`, `cancelar`, `repetido`, `ignorar` ou `ambiguo`, com código, quantidade, variação e campos de alteração. A IA recebe apenas o lote atual, portanto uma interpretação que dependa do contexto de outro lote não deve ser presumida como garantida. Sua resposta é sugestão de eventos; não grava pedido no Bling diretamente.

## Redução determinística

`EventReducer.php` e `reduce.ts` percorrem comentários em ordem e aplicam os eventos ao estado das linhas por perfil:

- Adição sem código presente no texto fica ambígua. A verificação implementada compara uma sequência alfanumérica normalizada como substring, removendo pontuação e diferenças de caixa; não é igualdade textual byte a byte. Isso é uma aproximação da regra documentada de código literal e não valida automaticamente cor ou quantidade contra o texto.
- Quantidade ausente vira 1; uma quantidade fornecida precisa ser inteira de 1 a 99. Mesmo perfil/código/variação não é automaticamente somado novamente. Texto repetido é marcado como repetido; um pedido semelhante com texto diferente recebe flag de possível duplicidade.
- Alteração tenta encontrar uma linha anterior inequívoca do próprio perfil, altera os campos fornecidos e mantém `firstSeq`. Novo código precisa aparecer no comentário de alteração. Alvo incerto gera ambiguidade.
- Cancelamento remove os alvos encontrados; sem código, remove as linhas anteriores do perfil. Comentários ignorados não geram item.
- Resultados preservam referências às sequências de origem e classificações/notas para conferência.

## Finalizar versus resolver

`finalize` relê comentários e eventos e recusa a finalização quando há comentário com perfil sem eventos; em seguida roda o reducer, atualiza classificações, recria itens não bloqueados e resolve produtos, estoque, clientes e pedidos. As leituras do processamento são paginadas em blocos de 500 registros. `resolve` trabalha sobre os itens existentes sem interpretar comentários novamente; é o caminho usado após correções manuais na conferência para preservá-las. Uma nova importação/finalização não é equivalente ao reprocessamento da conferência e pode substituir linhas não bloqueadas.

`LiveProcessingLock` serializa `finalize` e `resolve` para a mesma live usando advisory lock de sessão PostgreSQL compartilhado. Isso não transforma as gravações PostgREST em transação nem deve ser presumido como proteção de todas as etapas e mutações. Sem conexão PostgreSQL compatível, esse lock falha. Veja também `backend/docs/PIPELINE_EQUIVALENCE_AUDIT.md` e os testes de processamento.
