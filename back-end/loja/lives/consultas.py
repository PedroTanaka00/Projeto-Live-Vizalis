"""Leituras da equipe sem transferir o texto das lives para o painel."""

import re

from django.db.models import Count, F, OuterRef, Q, Subquery, Sum
from django.db.models.functions import Lower, Trim

from infra.models import Atividade, Tarefa
from loja.identidade import normalizar_nome
from loja.models import Comentario, ItemPedido, Live, Pedido

from .servicos import ATIVAS, Problema, conferir_texto, data, permissoes


def cabecalho(live):
    return {
        "id": str(live.pk),
        "titulo": live.titulo,
        "data": live.data,
        "estado": live.estado,
        "arquivada": bool(live.arquivada_em),
        "criado_em": live.criado_em,
        "versao": live.atualizado_em.isoformat(),
    }


def resumos(lives):
    if not lives:
        return []
    ids = [live.pk for live in lives]
    # Consultas independentes evitam multiplicar as quantidades pelos comentários.
    comentarios = {
        r["live_id"]: r
        for r in Comentario.objects.filter(live_id__in=ids)
        .order_by()
        .values("live_id")
        .annotate(
            total=Count("id"),
            para_revisar=Count("id", filter=Q(classificacao="ambiguo", revisado=False)),
            ambiguos=Count("id", filter=Q(classificacao="ambiguo", revisado=False, perfil="")),
        )
    }
    pendentes = {}
    contagens = {}
    for p in (
        Pedido.objects.filter(live_id__in=ids)
        .values("live_id", "estado")
        .annotate(n=Count("id"), avisos=Count("id", filter=Q(codigo_erro="SITUACAO_PENDENTE")))
    ):
        contagens.setdefault(p["live_id"], {})[p["estado"]] = p["n"]
        if p["estado"] == Pedido.Estado.ENVIADO:
            pendentes[p["live_id"]] = p["avisos"]
    atendido = Q(estado=ItemPedido.Estado.ATENDIDO)
    itens = {
        r["pedido__live_id"]: r
        for r in ItemPedido.objects.filter(pedido__live_id__in=ids)
        .order_by()
        .values("pedido__live_id")
        .annotate(
            pecas=Sum("alocada", filter=atendido, default=0),
            solicitadas=Sum("quantidade", default=0),
            clientes=Count(Lower(Trim("perfil")), distinct=True, filter=atendido & ~Q(perfil="")),
            espera=Count("id", filter=Q(posicao_espera__isnull=False)),
            faltantes=Sum(
                F("quantidade") - F("alocada"), filter=Q(posicao_espera__isnull=False), default=0
            ),
            sem_consulta=Count("id", filter=~Q(estado__in=["atendido", "parcial", "espera"])),
        )
    }
    resultado = []
    for live in lives:
        c = comentarios.get(live.id, {})
        i = itens.get(live.id, {})
        grupos = contagens.get(live.id, {})
        estados = {
            k: grupos.get(k, 0) for k in ("valido", "espera", "excecao", "enviado", "enviando")
        }
        estados["excecao"] += grupos.get("erro", 0)
        quantidade = sum(grupos.values())
        resultado.append(
            {
                **cabecalho(live),
                "comentarios": c.get("total", 0),
                "operacao": getattr(live, "operacao", None),
                "resumo": {
                    "status": estados,
                    "ambiguos": c.get("para_revisar", 0),
                    "sem_perfil": c.get("ambiguos", 0),
                    "falhas_envio": grupos.get("erro", 0),
                    "situacoes_pendentes": pendentes.get(live.id, 0),
                    "faltantes": i.get("faltantes", 0),
                    "sem_consulta": i.get("sem_consulta", 0),
                    "quantidade": quantidade,
                    "pedidos": quantidade - estados["espera"],
                    "pendencias": estados["excecao"]
                    + c.get("ambiguos", 0)
                    + pendentes.get(live.id, 0),
                    "clientes": i.get("clientes", 0),
                    "pecas": i.get("pecas", 0),
                    "solicitadas": i.get("solicitadas", 0),
                    "espera": i.get("espera", 0),
                },
            }
        )
    return resultado


def detalhe(live, *, incluir_texto=True):
    from loja.importacao.fluxo import atual

    return {
        "processamento": atual(live.pk),
        "consultando_estoque": live.tarefas.filter(
            tipo="resolver_estoque", estado__in=ATIVAS
        ).exists(),
        **resumos([live])[0],
        **(
            {"texto": live.texto_original} if incluir_texto else {"tem_texto": bool(live.tem_texto)}
        ),
        "criador": live.criador.get_full_name() or "Equipe",
        "permissoes": permissoes(live),
    }


def visao():
    operacao = Tarefa.objects.filter(live_id=OuterRef("pk"), estado__in=ATIVAS).values("tipo")[:1]
    return Live.objects.defer("texto_original").annotate(operacao=Subquery(operacao))


def resumo_live(pk):
    try:
        live = (
            visao().select_related("criador").annotate(tem_texto=~Q(texto_original="")).get(pk=pk)
        )
    except Live.DoesNotExist:
        raise Problema("A live solicitada não foi encontrada.", "LIVE_AUSENTE", 404) from None
    return detalhe(live, incluir_texto=False)


