from uuid import UUID

from django.db import transaction
from django.utils import timezone

from infra import fila
from infra.models import Atividade
from loja.lives.api import endpoint, ler
from loja.lives.servicos import ATIVAS, Problema, localizar
from loja.models import Live, Pedido

from . import regras


def selecao(dados, pk):
    campos = {"versao", "confirmar", "revisao" if pk else "pedidos"}
    if set(dados) != campos or dados.get("confirmar") is not True:
        raise Problema("Confirme na Conferência os pedidos a enviar.", "CONFIRMAR_ENVIO")
    revisoes = {str(pk): dados["revisao"]} if pk else dados["pedidos"]
    if (
        not isinstance(revisoes, dict)
        or not revisoes
        or any(not isinstance(v, str) for v in revisoes.values())
    ):
        raise Problema("Informe os pedidos e suas revisões.")
    try:
        if any(str(UUID(k)) != k for k in revisoes):
            raise ValueError
    except ValueError:
        raise Problema("Identificador de pedido inválido.") from None
    return revisoes


@endpoint("POST")
@transaction.atomic
def enviar(request, pk=None, live_id=None):
    dados = ler(request)
    revisoes = selecao(dados, pk)
    if pk:
        live_id = Pedido.objects.filter(pk=pk).values_list("live_id", flat=True).first()
        if not live_id:
            raise Problema("Pedido não encontrado.", "PEDIDO_AUSENTE", 404)
    live = localizar(live_id, True)
    if live.arquivada_em or live.estado != Live.Estado.CONFERENCIA:
        raise Problema("Esta live não está aberta para envio.", "LIVE_PROTEGIDA", 409)
    if (
        live.tarefas.filter(estado__in=ATIVAS).exists()
        or live.pedidos.filter(estado=Pedido.Estado.ENVIANDO).exists()
    ):
        raise Problema("Já há uma operação nesta live.", "LIVE_EM_USO", 409)
    if dados["versao"] != live.atualizado_em.isoformat():
        raise Problema("Atualize a conferência para enviar.", "LIVE_ALTERADA", 409)
    cfg, c = regras.configuracao()
    if codigo := regras.bloqueio(cfg, c):
        raise Problema(regras.mensagem(codigo), codigo, 409)
    pedidos = list(
        live.pedidos.select_for_update(of=("self",))
        .select_related("cliente")
        .filter(pk__in=revisoes)
        .prefetch_related("itens")
        .order_by("pk")
    )
    if len(pedidos) != len(revisoes):
        raise Problema("Confira a seleção de pedidos desta live.", "PEDIDO_AUSENTE", 404)
    agora = timezone.now()
    ids = []
    for p in pedidos:
        acao = regras.operacao(p)
        if not acao or (
            acao == "situacao" and (not pk or p.situacao_destino != cfg.situacao_bling)
        ):
            raise Problema(regras.mensagem("PEDIDO_PROTEGIDO"), "PEDIDO_PROTEGIDO", 409)
        if revisoes[str(p.pk)] != regras.revisao(p, cfg):
            raise Problema(regras.mensagem("PEDIDO_ALTERADO"), "PEDIDO_ALTERADO", 409)
        itens = list(p.itens.all())
        if codigo := regras.validar(p, live, itens, c):
            raise Problema(regras.mensagem(codigo), codigo, 409)
        if acao == "enviar":
            p.conexao_envio = c.autorizacao
            p.contato_envio = p.cliente.contato_bling
            p.situacao_destino = cfg.situacao_bling
        if acao != "situacao":
            p.estado = Pedido.Estado.ENVIANDO
            p.tentativas += 1
            p.codigo_erro = ""
        p.atualizado_em = agora
        ids.append((min((i.primeira_sequencia for i in itens), default=0), p.criado_em, str(p.pk)))
    Pedido.objects.bulk_update(
        pedidos,
        [
            "estado",
            "tentativas",
            "codigo_erro",
            "conexao_envio",
            "contato_envio",
            "situacao_destino",
            "atualizado_em",
        ],
        batch_size=400,
    )
    live.save(update_fields=["atualizado_em"])
    tarefa = fila.enfileirar(
        regras.TIPO,
        live=live,
        usuario=request.user,
        rastreio=request.rastreio,
        parametros={
            "pedidos": [id for _, _, id in sorted(ids)],
            "conexao": str(c.autorizacao),
            "situacao": cfg.situacao_bling,
        },
    )
    fila.registrar(tarefa, Atividade.Acao.VENDA_SOLICITADA)
    return {
        "id": tarefa.pk,
        "estado": tarefa.estado,
        "total": len(ids),
        "versao": live.atualizado_em.isoformat(),
    }
