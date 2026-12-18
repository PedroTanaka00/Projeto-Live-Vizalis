# Vizalis Live Shop

## Como abrir o sistema

No PowerShell, na pasta que contém este arquivo, execute

```powershell
python dev.py
```

Abra o [painel do Vizalis](http://127.0.0.1:8012/). Deixe o terminal aberto enquanto usa o sistema. Para encerrar a aplicação, o processador de tarefas e o PostgreSQL do projeto, pressione **Ctrl+C** ou execute `python dev.py parar` em outro terminal.

### Primeiro acesso

1. Abra [Criar conta](http://127.0.0.1:8012/cadastro.html) e informe nome, e-mail e senha. No ambiente local, a primeira conta criada no banco vazio é administradora. Use o seu próprio cadastro nessa primeira vez.
2. Os próximos cadastros passam para **Aguardando aprovação**. Para aprovar alguém, abra **Configurações → Equipe** na conta administradora e selecione **Aprovar acesso**. Se a tela já estava aberta, clique em **Atualizar**.
3. A pessoa pode clicar em **Verificar novamente**. A tela também faz essa consulta a cada 30 segundos quando está visível. Para testar os dois perfis no mesmo computador, use uma janela anônima para a segunda conta.
4. A opção **Revogar acesso** impede novas entradas e invalida as sessões anteriores. Após **Restaurar acesso**, a pessoa precisa entrar de novo. Contas administrativas são protegidas.
5. No menu de usuário, é possível consultar o perfil, alterar a senha e sair. A sessão dura até 12 horas. Em **Configurações → Atividades**, administradores podem conferir as últimas mudanças de acesso.

### Recuperação de senha

Use **Esqueci minha senha** na tela de login. Neste computador, sem serviço de e-mail configurado, o processador grava a mensagem de recuperação em um arquivo de texto dentro de `.local/emails`. Abra o arquivo mais recente destinado à sua conta e copie o link completo para o navegador. Ele vale por 30 minutos e só funciona uma vez. Não compartilhe esses arquivos. Para a entrega via SMTP, consulte o [guia técnico](back-end/README.md).

### Como confirmar que está conectado

1. No painel, clique em **Lives da equipe** ou, se estiver usando exemplos, em **Demonstração**.
2. Verifique o estado do servidor e clique em **Testar processamento**.
3. Aguarde a confirmação. O navegador envia uma tarefa, o Django a grava no PostgreSQL, o processo em segundo plano a executa e o navegador consulta o resultado.
4. Para conferir o histórico, rode `python dev.py django atividades --limite 3`. As três linhas da execução mostram a mesma tarefa e o mesmo identificador de rastreio, da mais recente para a mais antiga.

O [estado dos serviços](http://127.0.0.1:8012/api/v1/health) também pode ser consultado diretamente. O valor `ok` confirma a comunicação com o PostgreSQL e um sinal recente do processador. Se aparecer `degradado`, confira se o processo de tarefas está ativo.

## Configuração das integrações

Abra [Configurações → Integrações](http://127.0.0.1:8012/configuracoes.html#bling) com a conta administradora. O servidor mostra a situação de cada serviço. A equipe pode consultar os resultados.

1. Na pasta privada `.local`, abra o arquivo `integracoes.env` que o inicializador cria automaticamente. Use um valor por linha, sem espaços em torno do sinal de igual. Não envie este arquivo a ninguém.
2. Para usar o Gemini, preencha `GEMINI_API_KEY` com uma chave do [Google AI Studio](https://aistudio.google.com/apikey). A chave é suficiente para o teste. O modelo padrão é `gemini-3.1-flash-lite`. Caso sua conta utilize outro modelo compatível, informe o identificador em `GEMINI_MODEL`.
3. Para o Bling, use o ID e o segredo do aplicativo nos campos `BLING_CLIENT_ID` e `BLING_CLIENT_SECRET`. Confira no [portal de aplicativos do Bling](https://developer.bling.com.br/aplicativos) as permissões de leitura de empresa, contatos, produtos, saldos e situações. A URL de retorno cadastrada no provedor precisa coincidir com a indicada na tela. Use um aplicativo de testes separado se a loja já tem uma integração publicada.
4. O endereço local padrão de retorno é `http://127.0.0.1:8012/api/public/bling/callback`. Deixe `BLING_REDIRECT_URI` vazio para usar a origem do servidor com essa rota. Se o Bling exigir uma origem pública HTTPS, a autorização real dependerá de um ambiente compatível com o endereço cadastrado. Não substitua uma URL de produção em uso para experimentar localmente.
5. Salve, rode `python dev.py parar` e depois `python dev.py`. Entre usando o mesmo endereço de origem configurado. Por exemplo, `localhost` e `127.0.0.1` mantêm sessões diferentes.
6. Use **Testar Gemini** para verificar a interpretação de um comentário fictício. O teste consome uma requisição no projeto do Google. Nenhuma informação de clientes é usada.
7. Clique em **Conectar Bling**, autorize o aplicativo no portal e aguarde o retorno. Digite o código exato de uma peça ou variação existente no Bling e clique em **Executar os cinco testes**. Você pode conferir cada resultado e selecionar a situação dos pedidos. É possível manter o padrão do Bling.
8. **Atividades** mostra as últimas 30 operações das integrações separadas do histórico de contas e das ações simuladas no navegador.

## Clientes e perfis do Instagram

Em [Clientes](http://127.0.0.1:8012/clientes.html), o cadastro é compartilhado por todas as contas aprovadas. A busca também está disponível pelo atalho **Ctrl+K**.

1. Use **Nova cliente** para cadastrar por nome ou selecionar um contato no Bling. A pesquisa externa requer conexão autorizada e aceita nome ou documento completo. A lista exibe somente o final do documento.
2. Em **Detalhes**, edite o nome ou use **Adicionar perfil**. Uma cliente pode ter vários perfis. Para transferir um perfil que já tenha vínculo, confira os nomes e confirme a transferência.
3. Em cadastros feitos apenas por nome, use **Associar contato Bling** para completar a identificação. A associação adota o nome e o documento do contato selecionado. Sem essa identificação, o pedido permanece com pendência.
4. **Perfis sem vínculo** lista os perfis de pedidos abertos no servidor e a última live de cada um. A lista fica vazia enquanto só houver lives de exemplo. **Desvincular** mantém a cliente. A exclusão só fica disponível para um cadastro sem perfis e sem pedidos.

## Gestão de lives

1. Em [Nova live](http://127.0.0.1:8012/nova-live.html), informe o título e a data. O servidor registra a conta responsável e abre a transmissão em rascunho.
2. Na tela de importação, cole o texto em ordem cronológica e clique em **Salvar rascunho**. A equipe pode retomá-lo pelo [Histórico](http://127.0.0.1:8012/historico.html). Salvar mantém o texto sem interpretar os comentários ou criar pedidos.
3. No Histórico, filtre por nome e situação. Use os três pontos na linha da transmissão para ver o resumo, editar nome e data ou arquivar. Para desfazer, selecione **Arquivadas**, abra o resumo e clique em **Restaurar live**.
4. No painel, selecione o período desejado. **Todo o período** também mostra transmissões com data futura. As arquivadas ficam fora dos indicadores e da busca rápida. Pedidos processados excluem os que estão apenas em espera. Os totais do painel refletem os registros do Vizalis e não representam faturamento do Bling.

A opção **Lives da equipe → Abrir demonstração** permite testar o fluxo simulado em uma aba. Use somente dados fictícios nos exemplos. O botão **Demonstração → Voltar às lives da equipe** retoma os dados do servidor. Os exemplos antigos do navegador continuam separados. Mesmo na demonstração, confirmar um vínculo pela Conferência altera o cadastro real da equipe quando o sistema está aberto pelo servidor.

## Etapa 9 · Painel e histórico das lives

1. Em **Dashboard**, escolha os últimos 7, 30 ou 90 dias ou **Todo o período**. O intervalo usa a data da transmissão no horário de Brasília. As variações comparam com os dias imediatamente anteriores quando há uma base de comparação.
2. Clique em uma situação com pedidos na legenda do gráfico. Selecione o pedido para abrir os detalhes na conferência. **Falhas de envio** mostra somente pedidos com erro. Eles já fazem parte das exceções.
3. Abra **Pendências** para revisar os pedidos e os comentários sem perfil. Um pedido criado no Bling com situação pendente continua contado como enviado e também aparece para revisão. O sino reúne avisos de todas as lives ativas, independentemente do período do painel.
4. Em **Unidades em espera**, veja quantas peças ainda faltam e abra a fila do produto na live. Se uma cliente pediu três e recebeu uma alocação, faltam duas. As peças atendidas do indicador principal contam somente itens com atendimento integral. Cada perfil com atendimento integral conta uma vez por live.
5. Use **Ver histórico** para manter o intervalo ao consultar as lives. Combine os filtros de data, nome, situação, arquivo e atividade. Os totais consideram todas as páginas do resultado. Abra os três pontos e selecione **Atividades da live** para ver as ações da equipe, começando pelas mais recentes.

O botão **Atualizar dados** renova os indicadores e mantém os filtros. Com a página visível, os dados são atualizados em intervalos de um minuto ou a cada cinco segundos durante o processamento. Um diálogo aberto pausa as atualizações automáticas. Essas consultas usam os dados registrados no Vizalis e não disparam vendas nem consultas externas.

## Importação de comentários com Gemini

1. Entre em **Lives da equipe**. Abra uma live em [Importar comentários](http://127.0.0.1:8012/importar.html) ou crie uma nova. A integração usa a chave e o modelo configurados no servidor.
2. Cole as mensagens em ordem cronológica. O sistema reconhece os [blocos copiados do Instagram](Contextos/02-fluxo-live-interpretacao.md), com a legenda da foto, o nome do perfil, a mensagem e “Responder”. Para texto manual, use uma mensagem por linha como `@perfil: quero 2 BR123`. Um perfil isolado com arroba identifica a próxima mensagem. O limite da tela é de 150.000 caracteres.
3. **Salvar rascunho** guarda o texto sem consultar o Gemini. Para interpretar, retire dados pessoais desnecessários, clique em **Processar comentários** e confirme. A operação usa a cota do Gemini. O servidor substitui os nomes dos perfis por números e procura ocultar contatos no texto livre. Outros dados escritos na mensagem ainda podem seguir para o Google.
4. Acompanhe o progresso ou saia e volte à mesma live. O processo em segundo plano precisa estar ativo. Se a conexão falhar durante a leitura de um lote, a fila tenta novamente sem repetir os lotes já validados.
5. Filtre os comentários por classificação, confira ambiguidades e abra **Conferir pedidos**. Os itens exibem código, variação, quantidade e a posição original do pedido na live. As mensagens sem perfil não geram pedidos automaticamente.
6. **Reimportar comentários** exige confirmação. Quando a nova interpretação termina com sucesso, ela substitui os itens e as correções anteriores. Uma falha mantém a conferência anterior. Lives arquivadas, concluídas, em processamento, com itens bloqueados ou com pedidos enviados ou em envio ficam protegidas.

Se a cliente escrever “quero duas do BR001”, “mais uma dessa” e “troca BR001 por CL005”, o resultado será três unidades de CL005. A lista mostra as alterações de quantidade e de código. Quando houver várias peças possíveis, confira os comentários ambíguos antes de seguir.

## Conferência e lista de espera

1. Abra **Conferência** após a importação. O Gemini sugere eventos, e o Django aplica as regras de quantidade, prioridade, alteração, cancelamento e duplicidade. Cada perfil tem seu pedido na live, inclusive quando dois perfis pertencem à mesma cliente.
2. Com o Bling conectado, o servidor consulta os produtos, variações, preços e saldos em segundo plano. Sem conexão, é possível revisar os pedidos. Após conectar em **Configurações**, use **Reprocessar** para consultar o estoque e atualizar os vínculos sem chamar o Gemini.
3. Filtre por **Exceções**. Abra **Conferir** para vincular a cliente, ajustar o código, a variação ou a quantidade, remover uma linha ou confirmar uma possível duplicidade. Uma cliente precisa de contato no Bling para o pedido ficar válido.
4. Em **Ambíguos**, confira cada comentário, inclua os itens necessários e clique em **Marcar como revisado**. A marcação por si só não cria um item. Um item criado a partir do comentário recebe a prioridade dele. Adições avulsas entram no fim. Editar um item mantém sua posição de origem.
5. Em **Lista de espera**, abra **Ver fila** para conferir a ordem e as quantidades por produto ou variação. Uma linha parcial ocupa uma posição pelo saldo que falta e deixa o pedido em exceção. O total considera apenas as linhas integralmente atendidas. A página mostra a data da consulta. Preços e saldos podem mudar depois dela.

O recálculo distribui o saldo somente dentro da live e conserva as quantidades de pedidos protegidos. A lista não faz reserva, baixa de estoque, envio de venda, cálculo de frete ou contato com clientes. **Reimportar comentários** substitui os ajustes manuais após uma nova interpretação bem-sucedida. Use **Reprocessar** para preservá-los.

## Envio de vendas ao Bling

O sistema inicia com a criação de vendas desativada. Enquanto o modo de teste estiver ativo, a equipe pode revisar pedidos e consultar dados. A importação e o recálculo de estoque nunca disparam vendas.

1. Em **Configurações → Integrações**, conecte o aplicativo à conta certa e confira as permissões de consulta, criação e atualização de pedidos de venda. Execute os cinco testes de leitura. Eles não validam a permissão de escrita.
2. Escolha a situação dos pedidos ou mantenha o padrão do Bling. Confira com a loja se essa situação movimenta estoque. Para testar a escrita, use uma conta de homologação autorizada e dados fictícios.
3. Para liberar vendas no ambiente autorizado, configure `BLING_ORDER_WRITES_ENABLED=true` no servidor web e no processador. No desenvolvimento local use `.local/integracoes.env`. Reinicie os dois processos. O padrão é `false`.
4. Uma administradora deve ativar o modo automático. A equipe poderá então confirmar vendas na **Conferência**. Para suspender novas vendas, volte ao modo de teste. Uma operação já aceita pelo Bling pode ter efeito.
5. Confira os vínculos, os preços e os saldos. Reprocesse se a conta foi reconectada. Abra um pedido para enviá-lo individualmente ou use **Enviar ao Bling** para revisar o lote da live inteira. O lote inclui todos os pedidos elegíveis, inclusive os que estiverem fora do filtro visual. Revise a lista e o total antes de confirmar.
6. Acompanhe o resultado na mesma página. O servidor continua o envio se você fechar a aba. O estoque é conferido novamente antes da criação. Cada perfil mantém seu próprio pedido. Apenas linhas integralmente atendidas entram na venda. Frete e negociação da espera ficam com a equipe.

### Se algo falhar

- **Falhas de envio** mostra o motivo por pedido. Quando houver recusa explícita, corrija os dados se necessário, reprocesse e confirme de novo.
- **Localizar venda no Bling** procura uma criação sem resposta conclusiva. Para evitar duplicação, essa ação apenas consulta a referência. Se ela permanecer sem resultado ou divergente, confira a referência no ERP antes de qualquer intervenção.
- **Situação pendente** indica venda confirmada. Abra os detalhes e use **Atualizar situação no Bling**. O sistema confere a situação atual e só pede a mudança se ainda for necessária.
- A live é concluída quando todos os pedidos estão enviados, as situações estão confirmadas e não restam comentários ambíguos para revisar. Uma venda enviada permanece protegida mesmo se outra falhar.


## Ambiente local

O projeto foi testado no Windows com Python 3.12 e PostgreSQL 18. A primeira execução usa a internet para instalar os pacotes Python. O inicializador procura os executáveis `initdb` e `pg_ctl` na instalação do PostgreSQL. Em outra instalação, aponte `PG_BIN` para a pasta `bin` antes de rodar o comando.

O inicializador instala os pacotes em `.venv`, cria um banco dedicado em `.local/pgdata`, gera senhas e chaves, aplica as migrações e inicia os dois processos. O PostgreSQL escuta apenas em `127.0.0.1` e prefere a porta `55438`. Se ela estiver ocupada na primeira execução, a porta escolhida ficará salva na configuração.

| Comando na raiz | Função |
| --- | --- |
| `python dev.py` | Inicia o ambiente local na porta 8012 |
| `python dev.py iniciar --porta 8013` | Escolhe outra porta web |
| `python dev.py parar` | Encerra os serviços deste projeto |
| `python dev.py preparar` | Inicia o banco, aplica migrações e revisa permissões |
| `python dev.py testar --noinput` | Executa a suíte em um banco de teste separado, reservado para testes |
| `python dev.py django check` | Verifica a configuração do Django |
| `python dev.py django makemigrations --check --dry-run` | Verifica se faltam migrações |
| `python dev.py django atividades` | Lista as últimas 20 atividades |
| `python dev.py banco` | Inicia apenas o PostgreSQL |
| `python dev.py parar-banco` | Para o banco quando o servidor está desligado |

Reinicie o servidor após alterações em Python. Para mudanças no HTML, CSS ou JavaScript, recarregue a página.

### Dados e credenciais

- `.local/desenvolvimento.env` guarda as chaves e as credenciais locais. `.local/postgres.pw` pertence ao administrador da instância dedicada. O servidor e o processador usam a conta limitada `vizalis_app`. A conta `vizalis_owner` é usada nas migrações e nos testes.
- Preserve a pasta `.local`. Ela contém o banco e as chaves necessárias para recuperar campos cifrados. Não a compartilhe nem envie junto com o código. Mantenha uma cópia protegida das chaves e backups do banco antes de usar dados reais.
- A loja começa em modo de teste. A alteração do modo por um administrador é registrada no banco e compartilhada por toda a equipe.
- Não coloque segredos no HTML, em `front-end/js` ou no repositório. O modelo [back-end/.env.example](back-end/.env.example) contém apenas a estrutura das variáveis de produção.

## Organização

| Caminho | Conteúdo |
| --- | --- |
| [front-end](front-end/README.md) | Páginas, estilos, scripts e imagens |
| [back-end/config](back-end/config) | Ambientes, rotas, respostas de erro e segurança |
| [back-end/contas](back-end/contas) | Estrutura dos usuários e permissões |
| [back-end/loja](back-end/loja) | Clientes, perfis, lives, comentários, eventos, pedidos, itens e configurações |
| [back-end/infra](back-end/infra) | API, tarefas, registros de atividades e criptografia |
| [Guia técnico](back-end/README.md) | Contrato da API, execução da fila e ambiente de produção |
