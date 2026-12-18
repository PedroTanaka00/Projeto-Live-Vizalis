"""Fila PostgreSQL com tentativas limitadas e reserva recuperável.

Um trabalho só é confirmado pelo dono da reserva atual. Os handlers devem ser
idempotentes: uma interrupção após o efeito externo pode exigir nova execução.
"""

import logging
import uuid
from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from contas.correio import enviar_link
from loja.models import Configuracao

from .models import Atividade, SinalWorker, Tarefa

log = logging.getLogger("vizalis.fila")
MAX_TENTATIVAS = 3
RESERVA = timedelta(seconds=90)
INTERVALO_SINAL = 5
SINAL_VALIDO = timedelta(seconds=30)


def diagnostico(tarefa):
    # Percorre a mesma conexão e uma tabela criada por migração, sem tocar nos pedidos.
    Configuracao.objects.only("pk").get(pk=1)
    return {"banco": "ok", "fila": "ok"}


class Interrompida(Exception):
    """Apenas códigos internos e tempos de espera podem sair de um handler."""

    def __init__(self, codigo, repetir=False, aguardar=0):
        super().__init__(codigo)
        self.codigo = codigo
        self.repetir = repetir
        self.aguardar = aguardar


def interpretar_live(tarefa):
    from loja.importacao.fluxo import interpretar

    return interpretar(tarefa)


def resolver_estoque(tarefa):
    from loja.conferencia.fluxo import resolver

    return resolver(tarefa)


def verificar_pedidos_bling(tarefa):
    from loja.integracoes.diagnostico import verificar_pedidos

    return verificar_pedidos(tarefa)


def enviar_pedidos(tarefa):
    from loja.vendas.fluxo import processar

    return processar(tarefa)


def ao_falhar(tarefa):
    if tarefa.tipo == "enviar_pedidos":
        from loja.vendas.fluxo import falhar

        falhar(tarefa)

    if tarefa.tipo == "resolver_estoque":
        from loja.conferencia.fluxo import falhar

        falhar(tarefa)

    if tarefa.tipo == "interpretar_live":
        from loja.importacao.fluxo import falhar

        falhar(tarefa)


HANDLERS = {
    "diagnostico": diagnostico,
    "verificar_pedidos_bling": verificar_pedidos_bling,
    "recuperar_senha": enviar_link,
    "interpretar_live": interpretar_live,
    "resolver_estoque": resolver_estoque,
    "enviar_pedidos": enviar_pedidos,
}


def sinalizar():
    SinalWorker.objects.update_or_create(nome="fila", defaults={"visto_em": timezone.now()})


def worker_ativo():
    return SinalWorker.objects.filter(
        nome="fila", visto_em__gte=timezone.now() - SINAL_VALIDO
    ).exists()


def registrar(tarefa, acao, codigo=""):
    Atividade.objects.create(
        acao=acao,
        tarefa=tarefa,
        live_id=tarefa.live_id,
        usuario_id=tarefa.solicitante_id,
        rastreio=tarefa.rastreio,
        codigo=codigo,
    )


@transaction.atomic
def enfileirar(tipo, *, parametros=None, live=None, usuario=None, sessao_hash="", rastreio=None):
    if tipo not in HANDLERS:
        raise ValueError("Tipo de tarefa desconhecido.")
    tarefa = Tarefa.objects.create(
        tipo=tipo,
        parametros=parametros or {},
        live=live,
        solicitante=usuario,
        sessao_hash=sessao_hash,
        rastreio=rastreio or uuid.uuid4(),
    )
    registrar(tarefa, Atividade.Acao.ENFILEIRADA)
    return tarefa


