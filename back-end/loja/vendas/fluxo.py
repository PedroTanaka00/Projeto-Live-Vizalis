"""Envio sequencial. Cada confirmação é persistida antes da próxima chamada."""

from functools import partial

from django.db import transaction
from django.utils import timezone

from contas.models import Usuario
from infra import fila
from infra.models import Atividade, Tarefa
from loja.integracoes import bling
from loja.integracoes.http import Falha
from loja.lives.servicos import localizar
from loja.models import Live, Pedido

from . import bling as vendas
from . import regras

Estado = Pedido.Estado
Acao = Atividade.Acao


def atividade(t, p, acao, codigo=""):
    Atividade.objects.create(
        acao=acao,
        usuario_id=t.solicitante_id,
        live_id=t.live_id,
        pedido_referencia=p.pk,
        tarefa=t,
        rastreio=t.rastreio,
        codigo=codigo,
    )


def renovar(t):
    if not fila.renovar(t):
        raise fila.Interrompida("RESERVA_EXPIRADA")
    if not Usuario.objects.filter(
        pk=t.solicitante_id, is_active=True, papel__in=(Usuario.Papel.ADMIN, Usuario.Papel.EQUIPE)
    ).exists():
        raise fila.Interrompida("ACESSO_REVOGADO")


@transaction.atomic
def antes_de_criar(t, p):
    # Este marcador deve estar confirmado no banco ANTES do POST. Uma queda após
    # este ponto permite pesquisar a referência, mas nunca repetir a criação às cegas.
    renovar(t)
    mudou = Pedido.objects.filter(
        pk=p.pk,
        live_id=t.live_id,
        estado=Estado.ENVIANDO,
        criacao_incerta=False,
        pedido_bling__isnull=True,
    ).update(criacao_incerta=True, atualizado_em=timezone.now())
    if not mudou:
        raise fila.Interrompida("PEDIDO_PROTEGIDO")


@transaction.atomic
def confirmar(t, p, identificacao, reutilizado):
    if not fila.renovar(t):
        raise fila.Interrompida("RESERVA_EXPIRADA")
    p = Pedido.objects.select_for_update().get(pk=p.pk, live_id=t.live_id, estado=Estado.ENVIANDO)
    p.pedido_bling, p.numero_bling = identificacao
    p.enviado_em = timezone.now()
    p.criacao_incerta = False
    p.estado = Estado.ENVIADO
    p.codigo_erro = regras.SITUACAO if p.situacao_destino else ""
    p.save()
    p.itens.update(bloqueado=True, atualizado_em=p.enviado_em)
    atividade(t, p, Acao.VENDA_LOCALIZADA if reutilizado else Acao.VENDA_CRIADA)
    return p


