# Visão geral e arquitetura

## Produto e objetivo

Vizalis Live Shop é um sistema web interno em português para organizar pedidos feitos nos comentários das lives de Instagram da Vizalis Semijoias. Hoje a equipe copia comentários para um documento e corrige códigos completos antes de importá-los. O produto pretende interpretar pedidos, agrupar e identificar clientes, consultar catálogo e estoque do Bling, aplicar prioridade cronológica, apresentar exceções e lista de espera e, após validação, criar pedidos de venda no Bling. Frete e negociação da espera ficam com a equipe.

O README da raiz é principalmente uma especificação de intenção. Não confunda objetivos como envio automático sem intervenção com o estado atual efetivamente conectado na interface.

## Componentes

```text
Navegador React / TanStack Router + Query
  ├─ Supabase Auth: login, cadastro e sessão
  ├─ API Laravel /api/v1: maioria das leituras, edição e processamento
  │    ├─ JWT do usuário → Supabase PostgREST + RLS
  │    ├─ Gateway de IA da Lovable → eventos de comentários
  │    └─ Bling API v3 → consultas e envio condicionado
  └─ TanStack Server Functions legadas: parte das configurações Bling
         └─ callback OAuth publicado em rota TanStack
```

O React utiliza Vite, Tailwind, componentes Radix/shadcn em `src/components/ui/`, TanStack Start/Router/Query e clientes em `src/lib/api-client.ts` e `src/lib/queries.ts`. `src/routes/` contém rotas por arquivo; `src/routeTree.gen.ts` é gerado e não deve ser editado manualmente. `src/components/app-shell.tsx` organiza navegação e `ui-bits.tsx` reúne componentes e seleção de live. O projeto ainda usa `@lovable.dev/vite-tanstack-config` no build.

O backend em `backend/` é Laravel 13, com API versionada em `routes/api.php`, controllers e validação em `app/Http/`, e regras em `app/Services/`. O Supabase continua responsável pela autenticação e pelos dados de domínio. A maioria das operações usa PostgREST com a chave publicável e o bearer do usuário; a conexão Bling sem policies exige acesso privilegiado restrito ao servidor.

## Migração em andamento

A tela de importação usa Laravel para criar/preparar, interpretar e finalizar. Conferência usa Laravel para editar, resolver e enviar; clientes, painel, histórico e espera também consultam endpoints Laravel. As Server Functions TypeScript de pipeline permanecem em `src/lib/liveshop.functions.ts` e sua lógica em `src/lib/liveshop/pipeline.server.ts`, mas não são chamadas pelo fluxo atual de importação/conferência.

Configurações ainda usa Server Functions TypeScript para iniciar/desconectar OAuth, executar testes Bling e ativar modo automático; status Bling, retorno ao modo teste, equipe e logs usam Laravel. Laravel possui seu próprio início/callback OAuth, mas isso não muda por si só o callback estável publicado nem implica que ele esteja em uso. Leia `backend/docs/FRONTEND_MIGRATION_AUDIT.md` e confirme imports/rotas atuais antes de remover qualquer legado.

Existem versões TypeScript e PHP de parser, reducer e alocador. Os testes e auditorias registram semelhanças, mas há diferenças de agrupamento de pedidos: veja [divergências](09-divergencias-cuidados.md). Os dois clientes de IA usam o gateway da Lovable no servidor; sua operação real depende das configurações e credenciais do projeto.

## Navegação pelo repositório

| Local | Responsabilidade |
| --- | --- |
| `src/routes/_authenticated/` | Telas autenticadas, cada uma com suas queries e mutações. |
| `src/routes/auth.tsx`, `reset-password.tsx` | Acesso, cadastro e recuperação de senha. |
| `src/lib/liveshop/` | Regras puras TS e integrações/fluxo de servidor anterior. |
| `src/integrations/supabase/` | Clientes, middleware de autenticação e tipos; há arquivos gerados. |
| `backend/app/Services/LiveShop/` | Parser, reducer, interpretação, processamento, alocação, identidade e lock PHP. |
| `backend/app/Services/Bling/` | OAuth, armazenamento cifrado, cliente de leitura e envio de pedidos PHP. |
| `backend/app/Services/Gemini/` | Interpretação estruturada no servidor PHP. |
| `drizzle/migrations/` | Histórico de schema examinado; mudanças são gerenciadas pelo Lovable. |
| `src/test/`, `backend/tests/` | Testes TypeScript e PHP. |

Não há prova, neste repositório, de quais versões, secrets, conexão ou dados estão atualmente implantados. Confira o ambiente antes de inferir seu estado.
