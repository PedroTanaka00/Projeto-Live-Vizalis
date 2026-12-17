import hashlib
import re
from uuid import UUID

from django.db.models import Max

from infra.models import Atividade
from loja.clientes.servicos import Invalido, instagram
from loja.lives.servicos import ATIVAS, Problema, conferir_texto, localizar, registrar
from loja.models import ItemPedido, Live, Pedido

from . import alocacao, catalogo, fluxo

Acao = Atividade.Acao


def iniciar(pk, dados, *campos):
    if set(dados) - {"versao", *campos}:
        raise Problema("Envie apenas os campos editáveis desta operação.")
    live = localizar(pk, True)
    if live.estado != Live.Estado.CONFERENCIA or live.arquivada_em:
        raise Problema("A live não está aberta para conferência.", "LIVE_PROTEGIDA", 409)
    if (
        live.tarefas.filter(estado__in=ATIVAS).exists()
        or live.pedidos.filter(estado=Pedido.Estado.ENVIANDO).exists()
    ):
        raise Problema("Aguarde a operação em andamento.", "LIVE_EM_USO", 409)
    if dados.get("versao") != live.atualizado_em.isoformat():
        raise Problema("A live mudou. Atualize a página antes de continuar.", "LIVE_ALTERADA", 409)
    return live


def concluir(request, live, acao):
    registrar(request, live, acao)
    return fluxo.atualizar(request, live)


def conferir(pedido):
    if pedido and alocacao.protegido(pedido, pedido.itens.all()):
        raise Problema("Este pedido está protegido contra alterações.", "PEDIDO_PROTEGIDO", 409)


def buscar(live, pk):
    item = ItemPedido.objects.filter(pedido__live=live, pk=pk).first()
    if not item:
        raise Problema("Item não encontrado nesta live.", "ITEM_AUSENTE", 404)
    pedido = live.pedidos.select_for_update().get(pk=item.pedido_id)
    conferir(pedido)
    return item


def origem(live, identificador):
    try:
        pk = UUID(str(identificador))
    except ValueError:
        raise Problema("Informe o comentário de origem.") from None
    c = live.comentarios.filter(pk=pk, classificacao="ambiguo", revisado=False).first()
    if not c:
        raise Problema(
            "Comentário não encontrado entre as pendências desta live.", "COMENTARIO_AUSENTE", 404
        )
    if c.perfil:
        conferir(live.pedidos.select_for_update().filter(grupo="h:" + c.perfil).first())
    return c


def campos(item, dados):
    codigo = catalogo.codigo(conferir_texto(dados.get("codigo", item.codigo), 80))
    opcao = conferir_texto(dados.get("variacao", item.variacao), 100).strip()
    quantidade = dados.get("quantidade", item.quantidade)
    if not codigo or len(codigo) > 80 or re.search(r"[\x00-\x1f\x7f]", codigo + opcao):
        raise Problema("Informe um código de produto e uma variação válidos.")
    if type(quantidade) is not int or not 1 <= quantidade <= 99:
        raise Problema("A quantidade deve ser um número inteiro de 1 a 99.")
    mudou = not item._state.adding and (item.codigo, item.variacao) != (codigo, opcao)
    if item._state.adding or mudou:
        outros = item.pedido.itens.exclude(pk=item.pk).filter(codigo__iexact=codigo)
        item.possivel_duplicidade = any(
            catalogo.forma(i.variacao) == catalogo.forma(opcao) for i in outros
        )
        item.duplicidade_revisada = False
    item.codigo = codigo
    item.variacao = opcao
    item.quantidade = quantidade
    item.manual = True
    item.alocada = 0
    item.save()


def adicionar(live, dados):
    try:
        perfil = instagram(conferir_texto(dados.get("perfil"), 31))
    except Invalido as exc:
        raise Problema(str(exc)) from None
    c = origem(live, dados["comentario"]) if "comentario" in dados else None
    if c and c.perfil and c.perfil != perfil:
        raise Problema("O perfil deve ser o mesmo do comentário.")
    if c:
        seq = c.sequencia
    else:
        ultima = live.comentarios.aggregate(n=Max("sequencia"))["n"] or 0
        manual = (
            ItemPedido.objects.filter(pedido__live=live).aggregate(n=Max("primeira_sequencia"))["n"]
            or 0
        )
        seq = max(ultima, manual) + 1
    chave = hashlib.sha256(perfil.encode()).hexdigest()
    pedido, _ = Pedido.objects.select_for_update().get_or_create(
        live=live, grupo="h:" + perfil, defaults={"chave_idempotencia": f"{live.pk}:{chave}"}
    )
    conferir(pedido)
    item = ItemPedido(pedido=pedido, perfil=perfil, primeira_sequencia=seq)
    campos(item, dados)
    if c:
        item.origens.add(c)
    return item