def enviar(t, p):
    manter = partial(renovar, t)
    chamar = partial(vendas.executar, t, manter)
    if p.estado == Estado.ENVIADO:
        if p.codigo_erro != regras.SITUACAO:
            return "confirmados"
        resultado = "situacoes"
    else:
        if p.estado != Estado.ENVIANDO:
            raise Falha("PEDIDO_PROTEGIDO", "Pedido indisponível.")
        identificacao = vendas.procurar(chamar, p)
        localizado = bool(identificacao)
        if not localizado:
            if p.criacao_incerta:
                raise Falha("VENDA_INCERTA", "Venda ainda não localizada.")
            itens = list(p.itens.all())
            cfg, c = regras.configuracao()
            if codigo := regras.bloqueio(cfg, c) or regras.validar(p, p.live, itens, c):
                raise Falha(codigo, regras.mensagem(codigo))
            if p.contato_envio != p.cliente.contato_bling or p.conexao_envio != c.autorizacao:
                raise Falha("PEDIDO_ALTERADO", "Confira o contato da venda.")
            dados = vendas.preparar(p, itens, manter)
            antes_de_criar(t, p)
            try:
                resposta = chamar(bling.criar_venda, dados)
            except Falha as exc:
                # Só uma recusa conhecida desta criação pode liberar um novo POST.
                # Uma falha ao pesquisar uma venda anterior nunca remove a proteção.
                if exc.codigo in {
                    "VENDA_RECUSADA",
                    "LIMITE",
                    "PERMISSAO",
                    "AUTORIZACAO_EXPIRADA",
                    "ESCRITA_DESATIVADA",
                    "SEM_CONEXAO",
                    "CONFIGURACAO_ALTERADA",
                    "MODO_TESTE",
                    "TESTES_PENDENTES",
                }:
                    with transaction.atomic():
                        if not fila.renovar(t):
                            raise fila.Interrompida("RESERVA_EXPIRADA") from None
                        Pedido.objects.filter(pk=p.pk, estado=Estado.ENVIANDO).update(
                            criacao_incerta=False
                        )
                raise
            identificacao = vendas.dados(resposta)
        p = confirmar(t, p, identificacao, localizado)
        resultado = "reutilizados" if localizado else "criados"
    if p.situacao_destino:
        try:
            if p.situacao_destino != t.parametros["situacao"]:
                raise Falha("CONFIGURACAO_ALTERADA", "Confira a situação de destino.")
            vendas.situacao(chamar, p)
        except Falha:
            return "avisos"
    return resultado


def erro_pedido(p, codigo):
    if codigo == "VENDA_DIVERGENTE":
        p.criacao_incerta = True
    elif p.criacao_incerta:
        codigo = "VENDA_INCERTA"
    p.estado = Estado.ERRO
    p.codigo_erro = codigo
    p.save()


@transaction.atomic
def registrar(t, pk, resultado, erro):
    if not fila.renovar(t):
        raise fila.Interrompida("RESERVA_EXPIRADA")
    p = Pedido.objects.select_for_update().get(pk=pk, live_id=t.live_id)
    if erro:
        if p.estado == Estado.ENVIANDO:
            erro_pedido(p, erro)
            atividade(t, p, Acao.VENDA_FALHOU, p.codigo_erro)
        resultado = "falhas"
    elif p.estado == Estado.ENVIADO and p.situacao_destino:
        p.codigo_erro = regras.SITUACAO if resultado == "avisos" else ""
        p.save(update_fields=["codigo_erro", "atualizado_em"])
        atividade(t, p, Acao.SITUACAO_VENDA, p.codigo_erro)
    t.resultado[resultado] = t.resultado.get(resultado, 0) + 1
    t.resultado["concluidos"] = t.resultado.get("concluidos", 0) + 1
    Tarefa.objects.filter(pk=t.pk).update(resultado=t.resultado)


def processar(t):
    for pk in t.parametros["pedidos"][t.resultado.get("concluidos", 0) :]:
        renovar(t)
        p = Pedido.objects.select_related("cliente", "live").get(pk=pk, live_id=t.live_id)
        if p.live.arquivada_em or p.live.estado != Live.Estado.CONFERENCIA:
            raise fila.Interrompida("LIVE_PROTEGIDA")
        try:
            resultado = enviar(t, p)
        except Falha as exc:
            registrar(t, pk, "falhas", exc.codigo)
        else:
            registrar(t, pk, resultado, "")
    return t.resultado


def concluir(t):
    live = localizar(t.live_id, True)
    if regras.pode_concluir(live):
        live.estado = Live.Estado.CONCLUIDA
    live.save(update_fields=["estado", "atualizado_em"])


def falhar(t):
    live = localizar(t.live_id, True)
    for p in live.pedidos.select_for_update().filter(
        pk__in=t.parametros["pedidos"], estado=Estado.ENVIANDO
    ):
        erro_pedido(p, t.codigo_erro)
        atividade(t, p, Acao.VENDA_FALHOU, p.codigo_erro)
    live.save(update_fields=["atualizado_em"])
