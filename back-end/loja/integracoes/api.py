import json
from contextlib import contextmanager

from django.conf import settings
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import redirect
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from config.middleware import erro
from contas.seguranca import exigir_acesso, permitido
from infra.models import Atividade
from loja.models import ConexaoBling, Configuracao

from . import bling, gemini, leituras
from .http import Falha

Acao = Atividade.Acao
TESTES = {
    "autenticacao": Acao.BLING_AUTH,
    "clientes": Acao.BLING_CLIENTES,
    "produtos": Acao.BLING_PRODUTOS,
    "estoque": Acao.BLING_ESTOQUE,
    "situacoes": Acao.BLING_SITUACOES,
}


def resposta(valor):
    return JsonResponse({"data": valor})


def ler(request):
    if request.content_type != "application/json" or len(request.body) > 2048:
        return None
    try:
        dados = json.loads(request.body)
    except (ValueError, RecursionError):
        return None
    return dados if isinstance(dados, dict) else None


def registrar(request, acao, codigo=""):
    Atividade.objects.create(
        usuario=request.user, rastreio=request.rastreio, acao=acao, codigo=codigo
    )


def falha(request, acao, exc):
    registrar(request, acao, exc.codigo)
    return erro(request, exc.status, exc.codigo, str(exc))


def invalidar(cfg, limpar=False):
    cfg.validada = False
    cfg.modo = "teste"
    if limpar:
        cfg.testes = {}
        cfg.situacao_bling = None


@contextmanager
def alterar():
    # Usar a mesma ordem de bloqueio no OAuth, nos testes e nas alterações de modo.
    with transaction.atomic():
        cfg = Configuracao.objects.select_for_update().get(pk=1)
        c, _ = ConexaoBling.objects.select_for_update().get_or_create(configuracao=cfg)
        if c.assinatura_app and c.assinatura_app != bling.assinatura():
            bling.limpar(c)
            invalidar(cfg, True)
        yield cfg, c
        c.save()
        cfg.save(update_fields=["modo", "validada", "testes", "situacao_bling"])


def resumo(cfg, c, admin):
    conectado = bling.conectado(c)
    pronto = conectado and cfg.validada and leituras.aprovados(cfg)
    testes = cfg.testes if conectado else {}
    ia = cfg.teste_gemini
    if ia.get("assinatura") != gemini.assinatura():
        ia = {}
    return {
        "modo": cfg.modo if pronto else "teste",
        "validada": pronto,
        "envio_habilitado": bool(
            settings.BLING_ORDER_WRITES_ENABLED and pronto and cfg.modo == "automatico"
        ),
        "escrita_liberada": settings.BLING_ORDER_WRITES_ENABLED,
        "bling": {
            "configurado": bling.configurado(),
            "conectado": conectado,
            "retorno": settings.PUBLIC_URL + bling.CALLBACK
            if admin and settings.PUBLIC_URL
            else "",
            "retorno_valido": bool(
                settings.PUBLIC_URL and bling.retorno() == settings.PUBLIC_URL + bling.CALLBACK
            ),
            "testes": testes
            if admin
            else {
                chave: {"ok": valor["ok"], "hora": valor["hora"]} for chave, valor in testes.items()
            },
            "situacao": str(cfg.situacao_bling)
            if cfg.situacao_bling and conectado and admin
            else "",
        },
        "gemini": {
            "configurado": bool(settings.GEMINI_API_KEY),
            "modelo": settings.GEMINI_MODEL,
            "teste": {k: v for k, v in ia.items() if k != "assinatura"},
        },
        "ambiente_local": settings.LOCAL_DIAGNOSTICS and admin,
    }


@require_GET
@exigir_acesso()
def configuracoes(request):
    cfg = Configuracao.objects.select_related("conexaobling").get(pk=1)
    return resposta(resumo(cfg, getattr(cfg, "conexaobling", None), request.user.papel == "admin"))


@require_GET
@exigir_acesso()
def status(request):
    c = ConexaoBling.objects.filter(pk=1).first()
    return resposta({"configurado": bling.configurado(), "conectado": bling.conectado(c)})


@require_POST
@exigir_acesso(admin=True)
def iniciar(request):
    if not permitido(request, "bling.iniciar", por_ip=12):
        return erro(request, 429)
    with alterar() as (cfg, c):
        try:
            url = bling.iniciar(c, request)
        except Falha as exc:
            return falha(request, Acao.BLING_INICIO, exc)
        registrar(request, Acao.BLING_INICIO)
        return resposta({"url": url})


def voltar(resultado):
    destino = redirect("/configuracoes.html?bling=" + resultado + "#bling")
    destino["Referrer-Policy"] = "no-referrer"
    return destino


@never_cache
@require_GET
def callback(request):
    if not request.user.is_authenticated:
        return redirect("login")
    if not request.user.aprovado or request.user.papel != "admin":
        return voltar("negado")
    with alterar() as (cfg, c):
        if not bling.consumir_estado(c, request):
            return voltar("invalido")
        try:
            codigo = request.GET.get("code", "") if len(request.GET.getlist("code")) == 1 else ""
            bling.autorizar(c, "" if request.GET.get("error") else codigo)
        except Falha as exc:
            registrar(request, Acao.BLING_CONEXAO, exc.codigo)
            return voltar("negado" if exc.codigo == "NEGADO" else "falha")
        invalidar(cfg, True)
        registrar(request, Acao.BLING_CONEXAO)
        return voltar("conectado")


