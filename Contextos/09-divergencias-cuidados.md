# Divergências, riscos e pontos a confirmar

Este arquivo separa observações do repositório de decisões de produto e de validação operacional. Antes de corrigir qualquer item, leia as instruções atuais e investigue o comportamento no ambiente apropriado.

## Regras e implementação

1. **Gateway de IA:** `src/lib/liveshop/ai.server.ts` e `backend/app/Services/Gemini/CommentInterpreter.php` chamam o gateway Lovable. A compatibilidade real do modelo, das credenciais e do formato estruturado deve ser confirmada no ambiente configurado; os testes locais usam respostas simuladas.
2. **Ponto de acesso Bling:** as instruções apontam para `src/lib/liveshop/bling.server.ts` e OAuth TypeScript, enquanto Laravel implementa seus próprios clientes. A migração precisa preservar credenciais server-side, limites, segurança e callback, respeitando as instruções aplicáveis.
3. **Um pedido por cliente ou por perfil:** o `AGENTS.md` descreve `numeroLoja` por live+cliente. O Laravel atual agrupa por live+Instagram e usa hash do perfil; o legado agrupava perfis vinculados à mesma cliente. A auditoria PHP afirma que uma regra comercial anterior solicitou um pedido por perfil. Não escolha silenciosamente entre essas versões; preserve o comportamento ou esclareça a regra ao implementar mudanças relacionadas.
4. **Código presente no comentário:** os reducers verificam substring alfanumérica normalizada, retirando pontuação e caixa. Isso não equivale literalmente a comparar os caracteres originais nem garante que quantidade/variação tenham sido copiadas corretamente. Os testes cobrem código ausente, não provam ausência de toda invenção possível.

## Produto e fluxo atual

5. **Automação:** a especificação e textos de UI falam em criação automática dos pedidos válidos. Importação atual só prepara/conclui para conferência; envio é acionado pelo botão da conferência e ainda exige modo validado e flag server-side. O modo de testes não deve criar pedido.
6. **Integração híbrida:** Configurações usa status Laravel, mas OAuth inicial/desconexão/testes e ativação automática usam Server Functions TanStack. Laravel tem callback próprio, porém o endpoint estável publicado é o TypeScript. Não presumir migração completa ou trocar URI registrada.
7. **Estoque:** a alocação usa uma consulta/snapshot e cálculo local por live; não é reserva atômica no Bling e não prova proteção contra vendas externas ou lives simultâneas. Parcial recebe posição na espera e exceção. Mudanças de estoque externo podem invalidar resultados.
8. **Correções:** `resolve` preserva itens manuais; `finalize` reconstrói itens não bloqueados a partir dos comentários; `prepare` substitui dados quando não há pedido enviado/em envio. São operações diferentes e escritas sequenciais sem transação única. `finalize`/`resolve` têm lock PostgreSQL por live, mas isso não significa que todas as etapas estejam protegidas pelo mesmo lock.
9. **Ambiguidade:** criação manual de item e marcação de comentário como resolvido são endpoints separados. A tela permite adicionar os itens necessários e depois marcar o comentário como revisado. Comentários sem perfil e sem código reconhecível podem não gerar grupo de pedido.
10. **Falhas de envio:** claim, consulta de `numeroLoja` e reuso de pedido reduzem duplicidade, mas Bling e banco não compartilham transação. Pedido pode ter sido criado mesmo que situação ou persistência posterior falhe. Evite prometer impossibilidade absoluta de duplicação sem validação real.
11. **Auditabilidade:** vários logs são best-effort; falha na gravação do log não necessariamente desfaz a operação. A auditoria depende também das policies efetivas.

## Falta de evidência de produção

O repositório e seus relatórios históricos não mostram o estado atual de secrets, acesso, RLS remota, conta Bling, versão implantada, modelo disponível ou teste de ponta a ponta. Não afirmar que algo está conectado, validado ou desconectado apenas a partir de `.env.example`, do roadmap ou de fakes. Para trabalhos futuros, faça verificações de leitura e testes adequados ao escopo, sem usar dados reais ou operações externas indevidas.

As auditorias `backend/docs/PROGRESS.md`, `FRONTEND_MIGRATION_AUDIT.md` e `PIPELINE_EQUIVALENCE_AUDIT.md` preservam decisões anteriores; algumas frases podem estar desatualizadas em relação a alterações posteriores, como a existência de lock em `LiveProcessingLock`. Consulte o código atual e data do registro.
