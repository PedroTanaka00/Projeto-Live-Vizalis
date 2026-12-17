# Clientes, autenticação e autorização

## Sessão e equipe

O frontend usa Supabase Auth diretamente em `src/integrations/supabase/client.ts` para cadastro, login, recuperação, sessão e logout. O layout autenticado verifica `getUser()` e depois consulta `/api/v1/me`; uma conta sem papel vê a tela de espera de aprovação. O histórico de schema em `drizzle/migrations/0000_vizalis_live_shop_base.sql` cria `profiles`, `user_roles` com papéis `admin` e `staff`, e trigger que cria perfil e atribui `admin` ao primeiro usuário se ainda não existir administrador. Isso descreve a migration local, não garante o estado atual remoto.

Laravel recebe o JWT como bearer. `VerifySupabaseJwt` e `SupabaseJwtVerifier` validam identidade, emissor, audiência e papel autenticado; assinaturas assimétricas usam JWKS, e HS256 é verificado consultando Supabase Auth. `RequireTeamMember` consulta `user_roles` usando o token do próprio usuário; `RequireAdministrator` exige `admin`. O cliente `SupabaseRestClient` encaminha JWT e chave publicável ao PostgREST, preservando as policies RLS no banco. Não substitua o JWT do usuário por service role para simplificar consultas de domínio.

A equipe vê dados operacionais; as operações administrativas incluem equipe, certas configurações e início de OAuth. Confira os middlewares na rota específica em `backend/routes/api.php`, não apenas a interface. A service role no Laravel é reservada ao armazenamento privilegiado singleton da conexão Bling; os segredos nunca devem chegar ao browser.

## Identidade das clientes

`customers` guarda nome, documento opcional e ID de contato Bling opcional; `instagram_handles` associa um handle normalizado a um `customer_id`. Uma cliente pode ter vários handles; cada handle é chave única e aponta para uma cliente por vez. O vínculo permanece para outras lives.

`LinkCustomerDialog` oferece: pesquisa por nome/documento no Bling, seleção de cadastro local ou criação local somente por nome. `CustomerLinkController` normaliza o perfil, usa cliente existente, reaproveita cadastro pelo ID Bling ou cria cliente e então faz upsert do vínculo. O processo usa JWT/RLS; criação e vínculo são chamadas separadas, não uma transação. Existe endpoint de exclusão do vínculo. Nome local sem ID Bling não comprova identidade no ERP e impede envio.

Durante a resolução, `LiveProcessingService` mapeia o Instagram ao cadastro e identifica `cliente_nao_identificada` ou `cliente_sem_bling`. O vínculo pode ser feito pela conferência, seguido de `resolve`, ou pela tela Clientes. O grupo Laravel atual é por perfil, apesar de vínculos múltiplos à mesma pessoa; consulte [03](03-estoque-pedidos-espera.md) e [09](09-divergencias-cuidados.md).

## Proteção de dados

Comentários, nomes, perfis e documentos são dados de clientes: não os inclua em documentação, prompts de teste, logs ou relatórios sem necessidade e autorização. O código tenta registrar erros de provedores de forma sanitizada; alguns logs operacionais registram IDs e chaves de pedido. Consulte policies reais em ambiente autorizado antes de afirmar isolamento ou conformidade. A RLS no histórico local é baseada em pertencimento à equipe, não em segregação por criador de live.
