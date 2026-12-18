# 06 · Integração com o Bling

[Índice](README.md) · [Próximo · Dados e API](07-dados-api.md)

O Vizalis utiliza um aplicativo do Bling e uma autorização compartilhada pela equipe. O cadastro das credenciais identifica o aplicativo. Uma administradora ainda precisa autorizar a empresa correta e testar as consultas.

## O que já foi preparado

Em 18/12/2026, o serviço `vizalis-live` do Render passou a permitir a criação de vendas após a validação da loja, a ativação do modo automático e a confirmação manual na Conferência. Confira o estado da conta em [Configurações → Integrações](https://vizalis-live.onrender.com/configuracoes.html#bling). Importar comentários e reprocessar o estoque continuam sem enviar vendas.

| O que aparece | Como interpretar |
| --- | --- |
| **Sem configuração** | Conferir origem pública, credenciais do servidor e endereço de retorno. Após alterar variáveis, verificar se a nova versão já está ativa. |
| **Desconectado** | A configuração permite iniciar a autorização. Verificar se a administradora já autorizou a loja ou precisa reconectar. |
| **Conectado** | Há uma autorização armazenada compatível com o aplicativo. Para verificar a aceitação atual pelo provedor, executar os testes de leitura. |
| **5 de 5 aprovados** | As cinco leituras foram aprovadas. A criação de pedidos e os efeitos da situação sobre o estoque precisam de verificação própria. |

## Conectar uma loja já configurada

1. Entre no Vizalis com uma conta `admin` e abra **Configurações → Integrações**. Se já estiver conectado à empresa correta, siga para os testes.
2. Clique em **Conectar Bling**. No Bling, entre na conta da loja, confira a empresa e as permissões e escolha **Autorizar**.
3. Conclua em até dez minutos no mesmo navegador e na mesma sessão. Aguarde o retorno ao Vizalis e confira **Conectado**.
4. Abra no Bling uma peça conhecida. Copie o código exato do produto ou da variação, preservando zeros à esquerda. Cole no campo da tela e clique em **Executar os cinco testes**.
5. Confira os resultados abaixo. Em **Situação dos pedidos**, use o padrão do Bling enquanto a equipe avalia o efeito de outras opções. Salvar uma situação volta o sistema ao modo **Teste**.

| Teste | O que o servidor verifica |
| --- | --- |
| Autenticação | Consulta os dados básicos da empresa autorizada |
| Clientes | Verifica acesso à lista de contatos, mesmo que a loja ainda não tenha resultados |
| Produto | Localiza um único produto com o código exato e guarda o ID |
| Estoque | Confere o saldo virtual do mesmo ID e código do teste anterior. Trocar a peça exige testar o saldo de novo |
| Pedidos e situações de venda | Consulta as opções de situação. Se o acesso for recusado e a loja usar a situação padrão, valida a consulta de pedidos por referência. |

Com a situação padrão, o Vizalis cria a venda após confirmação e conserva a situação que o Bling atribuir. A verificação usa uma referência aleatória e espera uma lista vazia. Um erro de acesso aos pedidos ou uma resposta divergente mantém o envio bloqueado. Se a loja tiver uma situação personalizada selecionada, a permissão de situações continua obrigatória.

A tarefa interna `verificar_pedidos_bling` permite testar a consulta de pedidos para a conexão atual em modo Teste com situação padrão. Registra a evidência da quinta consulta e mantém a loja em modo Teste. A ativação é uma operação administrativa separada.

Os resultados ficam em `Configuracao.testes`. Abrir a tela consulta o estado persistido. Executar os testes chama o Bling. Um teste com falha invalida a aprovação. [leituras.py](../back-end/loja/integracoes/leituras.py) contém as cinco consultas.

## Endereço de retorno e credenciais

Para uma instalação nova, registre um aplicativo privado na área do integrador do Bling, configure o retorno e selecione os acessos a empresa, contatos, produtos, estoques, pedidos de venda e situações. No aplicativo atual, confira o cadastro existente antes de qualquer alteração.

| Ambiente | Retorno OAuth exato, sem barra final |
| --- | --- |
| Publicado | `https://vizalis-live.onrender.com/api/public/bling/callback` |
| Desenvolvimento na porta padrão | `http://127.0.0.1:8012/api/public/bling/callback` |

O endereço local depende de o provedor aceitá-lo. Use um aplicativo de teste separado para experiências. O servidor deriva o retorno de `VIZALIS_PUBLIC_URL` mais `/api/public/bling/callback`. Se `BLING_REDIRECT_URI` for fornecida, precisa coincidir com essa composição. Alterar domínio exige revisar origem pública, hosts, CSRF e cadastro no Bling.

Em produção, as variáveis ficam no ambiente privado do Render. Em desenvolvimento ficam em `.local/integracoes.env`. Ao trocar as credenciais, atualize o servidor, publique a configuração, reconecte e repita os testes. Evite registrar a URL completa do retorno com parâmetros, códigos, tokens ou segredos.

## O que acontece no servidor

- [integracoes.js](../front-end/js/integracoes.js) solicita `POST /api/v1/bling/authorization`. [bling.py](../back-end/loja/integracoes/bling.py) gera um estado de uso único e armazena uma prova ligada à conta, à sessão e à assinatura do aplicativo. Iniciar outro fluxo substitui o estado anterior.
- O [callback do Django](../back-end/loja/integracoes/api.py) valida a sessão administrativa e o estado antes de trocar o código. Os tokens de acesso e renovação são cifrados com AES-GCM e chave derivada de `VIZALIS_FIELD_KEY`. O navegador recebe o resultado da conexão.
- O bloqueio da linha de conexão no PostgreSQL coordena renovações e chamadas. O cliente usa intervalo mínimo de 400 ms. Pode renovar e repetir após 401 e tentar até duas repetições após 429, respeitando a espera. Uma renovação rejeitada pode exigir nova autorização.
- Desconectar solicita a revogação, limpa a autorização local e invalida a validação da loja. Uma nova autorização muda o identificador da conexão. Use **Reprocessar** nas conferências abertas antes de considerar os saldos atuais.

## Quando uma venda pode sair

O modo **Teste** permite leituras reais. A importação, a consulta de estoque e a troca de modo não criam vendas. Para enviar, todas estas condições devem ser atendidas.

- O ambiente da aplicação e do worker libera `BLING_ORDER_WRITES_ENABLED=true`, cujo padrão no projeto é `false`.
- A conexão está válida, os cinco testes foram aprovados e uma administradora escolheu **Automático**. A situação selecionada deve pertencer às opções válidas.
- A live está em conferência, o usuário continua aprovado, a consulta de estoque corresponde à autorização atual e a equipe confirmou os pedidos elegíveis.
- O aplicativo tem as permissões necessárias para consultar, incluir pedidos e, quando aplicável, alterar a situação. A situação escolhida no ERP pode movimentar estoque.

A aplicação não realiza uma baixa de estoque separada. Antes de liberar vendas reais, valide o comportamento em ambiente autorizado com dados fictícios. Se houver dúvida sobre uma criação, siga a [recuperação por referência](03-estoque-pedidos-espera.md).

**Testes de referência** · [Integrações](../back-end/loja/test_integracoes.py), [renovação concorrente](../back-end/loja/test_renovacao.py) e [envio](../back-end/loja/test_vendas.py).
