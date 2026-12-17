# Integração Bling

## Limite e arquitetura

O projeto exige API oficial Bling e limite de 3 requisições/s, sem expor credenciais ao navegador. O caminho TypeScript está em `src/lib/liveshop/bling.server.ts` e `bling-oauth.server.ts`; o caminho Laravel está em `backend/app/Services/Bling/`. A instrução raiz nomeia os arquivos TypeScript como ponto obrigatório, mas o backend migrado contém implementações PHP separadas: preserve essa divergência ao avaliar mudanças.

No Laravel, `BlingApiClient` faz leituras; `BlingOrderWriter` isola busca/criação/alteração de situação de pedidos. Ambos compartilham nomes de cache/lock e intervalo padrão de 400 ms, com repetição de 401 após refresh e até duas tentativas adicionais de 429. O limite entre processos/instâncias depende de cache compartilhado e configuração efetiva; `CACHE_STORE=file` do exemplo não prova coordenação distribuída. Não altere limites nem invente endpoints sem verificar a documentação oficial e a conta autorizada.

## OAuth e tokens

O fluxo publicado usa constante `BLING_REDIRECT_URI` em `src/lib/liveshop/bling-oauth.server.ts` e callback `src/routes/api/public/bling/callback.ts`. Preserve a URI estável registrada. O estado aleatório tem hash e uso único, com validade; o callback valida e consome o estado antes da troca. Client ID/secret são segredos de servidor. A requisição de token envia `enable-jwt: 1`.

Tokens de acesso e refresh são cifrados AES-GCM com `BLING_TOKEN_KEY` e guardados na tabela singleton `bling_connection`, sem policies para usuários comuns; acesso privilegiado é server-only. O refresh é serializado por `refresh_lock_until`, pois o refresh token é rotativo. Em falha de refresh rejeitado, o código pode limpar tokens e exigir reconexão. `BlingOAuthService`, `SupabaseBlingConnectionStore`, `TokenCipher` e seus equivalentes TS contêm os detalhes. Não mostrar tokens, segredos, corpos de erro de provedor ou credenciais em logs/documentação.

Laravel também implementa início e callback `/api/public/bling/callback`, mas a interface atual inicia o fluxo pela Server Function TypeScript. `backend/config/bling.php` aceita `BLING_REDIRECT_URI` do ambiente; isso não autoriza substituir o callback estável registrado. Qualquer migração exige coordenação de URL, secrets, sessão de autorização e validação.

## Consultas e modo

As leituras incluem contatos, produtos por código, variações, saldos e situações de vendas. A equipe seleciona um contato para vincular à cliente. `configuracoes.tsx` executa cinco testes de leitura reais quando solicitados; as funções TypeScript guardam resultado e log, e ao falhar voltam ao modo teste e invalidam a integração. A ativação automática exige as cinco etapas bem-sucedidas e conexão; a escrita Laravel ainda exige `BLING_ORDER_WRITES_ENABLED=true` e modo validado.

`OrderSendingService` usa `numeroLoja` determinístico, consulta antes de criar, aplica situação configurada quando presente e grava resultado. Pode existir pedido criado no Bling mesmo se uma etapa posterior de situação ou persistência falhar; a recuperação por chave é importante. Consulte [03](03-estoque-pedidos-espera.md) antes de alterar envio.

## Validação real

`roadmap.md` e documentação de migração registram conexão, testes de leitura, pedido de teste e validação de situação/estoque como etapas pendentes em seus respectivos ciclos. Eles não provam o estado atual da conta. Não executar operações externas ou gravar pedidos para verificar isso sem escopo e ambiente apropriados. Os testes PHP usam fakes em muitos cenários e não comprovam contratos reais do Bling.
