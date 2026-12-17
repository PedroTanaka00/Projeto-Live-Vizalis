# Vizalis Live Shop · front-end

Na raiz do projeto, rode `python dev.py` e abra o [painel](http://127.0.0.1:8012/) ou a [tela de entrada](http://127.0.0.1:8012/login.html). Entre na sua conta ou faça o primeiro cadastro. No painel, abra **Lives da equipe → Testar processamento** para verificar o caminho completo entre o navegador, o Django, o PostgreSQL e o processo em segundo plano.

## Lives da equipe

O painel inicia com os dados do servidor. Crie uma transmissão em **Nova live** e use **Salvar rascunho** na tela de importação. Use **Processar comentários** para iniciar a interpretação com o Gemini. A tela exibe o progresso, recupera o andamento após recarregar e permite filtrar os comentários classificados. Revise os pedidos e os saldos na [Conferência](../README.md#conferência-e-lista-de-espera). Veja o [guia de envio ao Bling](../README.md#envio-de-vendas-ao-bling) para confirmar vendas e tratar falhas. Consulte e gerencie as lives nos três pontos do **Histórico**. Para mais detalhes, veja o [guia de gestão de lives](../README.md#gestão-de-lives).

## Acompanhamento das lives

Em **Dashboard**, selecione um período e clique em uma situação na legenda para abrir os pedidos. Os atalhos abaixo dos gráficos aparecem conforme as pendências e as unidades em espera. **Ver histórico** leva as datas para a lista. Os filtros de data, status, arquivo e atividade ficam no endereço da página. O nome digitado no campo de busca fica no navegador. Os três pontos de cada live abrem o resumo e as atividades. Consulte o [guia de acompanhamento](../README.md#etapa-9--painel-e-histórico-das-lives).

## Testar com exemplos

Abra **Lives da equipe → Abrir demonstração** na barra do topo antes de seguir estes passos.

1. Selecione **Nova live** e preencha o título e a data.
2. Escolha **Usar exemplo** e **Processar comentários**.
3. Em **Conferir pedidos**, edite uma quantidade, revise a aba **Ambíguos** e confira os perfis sem vínculo. Feche a janela de vínculo sem confirmar se quiser apenas explorar os exemplos.
4. Abra a **Lista de espera** e confira a ordem por peça e variação.
5. Em **Configurações → Integrações**, consulte os estados do Bling e do Gemini. As verificações exigem credenciais de servidor e acesso administrativo. Veja o [guia de configuração](../README.md).
6. O botão **Demonstração**, no topo, permite começar com uma base vazia ou restaurar os exemplos. Ambas as ações substituem as alterações da demonstração após confirmação.

## Marca e aparência

O arquivo **logo-vizalis.png** fica em [assets/imagens/](assets/imagens/). O carregador do menu aceita também `logo-Vizalis.png` e as duas grafias antigas com “Visales”. Recarregue a página após substituir a imagem.

As cores, a fonte, a barra superior e o menu lateral ficam em [css/global.css](css/global.css). A fonte Inter e os ícones Lucide estão disponíveis localmente com as licenças em `assets/`.

## Mapa dos arquivos

| Arquivo ou pasta | O que editar |
| --- | --- |
| `index.html`, `css/dashboard.css`, `js/dashboard.js` | Painel, indicadores, gráficos, períodos e atalhos para pedidos e filas |
| `login.html`, `cadastro.html`, `recuperar-senha.html`, `redefinir-senha.html`, `aguardando-aprovacao.html` | Telas de conta e espera por aprovação. Usam `css/acesso.css` e `js/acesso.js` |
| `nova-live.html`, `importar.html`, `conferencia.html`, `lista-espera.html`, `clientes.html`, `historico.html`, `configuracoes.html` | Cada tela usa seu arquivo de mesmo nome em `js/` e os estilos de `css/operacao.css` |
| `css/componentes.css`, `js/interface.js` | Botões, formulários, menus, busca, avisos, tabelas e diálogos comuns |
| `js/integracoes.js` | Configuração do Bling e do Gemini, testes e modo de operação |
| `js/api.js` | Comunicação com o Django, proteção CSRF, tratamento de falhas e teste local da fila |
| `js/envio.js` | Confirmação de vendas individuais ou em lote, consulta de progresso e recuperação de falhas |
| `js/conferencia-api.js` | Consulta a conferência e a fila da equipe, salva ajustes e acompanha a atualização de saldos |
| `js/importacao.js` | Rascunho, interpretação na fila, progresso e consulta de resultados da equipe |
| `js/lives.js` | Leitura de lives, atualização do painel e histórico, consultas paginadas e troca entre a equipe e os exemplos |
| `js/dados.js`, `js/demonstracao.js` | Persistência local e dados fictícios |
| `js/interpretacao.js`, `js/regras.js` | Simulador de comentários, grupos de pedidos, distribuição de estoque e totais |
| `js/itens.js`, `js/vinculos.js` | Edição de itens e vínculo de perfis com clientes |
| `js/clientes.js`, `js/api.js` | Gestão de clientes, paginação, pesquisa e acesso ao Django |
| `js/clientes-demo.js`, `js/vinculos-demo.js` | Comportamento fictício ao abrir o HTML localmente, sem HTTP |
| `js/icones.js` | Desenhos SVG dos ícones do Lucide |

Os scripts usam o objeto compartilhado `VZ` e carregam na ordem dos elementos `script defer`. O front-end dispensa instalação de pacotes e compilação.

## Acesso e equipe

O Django controla as páginas privadas. O arquivo `js/conta.js` consulta a sessão e preenche o menu de usuário. As telas em `js/acesso.js` usam a API para autenticação e recuperação de senha. A equipe e as atividades de acesso em `js/configuracoes.js` usam os dados fornecidos pelo servidor para administradores. Não grave credenciais nem tokens de recuperação no navegador.

## Limites da demonstração

Use dados fictícios nas lives, comentários e pedidos da demonstração. Volte ao servidor por **Demonstração → Voltar às lives da equipe**. Pelo servidor, Clientes e a busca rápida acessam o cadastro da equipe. Confirmar um vínculo pela Conferência também altera esse cadastro. As telas de demonstração consultam somente os perfis marcados por essa ação. Os dados da cliente retornados pela API ficam em memória. As simulações ficam no navegador e são independentes dos cadastros reais da equipe. Os testes das integrações são independentes da demonstração de lives. A disponibilidade de cada serviço depende da configuração do servidor.

O simulador reconhece formatos simples como `@perfil: 2 BR123 dourado`. A ordem do texto define a prioridade. A proposta inicial agrupa por live e perfil. Reprocessar recalcula os itens existentes, enquanto uma nova importação substitui correções. Os saldos são de exemplo por live. A espera não reserva peças no ERP.

Abrir [index.html](index.html) diretamente permite visualizar apenas os exemplos disponíveis no código do front-end. Para usar contas, sessões, permissões e tarefas, inicie o Django pelo [guia do projeto](../README.md).
