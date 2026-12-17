"""Bling v3. Chamar apenas com a linha da conexão bloqueada na transação corrente."""

import base64
import hashlib
import hmac
import json
import secrets
import time
import uuid
from datetime import timedelta
from urllib.parse import urlencode

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.conf import settings
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac

from . import http

CALLBACK = "/api/public/bling/callback"
HOST = "api.bling.com.br"
AUTORIZAR = "https://www.bling.com.br/Api/v3/oauth/authorize"


def retorno():
    return settings.BLING_REDIRECT_URI or settings.PUBLIC_URL + CALLBACK


def configurado():
    return bool(
        settings.PUBLIC_URL
        and settings.BLING_CLIENT_ID
        and settings.BLING_CLIENT_SECRET
        and retorno() == settings.PUBLIC_URL + CALLBACK
    )


def assinatura():
    material = json.dumps([settings.BLING_CLIENT_ID, settings.BLING_CLIENT_SECRET, retorno()])
    return salted_hmac("vizalis.bling.app", material, algorithm="sha256").hexdigest()


def conectado(c):
    return bool(
        c
        and configurado()
        and c.tokens_cifrados
        and c.expira_em
        and constant_time_compare(c.assinatura_app, assinatura())
    )


def limpar(c):
    c.tokens_cifrados = None
    c.expira_em = None
    c.assinatura_app = ""
    c.estado_oauth_hash = ""
    c.estado_expira_em = None


def prova(request, estado):
    material = json.dumps([estado, str(request.user.pk), request.session.session_key, assinatura()])
    return salted_hmac("vizalis.bling.oauth", material, algorithm="sha256").hexdigest()


def iniciar(c, request):
    if not configurado():
        raise http.Falha(
            "CONFIGURACAO",
            "Configure o aplicativo e o endereço de retorno do Bling no servidor.",
            409,
        )
    if request.build_absolute_uri(CALLBACK) != retorno():
        raise http.Falha(
            "ORIGEM", "Abra o Vizalis no mesmo endereço cadastrado para o retorno do Bling.", 409
        )
    estado = secrets.token_urlsafe(32)
    c.estado_oauth_hash = prova(request, estado)
    c.estado_expira_em = timezone.now() + timedelta(minutes=10)
    return (
        AUTORIZAR
        + "?"
        + urlencode(
            {"response_type": "code", "client_id": settings.BLING_CLIENT_ID, "state": estado}
        )
    )


def consumir_estado(c, request):
    estado = request.GET.get("state", "")
    if (
        not estado
        or len(estado) > 100
        or len(request.GET.getlist("state")) != 1
        or not c.estado_expira_em
        or c.estado_expira_em <= timezone.now()
        or not constant_time_compare(c.estado_oauth_hash, prova(request, estado))
    ):
        return False
    c.estado_oauth_hash = ""
    c.estado_expira_em = None
    return True


def _cifra():
    raiz = base64.urlsafe_b64decode(settings.FIELD_KEY)
    return AESGCM(hmac.digest(raiz, b"vizalis/bling/tokens/v1", hashlib.sha256))


def _guardar(c, dados):
    acesso = dados.get("access_token")
    refresh = dados.get("refresh_token")
    try:
        segundos = int(dados.get("expires_in", 0))
    except (TypeError, ValueError, OverflowError):
        segundos = 0
    if not (
        isinstance(acesso, str)
        and acesso
        and isinstance(refresh, str)
        and refresh
        and 0 < segundos <= 31536000
    ):
        raise http.Falha(
            "TOKEN_INVALIDO", "O Bling não forneceu uma autorização completa. Reconecte a conta."
        )
    c.assinatura_app = assinatura()
    nonce = secrets.token_bytes(12)
    texto = json.dumps({"acesso": acesso, "refresh": refresh}).encode()
    c.tokens_cifrados = nonce + _cifra().encrypt(nonce, texto, c.assinatura_app.encode())
    c.expira_em = timezone.now() + timedelta(seconds=segundos)