@transaction.atomic
def reservar():
    agora = timezone.now()
    disponiveis = Q(estado=Tarefa.Estado.AGUARDANDO, disponivel_em__lte=agora)
    interrompidas = Q(estado=Tarefa.Estado.EXECUTANDO, reservado_ate__lte=agora)
    fila = Tarefa.objects.select_for_update(skip_locked=True).filter(disponiveis | interrompidas)
    while tarefa := fila.order_by("disponivel_em", "criado_em").first():
        if tarefa.tentativas >= MAX_TENTATIVAS:
            tarefa.estado = Tarefa.Estado.FALHOU
            tarefa.codigo_erro = "RESERVA_EXPIRADA"
            tarefa.finalizado_em = agora
            tarefa.reservado_ate = tarefa.reserva = None
            tarefa.save()
            ao_falhar(tarefa)
            registrar(tarefa, Atividade.Acao.FALHOU, tarefa.codigo_erro)
            continue
        if tarefa.estado == Tarefa.Estado.EXECUTANDO:
            registrar(tarefa, Atividade.Acao.NOVA_TENTATIVA, "RESERVA_EXPIRADA")
        tarefa.estado = Tarefa.Estado.EXECUTANDO
        tarefa.iniciado_em = agora
        tarefa.tentativas += 1
        tarefa.reserva = uuid.uuid4()
        tarefa.reservado_ate = agora + RESERVA
        tarefa.save()
        registrar(tarefa, Atividade.Acao.INICIADA)
        return tarefa
    return None


def renovar(tarefa):
    """Para trabalhos longos, renovar entre lotes e interromper se retornar False."""
    agora = timezone.now()
    renovou = Tarefa.objects.filter(
        pk=tarefa.pk,
        reserva=tarefa.reserva,
        estado=Tarefa.Estado.EXECUTANDO,
        reservado_ate__gt=agora,
    ).update(reservado_ate=agora + RESERVA)
    if renovou:
        sinalizar()
    return bool(renovou)


@transaction.atomic
def finalizar(tarefa, resultado=None, erro="", *, repetir=True, aguardar=0):
    atual = (
        Tarefa.objects.select_for_update()
        .filter(
            pk=tarefa.pk,
            estado=Tarefa.Estado.EXECUTANDO,
            reserva=tarefa.reserva,
            reservado_ate__gt=timezone.now(),
        )
        .first()
    )
    if not atual:
        return False
    agora = timezone.now()
    atual.reserva = atual.reservado_ate = None
    atual.codigo_erro = erro
    if erro and repetir and atual.tentativas < MAX_TENTATIVAS:
        atual.estado = Tarefa.Estado.AGUARDANDO
        atual.disponivel_em = agora + timedelta(seconds=max(aguardar, 2**atual.tentativas))
        acao = Atividade.Acao.NOVA_TENTATIVA
    else:
        if erro:
            ao_falhar(atual)
        elif atual.tipo == "enviar_pedidos":
            from loja.vendas.fluxo import concluir

            concluir(atual)
        elif atual.tipo == "interpretar_live":
            from loja.importacao.fluxo import publicar

            resultado = publicar(atual)
        elif atual.tipo == "resolver_estoque":
            from loja.conferencia.fluxo import publicar

            resultado = publicar(atual, resultado)
        atual.finalizado_em = timezone.now()
        atual.resultado = resultado or (atual.resultado if atual.tipo == "enviar_pedidos" else {})
        atual.estado = Tarefa.Estado.FALHOU if erro else Tarefa.Estado.CONCLUIDA
        acao = Atividade.Acao.FALHOU if erro else Atividade.Acao.CONCLUIDA
    atual.save()
    if not erro and atual.tipo == "interpretar_live":
        from loja.conferencia.fluxo import apos_importacao

        apos_importacao(atual)
    registrar(atual, acao, erro)
    return True


def executar_uma():
    tarefa = reservar()
    if not tarefa:
        return False
    try:
        resultado = HANDLERS[tarefa.tipo](tarefa)
        finalizar(tarefa, resultado)
    except Interrompida as exc:
        finalizar(tarefa, erro=exc.codigo, repetir=exc.repetir, aguardar=exc.aguardar)
    except Exception as exc:
        log.error(
            "falha tarefa=%s rastreio=%s classe=%s", tarefa.pk, tarefa.rastreio, type(exc).__name__
        )
        finalizar(tarefa, erro="FALHA_EXECUCAO")
    return True
