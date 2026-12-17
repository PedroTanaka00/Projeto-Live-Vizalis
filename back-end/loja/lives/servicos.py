"""Ciclo de vida da transmissão. A interpretação e o envio têm fluxos próprios."""

import re
from datetime import date
from uuid import UUID

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from infra.models import Atividade, Tarefa
from loja.models import Live, Pedido

Acao = Atividade.Acao
ATIVAS = (Tarefa.Estado.AGUARDANDO, Tarefa.Estado.EXECUTANDO)
ENVIO = (
    Q(estado__in=[Pedido.Estado.ENVIANDO, Pedido.Estado.ENVIADO])
    | Q(tentativas__gt=0)
    | Q(pedido_bling__isnull=False)
    | Q(enviado_em__isnull=False)
    | ~Q(numero_bling="")
)


class Problema(Exception):
    def __init__(self, mensagem, codigo="LIVE_INVALIDA", status=400):
        super().__init__(mensagem)
        self.codigo = codigo
        self.status = status


def conferir_texto(valor, limite):
    if (
        not isinstance(valor, str)
        or len(valor) > limite
        or re.search(r"[\x00\ud800-\udfff]", valor)
    ):
        raise Problema(f"Informe um texto válido com até {limite} caracteres.")
    return valor


def titulo(valor):
    nome = " ".join(conferir_texto(valor, 100).split())
    if not nome or re.search(r"[\x01-\x1f\x7f]", nome):
        raise Problema("Informe o nome da live.")
    return nome


def data(valor):
    if isinstance(valor, str) and re.fullmatch("[0-9]{4}-[0-9]{2}-[0-9]{2}", valor):
        try:
            return date.fromisoformat(valor)
        except ValueError:
            pass
    raise Problema("Informe uma data válida para a transmissão.")


def registrar(request, live, acao):
    Atividade.objects.create(live=live, usuario=request.user, rastreio=request.rastreio, acao=acao)


def localizar(pk, bloquear=False):
    registros = (
        Live.objects.select_for_update() if bloquear else Live.objects.select_related("criador")
    )
    try:
        return registros.get(pk=pk)
    except Live.DoesNotExist:
        raise Problema("A live solicitada não foi encontrada.", "LIVE_AUSENTE", 404) from None


@transaction.atomic
def criar(request, dados):
    if set(dados) - {"titulo", "data", "chave"}:
        raise Problema("Envie somente o título e a data da live.")
    campos = {
        "titulo": titulo(dados.get("titulo")),
        "data": data(dados.get("data")),
        "criador": request.user,
    }
    if "chave" in dados:
        try:
            chave = UUID(str(dados["chave"]))
        except ValueError:
            raise Problema("Identificador de criação inválido.") from None
        live, nova = Live.objects.get_or_create(chave_criacao=chave, defaults=campos)
        if not nova:
            if (
                live.criador_id != request.user.pk
                or live.titulo != campos["titulo"]
                or live.data != campos["data"]
            ):
                raise Problema("Criação já utilizada. Confira o histórico.", "CRIACAO_EM_USO", 409)
            return live
    else:
        live = Live.objects.create(**campos)
    registrar(request, live, Acao.LIVE_CRIADA)
    return live


def permissoes(live):
    ocupada = (
        live.estado == Live.Estado.INTERPRETANDO
        or live.tarefas.filter(estado__in=ATIVAS).exists()
        or live.pedidos.filter(estado=Pedido.Estado.ENVIANDO).exists()
    )
    editavel = (
        not live.arquivada_em
        and not ocupada
        and live.estado != Live.Estado.CONCLUIDA
        and not live.pedidos.filter(ENVIO).exists()
        and not live.pedidos.filter(itens__bloqueado=True).exists()
    )
    rascunho = (
        editavel
        and live.estado == Live.Estado.RASCUNHO
        and not live.execucao
        and not live.comentarios.exists()
        and not live.pedidos.exists()
    )
    arquivavel = not ocupada and (
        bool(live.arquivada_em)
        or live.estado == Live.Estado.CONCLUIDA
        or (live.estado in (Live.Estado.RASCUNHO, Live.Estado.ERRO) and not live.pedidos.exists())
    )
    return {"editar": editavel, "rascunho": rascunho, "arquivar": arquivavel}


@transaction.atomic
def alterar(request, pk, dados):
    live = localizar(pk, True)
    if dados.get("versao") != live.atualizado_em.isoformat():
        raise Problema(
            "Esta live mudou desde que você abriu a página. Confira a versão mais recente antes de salvar.",
            "LIVE_ALTERADA",
            409,
        )
    campos = set(dados) - {"versao"}
    permitido = permissoes(live)
    if campos == {"arquivada"} and type(dados["arquivada"]) is bool:
        if not permitido["arquivar"]:
            raise Problema(
                "Finalize a operação ou a conferência antes de arquivar a live.", "LIVE_EM_USO", 409
            )
        if dados["arquivada"] == bool(live.arquivada_em):
            return live
        live.arquivada_em = timezone.now() if dados["arquivada"] else None
        campos = {"arquivada_em"}
        acao = Acao.LIVE_ARQUIVADA if live.arquivada_em else Acao.LIVE_RESTAURADA
    elif campos == {"texto"}:
        if not permitido["rascunho"]:
            raise Problema(
                "Os comentários desta live estão protegidos para consulta.",
                "RASCUNHO_BLOQUEADO",
                409,
            )
        live.texto_original = conferir_texto(dados["texto"], 150000)
        campos = {"texto_original"}
        acao = Acao.LIVE_RASCUNHO
    elif campos and campos <= {"titulo", "data"}:
        if not permitido["editar"]:
            raise Problema(
                "Os dados desta live estão protegidos para consulta.", "LIVE_BLOQUEADA", 409
            )
        if "titulo" in campos:
            live.titulo = titulo(dados["titulo"])
        if "data" in campos:
            live.data = data(dados["data"])
        acao = Acao.LIVE_EDITADA
    else:
        raise Problema("Alteração de live inválida.")
    live.save(update_fields=campos | {"atualizado_em"})
    registrar(request, live, acao)
    return live
