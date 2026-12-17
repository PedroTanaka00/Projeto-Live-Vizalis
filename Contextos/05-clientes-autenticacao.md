# 05 · Contas da equipe, clientes e perfis

[Índice](README.md) · [Próximo · Bling](06-integracao-bling.md)

A **conta da equipe** dá acesso ao sistema. O **cadastro da cliente** identifica quem comprou. O **perfil do Instagram** liga o comentário ao cadastro. O **contato do Bling** identifica o destinatário da venda no ERP. Uma compradora não precisa criar uma conta de acesso ao Vizalis.

## Entrada e permissões

O Django usa [Usuario](../back-end/contas/models.py) com UUID e e-mail único normalizado em minúsculas. O servidor valida a senha e usa Argon2 como primeira opção de hash. A sessão dura até 12 horas. A interface consulta `GET /api/v1/me`. Os controles efetivos ficam em [seguranca.py](../back-end/contas/seguranca.py), nas rotas de página e nas verificações de cada operação.

| Papel | Acesso previsto |
| --- | --- |
| `pendente` | Pode entrar para consultar a própria aprovação e sair. Aguarda liberação para trabalhar com a loja |
| `equipe` | Com conta ativa, pode trabalhar nas lives, clientes, conferência e espera, consultar resultados e confirmar pedidos quando a venda estiver liberada |
| `admin` | Com conta ativa, também gerencia acessos, conecta e desconecta o Bling, executa testes das integrações e escolhe modo e situação de vendas |
| `revogado` | Fica sem acesso. Restaurar exige nova entrada e mantém as sessões antigas inválidas |

### Como liberar uma pessoa

1. A pessoa cria a conta com nome, e-mail, senha e confirmação. Em produção, o cadastro público gera uma conta pendente, inclusive quando é o primeiro cadastro.
2. Uma administradora abre **Configurações → Equipe**, confere a identidade e seleciona **Aprovar acesso**. Se necessário, clica em **Atualizar**.
3. A pessoa usa **Verificar novamente** ou aguarda a consulta automática da tela. A aprovação concede o papel `equipe`.
4. Para interromper o acesso, use **Revogar acesso**. A mudança de `versao_acesso` invalida as sessões anteriores. O painel protege as contas administrativas.

A tela de aprovação não promove pessoas a administradoras. A criação administrativa em uma instalação nova usa `python manage.py createsuperuser` em um terminal privado apontado ao ambiente correto. Essa operação cria também um superusuário Django. No desenvolvimento local, a primeira conta criada por acesso de loopback com banco vazio recebe o papel `admin` automaticamente. Veja [contas/api.py](../back-end/contas/api.py).

### Senha e recuperação

O menu da conta permite trocar a senha com a senha atual e preservar apenas a sessão em uso. Em **Esqueci minha senha**, o servidor evita revelar se o e-mail está cadastrado. O envio depende do worker. Há limites de tentativas persistidos em `LimiteAcesso`.

[correio.py](../back-end/contas/correio.py) monta o link no momento do envio. O processo descarta pedidos antigos de recuperação com mais de dez minutos ou invalidados por mudança da conta. O link gerado vale por 30 minutos e perde a validade após o uso. A tela retira os dados do fragmento da URL e envia a redefinição pelo corpo da requisição.

- **Local sem SMTP** · a mensagem fica em `.local/emails`. Trate o arquivo como credencial temporária.
- **Produção** · requer origem pública e SMTP configurados. Sem remetente e servidor disponíveis, a recuperação pode retornar indisponibilidade. Veja [ambiente e e-mail](08-ambiente-testes-operacao.md).

## Como identificar uma cliente na conferência

| O que a equipe encontrou | Como proceder |
| --- | --- |
| O perfil já está ligado à pessoa certa | Confira o nome e se há contato do Bling. O vínculo será reutilizado nas próximas lives. |
| A cliente já consta em **Clientes** | Selecione o cadastro e adicione o perfil. Uma cliente pode ter vários perfis. |
| A cliente só existe no Bling | Pesquise por nome com pelo menos duas letras ou por CPF/CNPJ completo. Selecione o contato. O servidor consulta novamente o ID e usa os dados oficiais. |
| Apenas o nome é conhecido | Cadastre pelo nome. O pedido continua com `cliente_sem_bling` até usar **Associar contato Bling**. |
| Não há vínculo | O motivo é `cliente_nao_identificada`. Confira **Perfis sem vínculo** e a última live do perfil antes de vinculá-lo. |
| O perfil aponta para outra pessoa | Confira os dois nomes e confirme a transferência. Se outra pessoa alterou o vínculo, recarregue os dados e reavalie. |

[servicos.py](../back-end/loja/clientes/servicos.py) retira a arroba, converte o perfil para minúsculas e aceita até 30 caracteres entre letras de a a z, números, ponto e sublinhado. Recusa pontos consecutivos, iniciais ou finais. O banco garante que cada perfil pertença a uma cliente por vez. O ID do contato do Bling também é único quando informado.

Transferir ou remover um vínculo reavalia a identificação dos pedidos abertos elegíveis sem reconstruir as linhas e as alocações. Pedidos protegidos e lives concluídas ou arquivadas conservam o histórico. **Desvincular** mantém a cliente. A exclusão de cadastro exige ausência de perfis e pedidos. Essas ações alteram o cadastro do Vizalis sem editar o contato no Bling.

## Tratamento dos dados

[contatos.py](../back-end/loja/clientes/contatos.py) verifica o contato selecionado no servidor. [identidade.py](../back-end/loja/identidade.py) normaliza o documento, gera um índice com HMAC para busca exata e mascara a apresentação com apenas os quatro últimos caracteres. O valor completo fica cifrado. O texto das lives, nomes e perfis permanecem acessíveis à equipe aprovada. Evite copiá-los para testes, relatórios ou registros de erro.

**Testes de referência** · [Acesso](../back-end/contas/test_acesso.py), [cadastros simultâneos](../back-end/contas/test_concorrencia.py) e [clientes](../back-end/loja/test_clientes.py).