def intervalo(filtros):
    inicio = data(filtros["inicio"]) if filtros.get("inicio") else None
    fim = data(filtros["fim"]) if filtros.get("fim") else None
    if inicio and fim and inicio > fim:
        raise Problema("Confira o início e o fim do período.")
    return inicio, fim


def listar(filtros):
    registros = visao().order_by("-data", "-criado_em", "-pk")
    arquivo = filtros.get("arquivo", "ativas")
    if arquivo not in ("ativas", "arquivadas", "todas"):
        raise Problema("Filtro de arquivo inválido.")
    if arquivo != "todas":
        registros = registros.filter(arquivada_em__isnull=arquivo == "ativas")
    if estado := filtros.get("estado"):
        if estado not in Live.Estado.values:
            raise Problema("Situação inválida.")
        registros = registros.filter(estado=estado)
    inicio, fim = intervalo(filtros)
    if inicio:
        registros = registros.filter(data__gte=inicio)
    if fim:
        registros = registros.filter(data__lte=fim)
    q = normalizar_nome(conferir_texto(filtros.get("q", ""), 100))
    registros = [live for live in registros if not q or q in normalizar_nome(live.titulo)]
    return {"itens": resumos(registros), "total": len(registros)}


def registros(live, recurso, filtros):
    if recurso == "comment-count":
        return {"total": live.comentarios.count()}
    if recurso == "comments":
        consulta = live.comentarios.order_by("sequencia").values(
            "id", "sequencia", "perfil", "texto", "classificacao", "observacao", "revisado"
        )
        if tipo := filtros.get("tipo"):
            consulta = consulta.filter(classificacao=tipo)
    elif recurso == "activities":
        return atividades(live, filtros)
    elif recurso in ("orders", "items"):
        consulta = pedidos(live, recurso, filtros)
    else:
        raise Problema("Consulta inexistente.", "RECURSO_AUSENTE", 404)
    return paginar(consulta, filtros)


def pedidos(live, recurso, filtros):
    # Consultas globais seguem o mesmo período e o mesmo arquivo do painel.
    if live is None:
        if set(filtros) - {"inicio", "fim", "pagina", "estado", "espera"}:
            raise Problema("Filtro de pedidos inválido.")
        inicio, fim = intervalo(filtros)
        base = Pedido.objects.filter(live__arquivada_em__isnull=True)
        if inicio:
            base = base.filter(live__data__gte=inicio)
        if fim:
            base = base.filter(live__data__lte=fim)
    else:
        base = live.pedidos.all()
    estado = filtros.get("estado")
    if recurso == "orders":
        if filtros.get("espera"):
            raise Problema("Filtre os pedidos por situação.")
        if estado:
            if estado not in Pedido.Estado.values:
                raise Problema("Situação de pedido inválida.")
            base = base.filter(estado__in=["excecao", "erro"] if estado == "excecao" else [estado])
        return base.order_by(
            "-live__data", "-live__criado_em", "live_id", "criado_em", "id"
        ).values(
            "id",
            "grupo",
            "estado",
            "total",
            "cliente__nome",
            "excecoes",
            "numero_bling",
            "tentativas",
            "enviado_em",
            "codigo_erro",
            "live_id",
            "live__titulo",
            "live__data",
            "live__estado",
        )
    consulta = ItemPedido.objects.filter(pedido__in=base)
    if estado:
        if estado not in ItemPedido.Estado.values:
            raise Problema("Situação de item inválida.")
        consulta = consulta.filter(estado=estado)
    espera = filtros.get("espera", "0")
    if espera not in ("0", "1"):
        raise Problema("Filtro de espera inválido.")
    if espera == "1":
        consulta = consulta.filter(posicao_espera__isnull=False)
    ordem = ("primeira_sequencia", "criado_em", "id")
    if espera == "1":
        ordem = ("codigo", "variacao", "posicao_espera", *ordem)
    if live is None:
        ordem = ("-pedido__live__data", "-pedido__live__criado_em", "pedido__live_id", *ordem)
    return consulta.order_by(*ordem).values(
        "id",
        "pedido_id",
        "perfil",
        "codigo",
        "variacao",
        "quantidade",
        "alocada",
        "estado",
        "posicao_espera",
        "nome_produto",
        "primeira_sequencia",
        "possivel_duplicidade",
        "pedido__live_id",
        "pedido__live__titulo",
        "pedido__live__data",
        "pedido__cliente__nome",
    )


def atividades(live, filtros):
    # O histórico exibe ações da equipe sem conteúdo de comentários ou parâmetros da fila.
    eventos = (
        Atividade.objects.filter(live=live)
        .exclude(acao__startswith="tarefa.")
        .select_related("usuario")
    )
    pagina = paginar(eventos, filtros)
    pagina["itens"] = [
        {
            "hora": a.criado_em,
            "acao": a.get_acao_display(),
            "codigo": a.codigo,
            "autor": (a.usuario.get_full_name() or "Equipe") if a.usuario else "Sistema",
        }
        for a in pagina["itens"]
    ]
    return pagina


def paginar(consulta, filtros):
    pagina = filtros.get("pagina", "1")
    if not re.fullmatch(r"[1-9][0-9]{0,5}", pagina):
        raise Problema("Página inválida.")
    total = consulta.count()
    paginas = max(1, (total + 24) // 25)
    atual = min(paginas, int(pagina))
    return {
        "itens": list(consulta[(atual - 1) * 25 : atual * 25]),
        "pagina": atual,
        "paginas": paginas,
        "total": total,
    }