def _tokens(c):
    if not conectado(c):
        raise http.Falha("SEM_CONEXAO", "Conecte a conta do Bling primeiro.", 409)
    blob = bytes(c.tokens_cifrados)
    try:
        return json.loads(_cifra().decrypt(blob[:12], blob[12:], c.assinatura_app.encode()))
    except (InvalidTag, ValueError, TypeError):
        limpar(c)
        raise http.Falha(
            "CIFRA_INVALIDA", "Não foi possível abrir a autorização. Reconecte o Bling.", 409
        ) from None


def _chamar(c, metodo, caminho, cabecalhos, corpo=None):
    # A linha bloqueada no PostgreSQL compartilha o intervalo entre processos.
    for tentativa in range(3):
        if c.bloqueio_ate:
            intervalo = (c.bloqueio_ate - timezone.now()).total_seconds()
            if intervalo > 3:
                raise http.Falha(
                    "LIMITE", "O Bling pediu uma pausa. Aguarde antes de repetir.", 429
                )
            if intervalo > 0:
                time.sleep(intervalo)
        c.bloqueio_ate = timezone.now() + timedelta(milliseconds=400)
        r = http.chamar(HOST, metodo, "/Api/v3" + caminho, cabecalhos, corpo)
        if r.status != 429:
            return r
        c.bloqueio_ate = timezone.now() + timedelta(seconds=max(2**tentativa, r.aguardar))
    return r


def _oauth(c, caminho, dados):
    basic = base64.b64encode(
        f"{settings.BLING_CLIENT_ID}:{settings.BLING_CLIENT_SECRET}".encode()
    ).decode()
    return _chamar(
        c,
        "POST",
        "/oauth/" + caminho,
        {
            "Authorization": "Basic " + basic,
            "Content-Type": "application/x-www-form-urlencoded",
            "enable-jwt": "1",
        },
        urlencode(dados).encode(),
    )


def autorizar(c, codigo):
    if not codigo or len(codigo) > 2048:
        raise http.Falha("NEGADO", "A autorização não foi concluída.", 400)
    r = _oauth(c, "token", {"grant_type": "authorization_code", "code": codigo})
    _guardar(c, http.validar(r))
    c.autorizacao = uuid.uuid4()


def desconectar(c):
    try:
        if conectado(c):
            tokens = _tokens(c)
            r = _oauth(
                c, "revoke", {"token": tokens["refresh"], "token_type_hint": "refresh_token"}
            )
            http.validar(r)
    finally:
        limpar(c)


def _renovar(c):
    r = _oauth(c, "token", {"grant_type": "refresh_token", "refresh_token": _tokens(c)["refresh"]})
    if r.status in (400, 401, 403):
        limpar(c)
        raise http.Falha("AUTORIZACAO_EXPIRADA", "A autorização expirou. Reconecte o Bling.", 409)
    _guardar(c, http.validar(r))


def _requisitar(c, metodo, rota, corpo=None):
    tokens = _tokens(c)
    if c.expira_em <= timezone.now() + timedelta(seconds=60):
        _renovar(c)
        tokens = _tokens(c)
    for tentativa in range(2):
        headers = {"Authorization": "Bearer " + tokens["acesso"]}
        if metodo != "GET":
            headers["Content-Type"] = "application/json"
        r = _chamar(c, metodo, rota, headers, corpo)
        if r.status != 401:
            if metodo == "POST" and r.status in (400, 422):
                raise http.Falha("VENDA_RECUSADA", "O Bling recusou a venda.")
            return http.validar(r)
        if not tentativa:
            _renovar(c)
            tokens = _tokens(c)
    limpar(c)
    raise http.Falha("AUTORIZACAO_EXPIRADA", "Reconecte o Bling para repetir as consultas.", 409)


def consultar(c, rota, parametros=None):
    if parametros:
        rota += "?" + urlencode(parametros, doseq=True)
    dados = _requisitar(c, "GET", rota)
    if "data" not in dados:
        raise http.Falha("RESPOSTA_INVALIDA", "O Bling não retornou os dados esperados.")
    return dados["data"]


def criar_venda(c, dados):
    corpo = json.dumps(dados, allow_nan=False, separators=(",", ":")).encode()
    return _requisitar(c, "POST", "/pedidos/vendas", corpo).get("data")


def aplicar_situacao(c, pedido, situacao):
    _requisitar(c, "PATCH", f"/pedidos/vendas/{pedido}/situacoes/{situacao}")
