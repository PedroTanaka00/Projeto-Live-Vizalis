# Contexto do Vizalis Live Shop

Este diretório é um mapa de trabalho para pessoas e agentes que precisem entender e alterar o projeto. Retrata o código local examinado em 15/12/2026; não comprova o estado do ambiente publicado, dos dados remotos ou das integrações. Leia o código e as instruções atuais antes de implementar: documentação é um retrato, não uma fonte superior ao código ou às instruções do usuário.

## Ordem de leitura

1. [Visão geral e arquitetura](01-visao-geral-arquitetura.md): objetivo, componentes, caminhos ativos e legado.
2. [Fluxo da live e interpretação](02-fluxo-live-interpretacao.md): importação, parser, IA, eventos, redução e finalização.
3. [Estoque, pedidos e espera](03-estoque-pedidos-espera.md): alocação, exceções, identidade e envio.
4. [Telas e navegação](04-telas-navegacao.md): cada tela, suas ações e fontes de dados.
5. [Clientes e autenticação](05-clientes-autenticacao.md): acesso, equipe, vínculo de perfis e RLS.
6. [Integração Bling](06-integracao-bling.md): OAuth, tokens, consultas, limites e escrita.
7. [Dados e API](07-dados-api.md): entidades, permissões e endpoints Laravel.
8. [Ambiente, testes e operação](08-ambiente-testes-operacao.md): variáveis, comandos, cobertura e limites.
9. [Divergências e cuidados](09-divergencias-cuidados.md): diferenças entre intenção, instruções, código e validação.

## Regras para continuar o trabalho

- Leia `AGENTS.md` na raiz e as instruções específicas da área, inclusive `backend/AGENTS.md`. As instruções mais recentes do usuário têm precedência quando aplicáveis. Não reescreva histórico publicado conectado ao Lovable.
- O bloco Lovable da raiz reserva mudanças de banco (`supabase/migrations/` e `drizzle/`) ao Lovable; não edite arquivos gerados, não coloque segredos no repositório ou navegador e mantenha chamadas de IA no gateway Lovable. O código atual contém divergências documentadas; não as interprete como autorização para ignorar as regras.
- Estoque, prioridade, deduplicação e idempotência são regras críticas. Preserve testes e as implementações relevantes de ambos os runtimes enquanto coexistirem.
- Nunca apresente dados fictícios como dados reais. Não afirme que uma integração funciona em produção apenas porque código ou testes simulados existem.
- Antes de ativar automação, criar pedidos reais, mudar credenciais, callback ou banco remoto, entenda o escopo autorizado e valide o ambiente adequado.
- Ao mudar comportamento, atualize os documentos afetados com a data, referências e distinção entre implementação e validação. Não copie segredos nem dados reais de clientes para cá.

## Outras fontes

O `README.md` da raiz descreve os objetivos originais do produto; `roadmap.md` lista pendências. `backend/docs/PROGRESS.md`, `FRONTEND_MIGRATION_AUDIT.md` e `PIPELINE_EQUIVALENCE_AUDIT.md` registram decisões e validações de ciclos anteriores. São históricos e podem conter etapas já superadas ou conclusões anteriores ao estado do código.
