"""Cadastro compartilhado. Nenhuma alteração de vínculo escreve no Bling."""

import re
from uuid import UUID

from django.db import transaction
from django.db.models import Exists, OuterRef, Q, Value
from django.db.models.functions import Lower, Replace, Trim

from infra.models import Atividade
from infra.segredos import cifrar, decifrar
from loja.identidade import documento, indice_documento, mascarar, normalizar_nome
from loja.models import Cliente, ItemPedido, Live, Pedido, PerfilInstagram

Acao = Atividade.Acao
POR_PAGINA = 20


class Invalido(Exception):
    def __init__(self, mensagem, codigo="DADOS_INVALIDOS", status=400, vinculo=None):
        super().__init__(mensagem)
        self.codigo, self.status, self.vinculo = codigo, status, vinculo


def texto(valor, minimo=1):
    if isinstance(valor, str) and "\0" not in valor and not re.search(r"[\ud800-\udfff]", valor):
        valor = " ".join(valor.split())
        if minimo <= len(valor) <= 160 and (not valor or normalizar_nome(valor)):
            return valor
    raise Invalido("Revise o texto informado. Use até 160 caracteres.")


def instagram(valor):
    perfil = texto(valor).removeprefix("@").lower()
    if (
        not re.fullmatch(r"[a-z0-9_.]{1,30}", perfil)
        or perfil.startswith(".")
        or perfil.endswith(".")
        or ".." in perfil
    ):
        raise Invalido(
            "Informe um perfil válido do Instagram com até 30 caracteres.", "PERFIL_INVALIDO"
        )
    return perfil


def identificar(valor):
    try:
        return UUID(str(valor))
    except ValueError:
        raise Invalido("Identificador inválido.") from None


def pagina(valor):
    if not re.fullmatch("[1-9][0-9]{0,5}", str(valor)):
        raise Invalido("Página inválida.")
    return int(valor)


def registrar(request, acao, cliente):
    Atividade.objects.create(
        usuario=request.user, rastreio=request.rastreio, acao=acao, cliente_referencia=cliente.pk
    )


def resumir(c):
    return {"id": str(c.pk), "nome": c.nome, "contato": str(c.contato_bling or "")}


def apresentar(c, detalhes=False):
    perfis = sorted(c.perfis.all(), key=lambda p: p.perfil)
    registro = {
        **resumir(c),
        "perfis": [p.perfil for p in perfis],
        "documento": mascarar(decifrar(c.documento_cifrado)) if c.documento_cifrado else "",
        "versao": c.atualizado_em.isoformat(),
    }
    if detalhes:
        registro["vinculos"] = {p.perfil: str(p.pk) for p in perfis}
        registro["excluivel"] = not perfis and not c.pedidos.exists()
    return registro


def localizar(pk, bloquear=False):
    clientes = Cliente.objects.select_for_update() if bloquear else Cliente.objects.all()
    try:
        return clientes.get(pk=identificar(pk))
    except Cliente.DoesNotExist:
        raise Invalido("Cadastro não encontrado.", "CLIENTE_AUSENTE", 404) from None


def conferir_versao(c, dados):
    if dados.get("versao") != c.atualizado_em.isoformat():
        raise Invalido("O cadastro mudou. Abra os detalhes novamente.", "CADASTRO_ALTERADO", 409)


def itens_abertos():
    bloqueio = ItemPedido.objects.filter(pedido_id=OuterRef("pedido_id"), bloqueado=True)
    return (
        ItemPedido.objects.filter(
            pedido__live__arquivada_em__isnull=True,
            pedido__estado__in=[Pedido.Estado.EXCECAO, Pedido.Estado.VALIDO, Pedido.Estado.ESPERA],
            pedido__pedido_bling__isnull=True,
            pedido__enviado_em__isnull=True,
            pedido__numero_bling="",
        )
        .exclude(pedido__live__estado__in=[Live.Estado.CONCLUIDA, Live.Estado.INTERPRETANDO])
        .filter(~Exists(bloqueio))
        .annotate(handle=Lower(Replace(Trim("perfil"), Value("@"), Value(""))))
    )


