import secrets
from datetime import timedelta
from functools import wraps

from django.conf import settings
from django.db import DatabaseError, IntegrityError
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.views.decorators.http import require_GET, require_POST

from config.middleware import erro
from contas.seguranca import exigir_acesso
from loja.models import Configuracao

from .fila import enfileirar, worker_ativo
from .models import Tarefa


def csrf_failure(request, reason=""):
    return erro(request, 403, "CSRF_INVALIDO", "Atualize a página antes de tentar novamente.")


def local(request):
    return settings.LOCAL_DIAGNOSTICS and request.META.get("REMOTE_ADDR") in {"127.0.0.1", "::1"}


@require_GET
def health(request):
    try:
        if not Configuracao.objects.filter(pk=1).exists():
            return erro(request, 503)
        ativo = worker_ativo()
    except DatabaseError:
        return erro(request, 503)
    return JsonResponse(
        {
            "data": {
                "status": "ok" if ativo else "degradado",
                "banco": "ok",
                "worker": "ativo" if ativo else "sem_sinal",
                "diagnostico_local": local(request),
            }
        }
    )


@require_GET
def bootstrap(request):
    if local(request):
        request.session.setdefault("diagnostico", secrets.token_urlsafe(24))
    return JsonResponse({"data": {"csrf": get_token(request)}})


def chave_sessao(request):
    valor = request.session.get("diagnostico")
    return (
        salted_hmac("infra.diagnostico", valor, algorithm="sha256").hexdigest() if valor else None
    )


def resposta_tarefa(tarefa, status=200):
    return JsonResponse(
        {
            "data": {
                "id": tarefa.pk,
                "estado": tarefa.estado,
                "resultado": tarefa.resultado,
                "tentativas": tarefa.tentativas,
            }
        },
        status=status,
    )


def somente_local(view):
    @wraps(view)
    def protegida(request, *args, **kwargs):
        if not local(request):
            return erro(request, 404)
        return view(request, *args, **kwargs)

    return protegida


@require_POST
@somente_local
@exigir_acesso()
def diagnostico(request):
    # Apenas a demonstração local pode disparar este teste, sem parâmetros de negócio.
    chave = chave_sessao(request)
    if not chave:
        return erro(request, 403)
    if request.body not in (b"", b"{}"):
        return erro(request, 400)
    anteriores = Tarefa.objects.filter(tipo="diagnostico", sessao_hash=chave)
    pendente = anteriores.filter(estado__in=["aguardando", "executando"]).first()
    if pendente:
        return resposta_tarefa(pendente, 202)
    if anteriores.filter(criado_em__gt=timezone.now() - timedelta(seconds=5)).exists():
        return erro(request, 429)
    try:
        tarefa = enfileirar(
            "diagnostico",
            sessao_hash=chave,
            rastreio=request.rastreio,
            usuario=request.user if request.user.is_authenticated else None,
        )
    except IntegrityError:
        pendente = anteriores.filter(estado__in=["aguardando", "executando"]).first()
        if not pendente:
            raise
        tarefa = pendente
    return resposta_tarefa(tarefa, 202)


@require_GET
@somente_local
@exigir_acesso()
def consultar(request, pk):
    chave = chave_sessao(request)
    if not chave:
        return erro(request, 403)
    tarefa = Tarefa.objects.filter(pk=pk, tipo="diagnostico", sessao_hash=chave).first()
    return resposta_tarefa(tarefa) if tarefa else erro(request, 404)
