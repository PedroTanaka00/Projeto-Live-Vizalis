# 04 · Telas e navegação

[Índice](README.md) · [Próximo · Contas e clientes](05-clientes-autenticacao.md)

Os arquivos HTML ficam diretamente em [front-end](../front-end). Abra o [site publicado](https://vizalis-live.onrender.com/) ou o [servidor local](http://127.0.0.1:8012/) para usar as funções conectadas. Os links para arquivos abaixo abrem o código no repositório.

## Mapa das 13 páginas

| Página | O que a pessoa faz | JavaScript principal em `front-end/js/` |
| --- | --- | --- |
| [login.html](../front-end/login.html) | Entra por e-mail e senha, acessa o cadastro ou solicita recuperação | `acesso.js` |
| [cadastro.html](../front-end/cadastro.html) | Informa nome, e-mail, senha e confirmação. O servidor define o papel | `acesso.js` |
| [aguardando-aprovacao.html](../front-end/aguardando-aprovacao.html) | Verifica a aprovação manualmente ou a cada 30 segundos com a página visível | `acesso.js` |
| [recuperar-senha.html](../front-end/recuperar-senha.html) | Solicita o link de recuperação | `acesso.js` |
| [redefinir-senha.html](../front-end/redefinir-senha.html) | Abre o link recebido e define a nova senha | `acesso.js` |
| [index.html](../front-end/index.html) | Dashboard com período, indicadores, distribuição de pedidos, pendências, espera e lives | `dashboard.js` e `lives.js` |
| [nova-live.html](../front-end/nova-live.html) | Informa título e data. Ao salvar, segue para a importação da live criada | `nova-live.js` |
| [importar.html](../front-end/importar.html) | Salva o texto, processa, acompanha o andamento e filtra o resultado | `importar.js` e `importacao.js` |
| [conferencia.html](../front-end/conferencia.html) | Confere pedidos, revisa ambiguidades, ajusta itens, identifica clientes e confirma o envio quando liberado | `conferencia.js`, `conferencia-api.js`, `itens.js`, `vinculos.js` e `envio.js` |
| [lista-espera.html](../front-end/lista-espera.html) | Consulta a prioridade por produto ou variação e o saldo que falta a cada perfil | `lista-espera.js` e `conferencia-api.js` |
| [clientes.html](../front-end/clientes.html) | Busca, cadastra e edita clientes, associa contatos e resolve perfis sem vínculo | `clientes.js` e `vinculos.js` |
| [historico.html](../front-end/historico.html) | Localiza transmissões, abre resumos e atividades, edita dados, arquiva e restaura lives | `historico.js` e `lives.js` |
| [configuracoes.html](../front-end/configuracoes.html) | Alterna entre Integrações (`#bling`), Equipe (`#equipe`) e Atividades (`#logs`) conforme o acesso | `configuracoes.js` e `integracoes.js` |

## Navegação e aparência

- O Django atende `/` e `/index.html` pelo mesmo painel. Importação, Conferência e Lista de espera usam `?live=` seguido do UUID da transmissão para abrir a mesma live.
- [interface.js](../front-end/js/interface.js) monta o menu lateral, os diálogos, o sino, a busca e os avisos. O menu recolhido mostra ícones e se expande por interação. **Ctrl+K** abre a busca rápida. [conta.js](../front-end/js/conta.js) carrega a sessão e oferece alteração de senha e saída.
- Os scripts compartilham o objeto `VZ`. Ao adicionar uma dependência, confira a ordem dos elementos `script defer` em cada página que a utiliza.
- [global.css](../front-end/css/global.css) define cores, tipografia, barra e menu. [componentes.css](../front-end/css/componentes.css) reúne componentes comuns. [operacao.css](../front-end/css/operacao.css), [dashboard.css](../front-end/css/dashboard.css) e [acesso.css](../front-end/css/acesso.css) tratam as respectivas telas.
- A identidade visual usa [logo-vizalis.png](../front-end/assets/imagens/logo-vizalis.png), [simbolo.svg](../front-end/assets/imagens/simbolo.svg) e [favicon.svg](../front-end/assets/imagens/favicon.svg). Confira a imagem branca na área de acesso, a marca na navegação e o ícone da aba ao trocar a arte.

## Como interpretar o Dashboard

O servidor calcula os indicadores em [consultas.py](../back-end/loja/lives/consultas.py) e [painel.py](../back-end/loja/lives/painel.py). São números operacionais do Vizalis. Para conferir faturamento, consulte o ERP.

| Indicador | Critério |
| --- | --- |
| Pedidos processados | Total de pedidos menos os que estão exclusivamente em `espera` |
| Clientes atendidas | Perfis distintos com ao menos um item `atendido` em cada live. Um perfil presente em duas lives pode contar duas vezes no período |
| Peças atendidas | Soma das unidades das linhas integralmente atendidas. As alocações parciais ficam fora dessa soma |
| Exceções e falhas | `excecao` agrega os pedidos em `erro`. O atalho de falhas permite isolá-los sem somá-los de novo |
| Pendências | Exceções, ambiguidades sem perfil ainda abertas e vendas já enviadas com situação pendente |
| Espera | `espera` conta linhas com posição. `faltantes` soma quantidade solicitada menos alocada nessas linhas |

O período de 7, 30 ou 90 dias inclui hoje e compara com o intervalo anterior de igual duração. Usa a data da transmissão em `America/Sao_Paulo`. **Todo o período** inclui datas futuras. O sino acompanha todas as lives ativas. As arquivadas ficam fora dos indicadores.

**Ver histórico** carrega o intervalo selecionado. Combine os filtros e abra os três pontos da live para consultar atividades ou retomar o trabalho. Aguarde o fim de qualquer operação antes de arquivar. Lives concluídas podem ser arquivadas. Para rascunhos e lives com erro, o arquivamento exige que não haja pedidos. Restaurar preserva o estado anterior.

## Demonstração e dados compartilhados

Em **Lives da equipe → Abrir demonstração**, a aba passa a mostrar lives de exemplo. [dados.js](../front-end/js/dados.js) e [demonstracao.js](../front-end/js/demonstracao.js) salvam os exemplos no `localStorage` do navegador. A escolha da demonstração é registrada no `sessionStorage` da aba por [lives.js](../front-end/js/lives.js). [interpretacao.js](../front-end/js/interpretacao.js) e [regras.js](../front-end/js/regras.js) simulam pedidos e estoque no navegador. Para sair, escolha **Demonstração → Voltar às lives da equipe**.

**Ao explorar pelo servidor, trate Clientes, busca e integrações como operações reais.** Confirmar um vínculo na Conferência pode alterar o cadastro compartilhado. Testar o Gemini pode consumir cota. Para apenas conhecer a tela, use exemplos fictícios e feche os diálogos sem confirmar alterações. Abrir o arquivo HTML diretamente oferece apenas as funções locais disponíveis.
