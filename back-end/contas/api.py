import json

from django.conf import settings
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.utils.crypto import constant_time_compare
from django.views.decorators.http import require_GET, require_POST

from config.middleware import erro
from infra.fila import enfileirar
from infra.models import Atividade
from loja.models import Configuracao

from . import formularios as forms
from .correio import assinatura, tokens
from .models import LimiteAcesso, Usuario
from .seguranca import chave_limite, exigir_acesso, permitido


def resposta(dados, status=200):
    return JsonResponse({"data": dados}, status=status)


def perfil(u):
    return {
        "id": u.pk,
        "nome": u.get_full_name() or u.email,
        "email": u.email,
        "papel": u.papel,
        "aprovado": u.aprovado,
    }


def registrar(request, acao, usuario=None, alvo=None):
    Atividade.objects.create(
        acao=acao,
        usuario=usuario,
        conta_afetada=alvo.pk if alvo else None,
        rastreio=request.rastreio,
    )


def ler(request, formulario):
    if request.content_type != "application/json" or len(request.body) > 8192:
        return None
    try:
        dados = json.loads(request.body)
    except (ValueError, RecursionError):
        return None
    if not isinstance(dados, dict) or dados.keys() - formulario.base_fields.keys():
        return None
    for valor in dados.values():
        if not isinstance(valor, str) or "\x00" in valor:
            return None
        try:
            valor.encode("utf8")
        except UnicodeEncodeError:
            return None
    return formulario(dados)


def invalido(request, form):
    if form is None:
        return erro(request, 400)
    campo = next(iter(form.errors))
    return erro(request, 400, "CAMPO_INVALIDO", str(form.errors[campo][0]))


def primeiro_local(request):
    return settings.PRIMEIRO_ADMIN_LOCAL and request.META.get("REMOTE_ADDR") in {"127.0.0.1", "::1"}


@require_GET
def cadastro_inicial(request):
    return resposta({"primeiro": primeiro_local(request) and not Usuario.objects.exists()})


@require_POST
def cadastro(request):
    if request.user.is_authenticated:
        return erro(request, 409, "SESSAO_ATIVA", "Saia da conta atual para fazer um cadastro.")
    if not permitido(request, "cadastro", por_ip=15):
        return erro(request, 429)
    form = ler(request, forms.Cadastro)
    if form is None or not form.is_valid():
        return invalido(request, form)
    dados = form.cleaned_data
    u = Usuario(email=dados["email"], first_name=dados["nome"])
    if not form.senha_valida(u):
        return invalido(request, form)
    u.set_password(dados["senha"])
    try:
        with transaction.atomic():
            # Serializa o primeiro cadastro antes de consultar se já há usuários.
            if primeiro_local(request):
                Configuracao.objects.select_for_update().get(pk=1)
                if not Usuario.objects.exists():
                    u.papel = Usuario.Papel.ADMIN
                    u.is_active = True
            u.save(force_insert=True)
            registrar(request, Atividade.Acao.CADASTRO, u)
            login(request, u)
    except IntegrityError:
        if Usuario.objects.filter(email=u.email).exists():
            return erro(
                request,
                409,
                "EMAIL_EM_USO",
                "Este e-mail já está cadastrado. Entre ou recupere sua senha.",
            )
        raise
    return resposta(perfil(u), 201)


@require_POST
def entrar(request):
    form = ler(request, forms.Entrar)
    if form is None or not form.is_valid():
        return invalido(request, form)
    email = form.cleaned_data["email"]
    if not permitido(request, "login", email):
        return erro(request, 429)
    u = authenticate(request, email=email, password=form.cleaned_data["senha"])
    if not u:
        return erro(
            request, 401, "CREDENCIAIS_INVALIDAS", "E-mail ou senha inválidos ou acesso revogado."
        )
    LimiteAcesso.objects.filter(pk=chave_limite("login.conta", email)).delete()
    login(request, u)
    registrar(request, Atividade.Acao.LOGIN, u)
    return resposta(perfil(u))


@require_GET
@exigir_acesso(permitir_pendente=True)
def eu(request):
    return resposta(perfil(request.user))


@require_POST
def sair(request):
    if request.user.is_authenticated:
        registrar(request, Atividade.Acao.LOGOUT, request.user)
    logout(request)
    return resposta({"saiu": True})


@require_GET
@exigir_acesso(admin=True)
def equipe(request):
    contas = Usuario.objects.order_by("date_joined", "pk")
    return resposta([perfil(u) for u in contas])


