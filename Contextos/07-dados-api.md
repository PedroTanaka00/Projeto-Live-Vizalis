# Dados e API

## Entidades de domínio

O histórico de schema local está em `drizzle/migrations/0000_vizalis_live_shop_base.sql` e `0001_bling_connection.sql`. É referência de estrutura pretendida na época da migration, não inspeção do banco remoto. `src/integrations/supabase/types.ts` contém tipos gerados; não editá-los manualmente.

| Tabela | Papel e campos relevantes |
| --- | --- |
| `profiles`, `user_roles` | Perfil de usuário e papéis `admin`/`staff`. |
| `app_settings` | Singleton `id=1`: modo, validação, resultados de teste e ID de situação Bling. |
| `lives` | Título, data, texto bruto, estado, modo, `run_id`, verificação Bling e datas. |
| `live_comments` | Live, `seq`, perfil, texto, linha tratada, classificação, eventos JSON, nota e `resolved`; unicidade `(live_id, seq)`. |
| `customers` | Nome, documento e `bling_contact_id` único opcional. |
| `instagram_handles` | Handle como chave primária e referência à cliente. |
| `order_items` | Perfil, código/variação/quantidade, sequência e origens, flags, status, alocação, produto/preço Bling, `locked`, `manual`. |
| `orders` | Grupo, perfis, cliente, status/exceções, total, chave idempotente única, dados do Bling, tentativas e data de envio; unicidade por live/grupo. |
| `operation_logs` | Live/run, ação, estado, mensagem, detalhes, usuário e data. |
| `bling_connection` | Estado OAuth, tokens cifrados, expiração, lock e metadados; sem policy comum, service role somente. |

As policies locais de domínio concedem operações a membros da equipe, não a um proprietário de live individual. `profiles`, papéis e configurações têm policies específicas. Confirme policies efetivas remotamente antes de depender delas. Migrations e esquema Drizzle são gerenciados pelo Lovable segundo `AGENTS.md`.

## API Laravel

Rotas em `backend/routes/api.php` usam `/api/v1`; em geral têm throttle, autenticação `supabase.jwt` e `team.member`. Endpoints administrativos também usam `team.admin`. Resposta normal tem `{data: ...}`; falhas trazem `{error: {code, message, ...}}`. O callback OAuth público fica fora do grupo autenticado e usa state. `GET /api/v1/health` é público.

| Área | Rotas principais |
| --- | --- |
| Sessão | `GET /me`. |
| Lives | `POST /lives`, `GET /lives`, `GET /lives/{id}`; `POST /lives/{id}/prepare`, `/interpret-chunk`, `/finalize`, `/resolve`. |
| Leituras por live | `GET /lives/{id}/comments`, `/comment-count`, `/items`, `/orders`. |
| Conferência | `POST /lives/{id}/order-items`, `PATCH`/`DELETE /lives/{id}/order-items/{itemId}`, `POST .../{itemId}/resolve-duplicate`, `POST /lives/{id}/comments/{commentId}/resolve`. |
| Pedidos | `GET /orders`, `GET /order-items`, `POST /orders/{id}/send`. |
| Clientes | `GET /customers`, `POST /customer-links`, `DELETE /customer-links/{handle}`. |
| Configuração | `GET /settings`, `POST /settings/test-mode` (admin), `GET /operation-logs`; `GET /admin/team` e `POST /admin/team/{id}/staff-access` (admin). |
| Bling | `GET /bling/status`, `/bling/contacts`, `/bling/products/{id}/variations`, `/bling/sales-statuses`; `POST /bling/products/lookup`, `/bling/stock/lookup`, `/bling/authorization` (admin). |
| OAuth público | `GET /api/public/bling/callback`; existe também callback publicado TypeScript que permanece importante. |

Listas do frontend normalmente paginam em páginas de 100 até fim em `queries.ts`. Consultas internas de processamento podem ter comportamento diferente: examine o serviço antes de assumir que escala da mesma forma. Requests validam os limites e controllers sanitizam muitos erros; não use esta tabela como substituta do contrato detalhado de código/testes.

## Estados úteis

Lives começam `rascunho`, passam por `interpretando` e `conferencia`; itens incluem `pendente`, `atendido`, `parcial`, `espera`, `nao_encontrado`, `variacao`, `sem_bling`, `erro_bling`; pedidos incluem `valido`, `excecao`, `espera`, `enviando`, `enviado`, `erro`. São strings usadas pelo código e UI; veja `src/lib/liveshop/labels.ts` e os serviços para a interpretação precisa. Logs são best-effort em diversos caminhos e não constituem garantia de trilha completa.
