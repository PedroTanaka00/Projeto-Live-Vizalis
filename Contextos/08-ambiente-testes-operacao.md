# Ambiente, testes e operação

## Configuração

Na raiz, `package.json` oferece `npm run dev`, `build`, `build:dev`, `preview`, `lint`, `test` e `test:watch`. O frontend usa `VITE_API_BASE_URL` para a origem pública da API Laravel (`.env.example`); variáveis `VITE_*` são expostas ao cliente e não devem conter segredos. O projeto também tem `bun.lock` e `package-lock.json`; antes de trocar gerenciador ou regenerar lockfiles, examine a consistência e as instruções do repositório.

`backend/composer.json` exige PHP `^8.3`, Laravel 13 e Composer; o `.env.example` lista configuração de aplicativo, PostgreSQL, Supabase, Gemini e Bling. Dados de domínio são acessados via Supabase/PostgREST; a conexão PostgreSQL configurada no Laravel também é necessária para o advisory lock do processamento. O armazenamento/cache deve ser compartilhado quando locks e limitação de taxa precisam coordenar instâncias. Valores de exemplo não comprovam configuração de produção.

Para hospedagem Docker, `backend/Dockerfile` prepara PHP 8.4 e Apache na porta 10000 sem incluir arquivos `.env` nem executar migrations; `backend/.dockerignore` limita o contexto da imagem. Na Render, o frontend pode ser um serviço Node separado, gerado com `NITRO_PRESET=node_server`; a configuração de origem, Supabase e demais segredos continua necessária. Consulte `backend/README.md` para os comandos e não troque o callback estável do Bling automaticamente.

Variáveis relevantes, sem valores secretos:

| Área | Nomes/uso |
| --- | --- |
| Frontend | `VITE_API_BASE_URL`; configuração pública Supabase usada pelo cliente deve ser conferida em `src/integrations/supabase/client.ts`. |
| Laravel / Supabase | `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, configurações JWKS/issuer/audience; `SUPABASE_SERVICE_ROLE_KEY` é privilegiada e reservada ao acesso servidor à conexão Bling. |
| Banco/lock | `DB_CONNECTION`, host, porta, banco, usuário, senha e SSL; `CACHE_STORE` e backend compartilhado conforme deploy. |
| IA no código atual | `LOVABLE_API_KEY` e, opcionalmente, `LOVABLE_AI_MODEL` no servidor. A chamada usa o gateway da Lovable; não exponha nem registre a chave. |
| Bling | `BLING_CLIENT_ID`, `BLING_CLIENT_SECRET`, `BLING_TOKEN_KEY`, `BLING_REDIRECT_URI`, `BLING_ORDER_WRITES_ENABLED`. Não altere o callback publicado sem coordenação. |
| Acesso web | `FRONTEND_ORIGINS` controla CORS no Laravel. |

O `.env.example` contém configuração de exemplo; não cole secrets no repositório, documentação ou conversa. Atenção: o script `setup` do Composer inclui instalação, geração de chave e migrations. Leia os scripts e o ambiente antes de executá-los; as regras Lovable restringem mudanças de schema, e operações remotas não são teste neutro.

## Testes existentes

- `src/test/liveshop.test.ts`: prioridade, parcial/espera, repetição, alteração, cancelamento e guarda de código; `ai-gemini.test.ts` usa transporte simulado; `bling-token.test.ts` testa cifra e renovação; há também testes de roteamento.
- `backend/tests/Unit/LiveShopRulesTest.php`, `OrderIdentityTest.php` e `LiveProcessingLockTest.php` cobrem regras puras, identidade e lock. `BlingSecurityTest.php` cobre aspectos da segurança.
- `backend/tests/Feature/` inclui autenticação e equipe, CRUD/leitura de lives e clientes, conferência, interpretação/finalização/resolução, OAuth/consultas Bling e envio. Muitos testes usam `Http::fake`, dados artificiais ou stores simuladas.
- `backend/docs/PROGRESS.md` registra execuções e contagens em ciclos anteriores; leia a seção mais recente e não confunda um resultado histórico com uma execução neste ambiente.

Com dependências e versões adequadas, os comandos declarados incluem `npm test`, `npm run lint`, `npm run build`, e, a partir de `backend/`, `php artisan test` e o Pint disponível no projeto. Alguns comandos podem gerar cache/arquivos locais; use apenas conforme o escopo de trabalho. Testes simulados não demonstram integração real, policies remotas, callback publicado, baixa de estoque nem implantação.

## Estado da leitura que originou estes documentos

Em 15/12/2026, para testes locais, foi preparado PHP 8.4 portátil, instalado o Composer vendor e executada a suíte Laravel com integrações simuladas: 105 testes e 382 verificações passaram. A suíte frontend teve 17 testes aprovados e o build passou. Isso não valida acesso real ao gateway, Supabase ou Bling, nem uma implantação. Não foram aplicadas migrations remotas.

## Prática de manutenção

Para uma mudança, localize tela, cliente/API, controller, serviço, schema e testes afetados. Teste a regra de negócio sem serviços externos sempre que possível; use fakes para contratos de integração e ambiente autorizado para homologação real. Verifique ambos os caminhos TS/PHP enquanto o legado coexistir. Não remova funcionalidades legadas, regenere arquivos, atualize callback, ative escrita ou faça deploy apenas porque este documento descreve uma migração.