@require_POST
@exigir_acesso(admin=True)
@transaction.atomic
def acesso(request, pk):
    if request.content_type != "application/json" or len(request.body) > 1024:
        return erro(request, 400)
    try:
        dados = json.loads(request.body)
    except (ValueError, RecursionError):
        return erro(request, 400)
    if not isinstance(dados, dict) or set(dados) != {"ativo"} or type(dados["ativo"]) is not bool:
        return erro(request, 400)
    alvo = Usuario.objects.select_for_update().filter(pk=pk).first()
    if not alvo:
        return erro(request, 404)
    if alvo.pk == request.user.pk or alvo.papel == Usuario.Papel.ADMIN:
        return erro(request, 403, "ADMIN_PROTEGIDO", "O acesso de administradores é protegido.")
    conceder = dados["ativo"]
    if conceder == alvo.aprovado:
        return erro(request, 409)
    alvo.papel = Usuario.Papel.EQUIPE if conceder else Usuario.Papel.REVOGADO
    alvo.is_active = conceder
    if not conceder:
        alvo.versao_acesso += 1
    alvo.save(update_fields=["papel", "is_active", "versao_acesso"])
    registrar(
        request,
        Atividade.Acao.APROVACAO if conceder else Atividade.Acao.REVOGACAO,
        request.user,
        alvo,
    )
    return resposta(perfil(alvo))


@require_GET
@exigir_acesso(admin=True)
def atividades(request):
    itens = Atividade.objects.filter(acao__startswith="conta.").select_related("usuario")[:30]
    alvos = Usuario.objects.in_bulk([a.conta_afetada for a in itens if a.conta_afetada])

    def nome(u):
        return (u.get_full_name() or u.email) if u else ""

    return resposta(
        [
            {
                "acao": a.get_acao_display(),
                "hora": a.criado_em,
                "autor": nome(a.usuario),
                "alvo": nome(alvos.get(a.conta_afetada)),
            }
            for a in itens
        ]
    )


@require_POST
def recuperar(request):
    form = ler(request, forms.Email)
    if form is None or not form.is_valid():
        return invalido(request, form)
    email = form.cleaned_data["email"]
    if not permitido(request, "recuperacao", email, por_conta=3, por_ip=30):
        return erro(request, 429)
    smtp = settings.EMAIL_BACKEND == "django.core.mail.backends.smtp.EmailBackend"
    if not settings.PUBLIC_URL or (
        smtp and not (settings.EMAIL_HOST and settings.DEFAULT_FROM_EMAIL)
    ):
        return erro(
            request, 503, "EMAIL_INDISPONIVEL", "O envio de e-mails ainda não está configurado."
        )
    u = Usuario.objects.filter(email=email).first()
    if u and (u.aprovado or u.papel == Usuario.Papel.PENDENTE) and u.has_usable_password():
        with transaction.atomic():
            enfileirar(
                "recuperar_senha",
                parametros={"conta": str(u.pk), "assinatura": assinatura(u)},
                rastreio=request.rastreio,
            )
            registrar(request, Atividade.Acao.RECUPERACAO, alvo=u)
    return resposta({"local": settings.EMAIL_BACKEND == "contas.correio.CaixaLocal"}, 202)


def link_invalido(request):
    return erro(
        request, 400, "LINK_INVALIDO", "Este link expirou ou já foi usado. Solicite um novo link."
    )


@require_POST
def redefinir(request):
    if not permitido(request, "redefinicao", por_ip=30):
        return erro(request, 429)
    form = ler(request, forms.Redefinir)
    if form is None:
        return link_invalido(request)
    if not form.is_valid():
        return (
            link_invalido(request)
            if "uid" in form.errors or "token" in form.errors
            else invalido(request, form)
        )
    dados = form.cleaned_data
    with transaction.atomic():
        u = Usuario.objects.select_for_update().filter(pk=dados["uid"]).first()
        if (
            not u
            or not (u.aprovado or u.papel == Usuario.Papel.PENDENTE)
            or not tokens.check_token(u, dados["token"])
        ):
            return link_invalido(request)
        if not form.senha_valida(u):
            return invalido(request, form)
        u.set_password(dados["senha"])
        u.save(update_fields=["password"])
        LimiteAcesso.objects.filter(pk=chave_limite("login.conta", u.email)).delete()
        registrar(request, Atividade.Acao.REDEFINICAO, u)
    if request.user.is_authenticated:
        logout(request)
    return resposta({"alterada": True})


@require_POST
@exigir_acesso()
def alterar_senha(request):
    if not permitido(request, "alterar", str(request.user.pk)):
        return erro(request, 429)
    form = ler(request, forms.Alterar)
    if form is None or not form.is_valid():
        return invalido(request, form)
    with transaction.atomic():
        u = Usuario.objects.select_for_update().get(pk=request.user.pk)
        dados = form.cleaned_data
        if not u.aprovado or not u.check_password(dados["atual"]):
            return erro(request, 400, "SENHA_ATUAL", "Confira a senha atual.")
        if constant_time_compare(dados["senha"], dados["atual"]):
            return erro(request, 400, "SENHA_IGUAL", "Escolha uma senha diferente da atual.")
        if not form.senha_valida(u):
            return invalido(request, form)
        u.set_password(dados["senha"])
        u.save(update_fields=["password"])
        registrar(request, Atividade.Acao.ALTERACAO, u)
    update_session_auth_hash(request, u)
    return resposta({"alterada": True})