@require_POST
@exigir_acesso(admin=True)
def desconectar(request):
    with alterar() as (cfg, c):
        invalidar(cfg, True)
        try:
            bling.desconectar(c)
        except Falha as exc:
            registrar(request, Acao.BLING_SAIDA, exc.codigo)
            return resposta(
                {"aviso": "A conexão local foi removida. Confira a revogação no painel do Bling."}
            )
        registrar(request, Acao.BLING_SAIDA)
        return resposta({"aviso": "Bling desconectado."})


@require_POST
@exigir_acesso(admin=True)
def teste(request, etapa):
    if etapa not in TESTES:
        return erro(request, 404)
    body = ler(request)
    if body is None or set(body) - {"codigo"}:
        return erro(request, 400)
    codigo = body.get("codigo", "")
    if not isinstance(codigo, str) or len(codigo) > 80 or not codigo.isprintable():
        return erro(request, 400)
    codigo = codigo.strip()
    if etapa in ("produtos", "estoque") and not codigo:
        return erro(request, 400, "CODIGO_OBRIGATORIO", "Informe o código de uma peça do Bling.")
    if not permitido(request, "bling.teste", por_ip=100):
        return erro(request, 429)
    with alterar() as (cfg, c):
        testes = cfg.testes
        if etapa == "produtos":
            testes.pop("estoque", None)
            invalidar(cfg)
        try:
            dados = leituras.testar(
                c, etapa, codigo, testes.get("produtos", {}), usar_padrao=cfg.situacao_bling is None
            )
        except Falha as exc:
            invalidar(cfg, not bling.conectado(c))
            if bling.conectado(c):
                cfg.testes[etapa] = {
                    "ok": False,
                    "mensagem": str(exc),
                    "hora": timezone.now().isoformat(),
                }
            return falha(request, TESTES[etapa], exc)
        testes[etapa] = {"ok": True, "hora": timezone.now().isoformat(), **dados}
        if etapa == "situacoes" and str(cfg.situacao_bling) not in {
            o["id"] for o in dados["opcoes"]
        }:
            if cfg.situacao_bling:
                invalidar(cfg)
            cfg.situacao_bling = None
        cfg.validada = leituras.aprovados(cfg)
        registrar(request, TESTES[etapa])
        return resposta(resumo(cfg, c, True))


@require_POST
@exigir_acesso(admin=True)
def situacao(request):
    dados = ler(request)
    if not dados or set(dados) != {"id"} or not isinstance(dados["id"], str):
        return erro(request, 400)
    valor = dados["id"]
    with alterar() as (cfg, c):
        resultado = cfg.testes.get("situacoes", {})
        ids = {item["id"] for item in resultado.get("opcoes", [])}
        if not bling.conectado(c) or not resultado.get("ok") or (valor and valor not in ids):
            return erro(
                request, 409, "SITUACAO_INVALIDA", "Selecione uma situação retornada pelo Bling."
            )
        cfg.situacao_bling = int(valor) if valor else None
        cfg.modo = "teste"
        registrar(request, Acao.BLING_SITUACAO)
        return resposta(resumo(cfg, c, True))


@require_POST
@exigir_acesso(admin=True)
def modo(request, automatico):
    with alterar() as (cfg, c):
        if automatico and not (bling.conectado(c) and cfg.validada and leituras.aprovados(cfg)):
            invalidar(cfg)
            return erro(
                request, 409, "TESTES_PENDENTES", "Conecte o Bling e conclua as cinco verificações."
            )
        cfg.modo = "automatico" if automatico else "teste"
        registrar(request, Acao.MODO_AUTO if automatico else Acao.MODO_TESTE)
        return resposta(resumo(cfg, c, True))


@require_POST
@exigir_acesso(admin=True)
def teste_gemini(request):
    if not permitido(request, "gemini.teste", str(request.user.pk), por_conta=10):
        return erro(request, 429)
    try:
        mensagem = gemini.testar()
        resultado = {"ok": True, "mensagem": mensagem}
        retorno = resposta(resultado)
        codigo = ""
    except Falha as exc:
        codigo = exc.codigo
        resultado = {"ok": False, "mensagem": str(exc)}
        retorno = erro(request, exc.status, exc.codigo, str(exc))
    with transaction.atomic():
        Configuracao.objects.filter(pk=1).update(
            teste_gemini={
                **resultado,
                "hora": timezone.now().isoformat(),
                "assinatura": gemini.assinatura(),
            }
        )
        registrar(request, Acao.GEMINI, codigo)
    return retorno


@require_GET
@exigir_acesso()
def atividades(request):
    registros = Atividade.objects.filter(
        acao__in=[a for a in Acao.values if a.startswith(("bling.", "gemini."))]
    ).select_related("usuario")[:30]
    admin = request.user.papel == "admin"
    return resposta(
        [
            {
                "acao": a.get_acao_display(),
                "hora": a.criado_em,
                "codigo": a.codigo,
                "autor": (a.usuario.get_full_name() or a.usuario.email)
                if admin and a.usuario
                else "",
            }
            for a in registros
        ]
    )
