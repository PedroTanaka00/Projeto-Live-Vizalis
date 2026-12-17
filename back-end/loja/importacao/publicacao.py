"""A troca da conferência anterior ocorre junto com a confirmação da tarefa."""

import hashlib

from loja.integracoes import bling
from loja.models import Comentario, ConexaoBling, EventoIA, ItemPedido, Pedido, PerfilInstagram

from .reducao import reduzir


def gravar(live, mensagens, eventos):
    resultados, linhas = reduzir(mensagens, eventos)
    comentarios = {}
    eventos_db = []
    pendentes = set()
    for m, tipo, nota, grupo in resultados:
        comentario = Comentario(
            live=live,
            sequencia=m.seq,
            perfil=m.perfil,
            linha_original=m.linha,
            texto=m.texto,
            classificacao=tipo,
            observacao=nota,
        )
        comentarios[m.seq] = comentario
        if tipo == "ambiguo" and m.perfil:
            pendentes.add(m.perfil)
        for ordem, e in enumerate(grupo, 1):
            eventos_db.append(
                EventoIA(
                    comentario=comentario,
                    ordem=ordem,
                    tipo=e["tipo"],
                    dados={k: v for k, v in e.items() if k not in ("tipo", "seq")},
                )
            )
    # Nenhum item obtém preço, disponibilidade ou reserva a partir da IA.
    conectado = bling.conectado(ConexaoBling.objects.filter(pk=1).first())
    perfis = set(linhas) | pendentes
    clientes = {
        p.perfil: p.cliente
        for p in PerfilInstagram.objects.filter(perfil__in=perfis).select_related("cliente")
    }
    pedidos = []
    itens = []
    origens = []
    for perfil in sorted(perfis):
        grupo = linhas.get(perfil, [])
        cliente = clientes.get(perfil)
        excecoes = []
        if not cliente:
            excecoes.append("cliente_nao_identificada")
        elif not cliente.contato_bling:
            excecoes.append("cliente_sem_bling")
        if perfil in pendentes:
            excecoes.append("comentario_ambiguo")
        if any(i.duplicado for i in grupo):
            excecoes.append("possivel_duplicidade")
        if grupo:
            excecoes.append("estoque_pendente" if conectado else "sem_bling")
        chave = hashlib.sha256(perfil.encode()).hexdigest()
        pedido = Pedido(
            live=live,
            grupo="h:" + perfil,
            cliente=cliente,
            estado=Pedido.Estado.EXCECAO,
            excecoes=excecoes,
            chave_idempotencia=f"{live.pk}:{chave}",
        )
        pedidos.append(pedido)
        for linha in grupo:
            item = ItemPedido(
                pedido=pedido,
                perfil=perfil,
                primeira_sequencia=linha.primeira,
                codigo=linha.codigo,
                variacao=linha.variacao,
                quantidade=linha.quantidade,
                possivel_duplicidade=linha.duplicado,
                estado=ItemPedido.Estado.PENDENTE if conectado else ItemPedido.Estado.SEM_BLING,
            )
            itens.append(item)
            origens.extend(
                ItemPedido.origens.through(itempedido_id=item.id, comentario_id=comentarios[seq].pk)
                for seq in linha.origens
            )
    live.pedidos.all().delete()
    live.comentarios.all().delete()
    for model, registros in (
        (Comentario, list(comentarios.values())),
        (EventoIA, eventos_db),
        (Pedido, pedidos),
        (ItemPedido, itens),
        (ItemPedido.origens.through, origens),
    ):
        model.objects.bulk_create(registros, batch_size=500)
    return {
        "comentarios": len(comentarios),
        "pedidos": len(pedidos),
        "itens": len(itens),
        "ambiguos": sum(c.classificacao == "ambiguo" for c in comentarios.values()),
    }
