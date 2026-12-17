from collections import defaultdict

from django.db import transaction

from infra import fila
from loja.lives.api import endpoint, ler
from loja.lives.servicos import ATIVAS, Problema, localizar
from loja.models import ItemPedido, Live, Pedido
from loja.vendas import regras as vendas

from . import alocacao, edicao, fluxo
from .edicao import Acao


def linha(i, origens):
    return {
        "id": i.pk,
        "perfil": i.perfil,
        "seq": i.primeira_sequencia,
        "codigo": i.codigo,
        "variacao": i.variacao,
        "nome": i.nome_produto,
        "preco": i.preco,
        "produto": str(i.produto_bling) if i.produto_bling else None,
        "qtd": i.quantidade,
        "alocada": i.alocada,
        "saldo": i.saldo_consultado,
        "status": i.estado,
        "posicao": i.posicao_espera,
        "manual": i.manual,
        "duplicado": i.possivel_duplicidade and not i.duplicidade_revisada,
        "origens": origens,
    }


def conteudo(live, cfg):
    # Ordenação global, inclusive para dois perfis que pertencem à mesma cliente.
    grupos = defaultdict(list)
    origens = defaultdict(list)
    for item, comentario in ItemPedido.origens.through.objects.filter(
        comentario__live=live, itempedido__pedido__live=live
    ).values_list("itempedido_id", "comentario_id"):
        origens[item].append(comentario)
    itens = list(ItemPedido.objects.filter(pedido__live=live))
    for i in itens:
        grupos[i.pedido_id].append(i)
    pedidos = []
    for p in live.pedidos.select_related("cliente").order_by("criado_em", "id"):
        itens_pedido = grupos[p.pk]
        pedidos.append(
            {
                "id": p.pk,
                "perfil": p.grupo.removeprefix("h:"),
                "status": p.estado,
                "cliente": {"nome": p.cliente.nome, "contato": str(p.cliente.contato_bling or "")}
                if p.cliente
                else None,
                "protegido": alocacao.protegido(p, itens_pedido),
                "excecoes": p.excecoes,
                "total": p.total,
                "envio": vendas.detalhes(p, cfg),
                "itens": [i.pk for i in itens_pedido],
            }
        )
    comentarios = [
        {
            "id": c.pk,
            "seq": c.sequencia,
            "perfil": c.perfil,
            "texto": c.texto,
            "pendente": c.classificacao == "ambiguo" and not c.revisado,
        }
        for c in live.comentarios.only(
            "id", "sequencia", "perfil", "texto", "classificacao", "revisado"
        )
    ]
    return {
        "pedidos": pedidos,
        "itens": [linha(i, origens[i.pk]) for i in itens],
        "comentarios": comentarios,
    }


@endpoint("GET")
@transaction.atomic
def consultar(request, pk):
    live = localizar(pk, True)
    if live.estado not in (Live.Estado.CONFERENCIA, Live.Estado.CONCLUIDA):
        raise Problema(
            "Aguarde a importação dos comentários antes de conferir.", "LIVE_PROTEGIDA", 409
        )
    tarefa = live.tarefas.filter(tipo=fluxo.TIPO).order_by("-criado_em").first()
    processando = live.tarefas.filter(estado__in=ATIVAS).exists()
    cfg, c = vendas.configuracao()
    base = {
        "estado": live.estado,
        "envio": vendas.resumo(live, cfg, c),
        "versao": live.atualizado_em.isoformat(),
        "processando": processando,
        "worker": fila.worker_ativo() if processando else True,
        "conectado": fluxo.conectado(),
        "estoque_verificado_em": live.estoque_verificado_em,
        "editavel": not (
            live.arquivada_em
            or live.estado != Live.Estado.CONFERENCIA
            or processando
            or live.pedidos.filter(estado=Pedido.Estado.ENVIANDO).exists()
        ),
    }
    if processando and request.GET.get("aguardar") == "1":
        return base
    dados = conteudo(live, cfg)
    falhou = any(i["status"] == "erro_bling" for i in dados["itens"])
    return {**base, **dados, "erro": tarefa.codigo_erro if tarefa and falhou else ""}


@endpoint("POST")
@transaction.atomic
def recalcular(request, pk):
    live = edicao.iniciar(pk, ler(request))
    return edicao.concluir(request, live, Acao.ESTOQUE_LIVE)


@endpoint("POST")
@transaction.atomic
def adicionar(request, pk):
    dados = ler(request)
    live = edicao.iniciar(pk, dados, "perfil", "codigo", "quantidade", "variacao", "comentario")
    item = edicao.adicionar(live, dados)
    return {**edicao.concluir(request, live, Acao.ITEM_ADICIONADO), "item": item.pk}


@endpoint("PATCH", "DELETE")
@transaction.atomic
def modificar(request, pk, item):
    dados = ler(request)
    remover = request.method == "DELETE"
    campos = () if remover else ("codigo", "variacao", "quantidade")
    live = edicao.iniciar(pk, dados, *campos)
    registro = edicao.buscar(live, item)
    if remover:
        registro.delete()
        acao = Acao.ITEM_REMOVIDO
    else:
        if set(dados) == {"versao"}:
            raise Problema("Informe os campos a corrigir.")
        edicao.campos(registro, dados)
        acao = Acao.ITEM_EDITADO
    return edicao.concluir(request, live, acao)


@endpoint("POST")
@transaction.atomic
def duplicidade(request, pk, item):
    live = edicao.iniciar(pk, ler(request))
    registro = edicao.buscar(live, item)
    if not registro.possivel_duplicidade or registro.duplicidade_revisada:
        raise Problema("Este item não tem uma duplicidade pendente.")
    registro.duplicidade_revisada = True
    registro.save(update_fields=["duplicidade_revisada", "atualizado_em"])
    return edicao.concluir(request, live, Acao.DUPLICIDADE)


@endpoint("POST")
@transaction.atomic
def revisar(request, pk, comentario):
    live = edicao.iniciar(pk, ler(request))
    c = edicao.origem(live, comentario)
    c.revisado = True
    c.save(update_fields=["revisado", "atualizado_em"])
    return edicao.concluir(request, live, Acao.COMENTARIO_REVISTO)