def listar(dados):
    q = texto(dados.get("q", ""), 0)
    aba = dados.get("aba", "todas")
    if aba not in ("todas", "pendentes"):
        raise Invalido("Lista inválida.")
    clientes = Cliente.objects.all()
    pendentes = (
        itens_abertos()
        .filter(handle__regex=r"^[a-z0-9_.]{1,30}$")
        .exclude(handle__in=PerfilInstagram.objects.values("perfil"))
        .order_by("handle", "-pedido__live__data", "-pedido__live__criado_em")
        .distinct("handle")
    )
    totais = {"cadastradas": clientes.count(), "pendentes": pendentes.count()}
    termo = normalizar_nome(q).removeprefix("@")
    if aba == "pendentes":
        consulta = pendentes.filter(handle__contains=termo).values("handle", "pedido__live__titulo")
    else:
        if termo:
            filtro = Q(perfis__perfil__contains=termo)
            if not q.startswith("@"):
                filtro |= Q(nome_busca__contains=termo)
                if doc := documento(q):
                    filtro |= Q(documento_indice=indice_documento(doc))
            clientes = clientes.filter(filtro).distinct()
        consulta = clientes.order_by("nome_busca", "id").prefetch_related("perfis")
    total = consulta.count()
    paginas = max(1, (total + POR_PAGINA - 1) // POR_PAGINA)
    atual = min(pagina(dados.get("pagina", 1)), paginas)
    linhas = consulta[(atual - 1) * POR_PAGINA : atual * POR_PAGINA]
    itens = (
        [{"perfil": r["handle"], "live": r["pedido__live__titulo"]} for r in linhas]
        if aba == "pendentes"
        else [apresentar(c) for c in linhas]
    )
    return {**totais, "total": total, "pagina": atual, "paginas": paginas, "itens": itens}


def resolver(perfis):
    if not isinstance(perfis, list) or len(perfis) > 50:
        raise Invalido("Consulte até 50 perfis por vez.")
    perfis = {instagram(p) for p in perfis}
    vinculos = PerfilInstagram.objects.filter(perfil__in=perfis).select_related("cliente")
    return {v.perfil: resumir(v.cliente) for v in vinculos}


def atualizar_pedidos(perfis, cliente):
    """Reavalia a identificação, sem reconstruir pedidos, itens manuais ou reservas."""
    if not perfis:
        return
    ids = itens_abertos().filter(handle__in=perfis).order_by().values("pedido_id")
    pedidos = (
        Pedido.objects.select_for_update(of=("self",))
        .select_related("live")
        .filter(pk__in=ids)
        .order_by("pk")
        .prefetch_related("itens")
    )
    for pedido in pedidos:
        itens = list(pedido.itens.all())
        if not itens or any(
            i.bloqueado or i.perfil.strip().removeprefix("@").lower() not in perfis for i in itens
        ):
            continue
        if (
            pedido.estado not in (Pedido.Estado.VALIDO, Pedido.Estado.EXCECAO, Pedido.Estado.ESPERA)
            or pedido.pedido_bling
            or pedido.enviado_em
            or pedido.criacao_incerta
            or pedido.numero_bling
        ):
            continue
        pedido.cliente = cliente
        outras = [
            e for e in pedido.excecoes if e not in ("cliente_nao_identificada", "cliente_sem_bling")
        ]
        if not cliente:
            outras.append("cliente_nao_identificada")
        elif not cliente.contato_bling:
            outras.append("cliente_sem_bling")
        pedido.excecoes = outras
        if pedido.live.estoque_verificado_em:
            from loja.conferencia.alocacao import classificar

            classificar(pedido, itens, cliente, "comentario_ambiguo" in outras)
        elif pedido.estado != Pedido.Estado.ESPERA:
            pronto = all(
                i.estado == ItemPedido.Estado.ATENDIDO
                and i.alocada == i.quantidade
                and i.produto_bling
                and i.preco is not None
                and (not i.possivel_duplicidade or i.duplicidade_revisada)
                for i in itens
            )
            pedido.estado = Pedido.Estado.VALIDO if pronto and not outras else Pedido.Estado.EXCECAO
        pedido.save(update_fields=["cliente", "estado", "excecoes", "atualizado_em"])


def aplicar_contato(c, contato):
    c.nome = contato["nome"]
    c.contato_bling = int(contato["contato"])
    doc = contato["documento"]
    c.documento_cifrado = cifrar(doc) if doc else None
    c.documento_indice = indice_documento(doc)


@transaction.atomic
def cadastrar(request, dados, contato=None):
    if "cliente" in dados:
        return localizar(dados["cliente"], True)
    if contato:
        existente = (
            Cliente.objects.select_for_update()
            .filter(contato_bling=int(contato["contato"]))
            .first()
        )
        if existente:
            return existente
        c = Cliente()
        aplicar_contato(c, contato)
    else:
        c = Cliente(nome=texto(dados.get("nome")))
    c.save()
    registrar(request, Acao.CLIENTE_NOVA, c)
    return c


@transaction.atomic
def editar(request, pk, dados, contato=None):
    c = localizar(pk, True)
    conferir_versao(c, dados)
    if contato:
        if c.contato_bling or Cliente.objects.filter(contato_bling=contato["contato"]).exists():
            raise Invalido(
                "Contato já cadastrado. Vincule o perfil ao cadastro existente.",
                "CONTATO_EM_USO",
                409,
            )
        aplicar_contato(c, contato)
        perfis = c.perfis.select_for_update().order_by("pk").values_list("perfil", flat=True)
        atualizar_pedidos(set(perfis), c)
    else:
        c.nome = texto(dados.get("nome"))
    c.save()
    registrar(request, Acao.CONTATO_BLING if contato else Acao.CLIENTE_EDITADA, c)
    return c


@transaction.atomic
def excluir(request, pk, dados):
    c = localizar(pk, True)
    conferir_versao(c, dados)
    if c.perfis.exists() or c.pedidos.exists():
        raise Invalido(
            "Cadastros com perfis ou pedidos vinculados devem ser preservados.",
            "CLIENTE_EM_USO",
            409,
        )
    registrar(request, Acao.CLIENTE_EXCLUIDA, c)
    c.delete()


@transaction.atomic
def vincular(request, perfil, dados, contato=None):
    c = cadastrar(request, dados, contato)
    atual = PerfilInstagram.objects.select_for_update().filter(perfil=perfil).first()
    if atual and atual.cliente_id == c.id:
        return c
    if atual and "anterior" not in dados:
        raise Invalido(
            "Confirme a transferência do perfil.",
            "CONFIRMAR_TRANSFERENCIA",
            409,
            {"id": str(atual.pk), "nome": atual.cliente.nome},
        )
    if "anterior" in dados and (not atual or str(atual.pk) != dados["anterior"]):
        raise Invalido(
            "O vínculo mudou. Confira o cadastro e tente outra vez.", "VINCULO_ALTERADO", 409
        )
    if atual:
        atual.delete()
    PerfilInstagram.objects.create(perfil=perfil, cliente=c)
    atualizar_pedidos({perfil}, c)
    registrar(request, Acao.PERFIL_TRANSFERIDO if atual else Acao.PERFIL_VINCULADO, c)
    return c


@transaction.atomic
def desvincular(request, perfil, identificador):
    atual = PerfilInstagram.objects.select_for_update().filter(perfil=perfil).first()
    if not atual or str(atual.pk) != identificador:
        raise Invalido("O vínculo mudou. Atualize a página.", "VINCULO_ALTERADO", 409)
    registrar(request, Acao.PERFIL_REMOVIDO, atual.cliente)
    atual.delete()
    atualizar_pedidos({perfil}, None)
