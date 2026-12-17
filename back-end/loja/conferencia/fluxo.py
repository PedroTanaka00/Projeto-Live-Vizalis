"""Transações curtas na live. O worker consulta o Bling fora desses bloqueios."""

from contas.models import Usuario
from infra import fila
from loja.integracoes import bling
from loja.integracoes.http import Falha
from loja.lives.servicos import localizar
from loja.models import ConexaoBling, ItemPedido, Live, Pedido
from loja.vendas.regras import pode_concluir

from . import alocacao, catalogo

TIPO = "resolver_estoque"
Estado = ItemPedido.Estado


def conectado():
    return bling.conectado(ConexaoBling.objects.filter(pk=1).first())


def agendar(live, usuario, rastreio):
    return fila.enfileirar(
        TIPO,
        live=live,
        usuario=usuario,
        rastreio=rastreio,
        parametros={
            "versao": live.atualizado_em.isoformat(),
            "conexao": str(ConexaoBling.objects.get(pk=1).autorizacao),
        },
    )


def apos_importacao(tarefa):
    """A reserva anterior já foi encerrada dentro da mesma transação."""
    live = localizar(tarefa.live_id, True)
    if ItemPedido.objects.filter(pedido__live=live, estado=Estado.PENDENTE).exists():
        agendar(live, tarefa.solicitante, tarefa.rastreio)


def atualizar(request, live):
    online = conectado()
    n = alocacao.aplicar(live, Estado.PENDENTE if online else Estado.SEM_BLING)
    tarefa = agendar(live, request.user, request.rastreio) if online and n else None
    if not n and pode_concluir(live):
        live.estado = Live.Estado.CONCLUIDA
        live.save(update_fields=["estado", "atualizado_em"])
    return {"versao": live.atualizado_em.isoformat(), "processando": bool(tarefa)}


def atual(tarefa, live):
    return (
        live.estado == Live.Estado.CONFERENCIA
        and not live.arquivada_em
        and live.atualizado_em.isoformat() == tarefa.parametros.get("versao")
        and not live.pedidos.filter(estado=Pedido.Estado.ENVIANDO).exists()
    )


def resolver(tarefa):
    def renovar():
        if not fila.renovar(tarefa):
            raise fila.Interrompida("RESERVA_EXPIRADA")
        if not Usuario.objects.filter(
            pk=tarefa.solicitante_id,
            is_active=True,
            papel__in=(Usuario.Papel.ADMIN, Usuario.Papel.EQUIPE),
        ).exists():
            raise fila.Interrompida("ACESSO_REVOGADO")

    live = localizar(tarefa.live_id)
    if not atual(tarefa, live):
        raise fila.Interrompida("LIVE_PROTEGIDA")
    pares = set()
    for p in live.pedidos.prefetch_related("itens"):
        itens = list(p.itens.all())
        if not alocacao.protegido(p, itens):
            pares.update(alocacao.par(item) for item in itens)
    try:
        return catalogo.buscar(pares, renovar)
    except Falha as exc:
        # Uma falha não deve publicar só parte dos lotes nem usar o saldo anterior.
        raise fila.Interrompida(exc.codigo) from None


def publicar(tarefa, consulta):
    live = localizar(tarefa.live_id, True)
    if not atual(tarefa, live):
        raise fila.Interrompida("LIVE_PROTEGIDA")
    if not tarefa.solicitante or not tarefa.solicitante.aprovado:
        raise fila.Interrompida("ACESSO_REVOGADO")
    c = ConexaoBling.objects.filter(pk=1).first()
    if not bling.conectado(c) or str(c.autorizacao) != tarefa.parametros.get("conexao"):
        raise fila.Interrompida("BLING_DESCONECTADO")
    live.estoque_conexao = c.autorizacao
    n = alocacao.aplicar(live, consulta)
    return {"itens": n, "produtos": len(consulta.saldos)}


def falhar(tarefa):
    live = localizar(tarefa.live_id, True)
    if atual(tarefa, live):
        alocacao.aplicar(
            live,
            Estado.SEM_BLING if tarefa.codigo_erro == "BLING_DESCONECTADO" else Estado.ERRO_BLING,
        )
