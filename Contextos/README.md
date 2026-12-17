# Vizalis Live Shop · contexto do projeto

O Vizalis organiza as compras que a equipe recebe nos comentários das lives de Instagram da Vizalis Semijoias. A equipe cola as mensagens em ordem de chegada, confere a identificação de cada cliente e decide quais pedidos enviar ao Bling. A lista de espera ajuda a acompanhar as peças que faltaram.

**Referência da revisão** · 17/12/2026 · código da `master` em `3428cd3`. A pasta descreve a implementação em Python e Django que atende o [site publicado](https://vizalis-live.onrender.com/). Para usar o sistema no dia a dia, consulte também o [manual da raiz](../README.md).

## Da live à venda

1. **Entrar e criar a live.** Uma conta aprovada informa título e data. A equipe compartilha a transmissão e pode retomar o rascunho pelo Histórico.
2. **Importar.** A ordem do texto define a prioridade. Salvar mantém o rascunho. Processar inicia uma tarefa no servidor que interpreta as mensagens com o Gemini e aplica as regras da loja.
3. **Conferir.** O sistema agrupa os itens por live e perfil do Instagram. Com o Bling conectado, consulta catálogo, preços e saldos. A equipe confere os códigos, vincula as clientes e resolve ambiguidades.
4. **Revisar a espera.** A fila separa as peças por produto ou variação. Um atendimento parcial exige revisão. A equipe negocia a espera e o frete.
5. **Enviar quando liberado.** Uma pessoa confirma o pedido ou o lote na Conferência. A fila do servidor consulta a referência da venda, verifica o saldo e registra o resultado de cada pedido. O Histórico preserva a consulta posterior.

> **Situação da publicação na data da revisão**
>
> O site roda no Render e usa PostgreSQL no Neon. As credenciais do Gemini e do aplicativo Bling foram cadastradas no servidor. A autorização da loja e o resultado dos cinco testes devem ser conferidos em **Configurações → Integrações**. O envio de vendas reais foi mantido desativado. Veja [como verificar cada etapa](06-integracao-bling.md).

## Onde encontrar cada assunto

| Preciso entender… | Documento |
| --- | --- |
| Linguagens, responsabilidades, comunicação e hospedagem | [01 · Arquitetura](01-visao-geral-arquitetura.md) |
| Texto de entrada, Gemini, prioridade e correções | [02 · Importação e interpretação](02-fluxo-live-interpretacao.md) |
| Alocação, exceções, totais e prevenção de venda duplicada | [03 · Pedidos e espera](03-estoque-pedidos-espera.md) |
| Páginas, botões, scripts, painel e demonstração | [04 · Telas e navegação](04-telas-navegacao.md) |
| Aprovação, senha, permissões e vínculo com o Instagram | [05 · Contas e clientes](05-clientes-autenticacao.md) |
| Autorização, testes, modos e falhas do Bling | [06 · Integração com o Bling](06-integracao-bling.md) |
| Modelos, relações, estados e rotas HTTP | [07 · Dados e API](07-dados-api.md) |
| Como rodar localmente, testar, publicar e diagnosticar | [08 · Ambientes e operação](08-ambiente-testes-operacao.md) |
| Limites conhecidos, decisões de produto e validações pendentes | [09 · Cuidados de manutenção](09-divergencias-cuidados.md) |

## Três decisões que evitam retrabalho

- **Corrigir o saldo depois de editar um pedido** → use **Reprocessar**. Reimportar substitui os ajustes se a nova interpretação for concluída.
- **Testar com exemplos** → abra **Demonstração** e use dados fictícios. Quando o site está conectado ao servidor, o cadastro de clientes e os testes das integrações ainda podem ser reais.
- **Resolver um envio sem resposta** → use **Localizar venda no Bling**. Confira a referência antes de tentar qualquer criação manual.

Ao alterar uma regra, atualize o capítulo correspondente e os testes da área. Use dados fictícios nos exemplos. Guarde segredos, tokens, credenciais de banco e informações de clientes fora do repositório.
