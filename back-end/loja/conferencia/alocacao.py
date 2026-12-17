"""Distribuição do saldo por produto, restrita a uma transmissão."""

from collections import Counter, defaultdict
from decimal import Decimal

from django.utils import timezone

from loja.models import ItemPedido, Pedido, PerfilInstagram

from . import catalogo

Estado = ItemPedido.Estado
MOTIVOS = {
    Estado.PENDENTE: "estoque_pendente",
    Estado.SEM_BLING: "sem_bling",
    Estado.ERRO_BLING: "erro_bling",
    Estado.NAO_ENCONTRADO: "nao_encontrado",
    Estado.VARIACAO: "variacao",
    Estado.PARCIAL: "parcial",
}


def protegido(pedido, itens):
    return bool(
        pedido.estado in (Pedido.Estado.ENVIADO, Pedido.Estado.ENVIANDO)
        or pedido.pedido_bling is not None
        or pedido.enviado_em
        or pedido.numero_bling
        or pedido.criacao_incerta
        or any(i.bloqueado for i in itens)
    )


def par(item):
    return catalogo.codigo(item.codigo), item.variacao


def distribuir(itens, consulta, abertos):
    restantes = Counter(consulta.saldos if isinstance(consulta, catalogo.Consulta) else {})
    fila = Counter()
    # O saldo consultado não informa quais pedidos da live já tiveram baixa.
    # Nunca redistribuir uma unidade ainda comprometida por um grupo protegido.
    for item in itens:
        if item.pedido_id in abertos or not item.produto_bling:
            continue
        restantes[item.produto_bling] -= item.alocada
    for item in itens:
        if item.pedido_id not in abertos:
            continue
        item.alocada = 0
        item.saldo_consultado = item.posicao_espera = None
        item.produto_bling = item.preco = None
        item.nome_produto = ""
        if isinstance(consulta, str):
            item.estado = consulta
            continue
        produto = consulta.produtos[par(item)]
        item.estado = produto.estado
        item.nome_produto = produto.nome
        if not produto.id:
            continue
        chave = produto.id
        item.produto_bling = chave
        item.preco = produto.preco
        item.saldo_consultado = consulta.saldos[chave]
        item.alocada = min(item.quantidade, max(0, restantes[chave]))
        restantes[chave] -= item.alocada
        if item.alocada == item.quantidade:
            item.estado = Estado.ATENDIDO
        else:
            fila[chave] += 1
            item.posicao_espera = fila[chave]
            item.estado = Estado.PARCIAL if item.alocada else Estado.ESPERA


def classificar(pedido, itens, cliente, ambiguo):
    motivos = []
    if not cliente:
        motivos.append("cliente_nao_identificada")
    elif not cliente.contato_bling:
        motivos.append("cliente_sem_bling")
    if ambiguo:
        motivos.append("comentario_ambiguo")
    if any(i.possivel_duplicidade and not i.duplicidade_revisada for i in itens):
        motivos.append("possivel_duplicidade")
    motivos.extend(dict.fromkeys(MOTIVOS[i.estado] for i in itens if i.estado in MOTIVOS))
    atendidos = [i for i in itens if i.estado == Estado.ATENDIDO]
    total = sum((i.preco * i.alocada for i in atendidos), Decimal(0))
    if total >= 10**12:
        motivos.append("total_invalido")
        total = Decimal(0)
    pedido.cliente = cliente
    pedido.excecoes = motivos
    pedido.total = total
    pedido.estado = (
        Pedido.Estado.EXCECAO
        if motivos
        else (Pedido.Estado.VALIDO if atendidos else Pedido.Estado.ESPERA)
    )


def aplicar(live, consulta):
    """Chamado com a live bloqueada. Nunca faz uma chamada ao provedor."""
    pedidos = list(live.pedidos.select_for_update().order_by("pk"))
    itens = list(ItemPedido.objects.select_for_update().filter(pedido__in=pedidos))
    grupos = defaultdict(list)
    for item in itens:
        grupos[item.pedido_id].append(item)
    abertos = {p.pk: p for p in pedidos if not protegido(p, grupos[p.pk])}
    alterados = [i for i in itens if i.pedido_id in abertos]
    distribuir(itens, consulta, abertos)
    ambiguos = set(
        live.comentarios.filter(classificacao="ambiguo", revisado=False).values_list(
            "perfil", flat=True
        )
    )
    perfis = {p.grupo.removeprefix("h:") for p in abertos.values()}
    clientes = {
        p.perfil: p.cliente
        for p in PerfilInstagram.objects.select_related("cliente").filter(perfil__in=perfis)
    }
    agora = timezone.now()
    atualizar = []
    for p in abertos.values():
        perfil = p.grupo.removeprefix("h:")
        if not grupos[p.pk] and perfil not in ambiguos:
            p.delete()
            continue
        classificar(p, grupos[p.pk], clientes.get(perfil), perfil in ambiguos)
        p.codigo_erro = ""
        p.atualizado_em = agora
        atualizar.append(p)
    for i in alterados:
        i.atualizado_em = agora
    ItemPedido.objects.bulk_update(
        alterados,
        [
            "produto_bling",
            "nome_produto",
            "preco",
            "alocada",
            "posicao_espera",
            "saldo_consultado",
            "estado",
            "atualizado_em",
        ],
        batch_size=300,
    )
    Pedido.objects.bulk_update(
        atualizar,
        ["cliente", "total", "excecoes", "estado", "codigo_erro", "atualizado_em"],
        batch_size=400,
    )
    confirmado = isinstance(consulta, catalogo.Consulta) and bool(alterados)
    live.estoque_verificado_em = agora if confirmado else None
    if not confirmado:
        live.estoque_conexao = None
    live.save(update_fields=["estoque_verificado_em", "estoque_conexao", "atualizado_em"])
    return len(alterados)
