from datetime import timedelta
from functools import wraps

from django.contrib.auth.backends import ModelBackend
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import salted_hmac

from config.middleware import erro

from .models import LimiteAcesso, Usuario


class AcessoVizalis(ModelBackend):
    def user_can_authenticate(self, user):
        # Pendentes têm apenas a sessão necessária para consultar a própria aprovação.
        return user.aprovado or user.papel == Usuario.Papel.PENDENTE


def exigir_acesso(*, admin=False, permitir_pendente=False):
    def decorar(view):
        @wraps(view)
        def protegida(request, *args, **kwargs):
            u = request.user
            if not u.is_authenticated:
                return erro(request, 401)
            if not u.aprovado and not permitir_pendente:
                return erro(request, 403, "ACESSO_PENDENTE", "Aguarde a aprovação da equipe.")
            if admin and (not u.aprovado or u.papel != Usuario.Papel.ADMIN):
                return erro(request, 403)
            return view(request, *args, **kwargs)

        return protegida

    return decorar


def chave_limite(acao, valor):
    return salted_hmac("contas." + acao, valor, algorithm="sha256").hexdigest()


@transaction.atomic
def consumir(acao, valor, limite):
    agora = timezone.now()
    chave = chave_limite(acao, valor)
    janela = timedelta(minutes=10)
    item, _ = LimiteAcesso.objects.select_for_update().get_or_create(
        chave=chave, defaults={"expira_em": agora + janela}
    )
    if item.expira_em <= agora:
        item.expira_em = agora + janela
        item.tentativas = 0
    if item.tentativas >= limite:
        return False
    item.tentativas += 1
    item.save()
    return True


def permitido(request, acao, identificador="", por_conta=8, por_ip=60):
    # O endereço vem do servidor HTTP e não de um cabeçalho arbitrário do cliente.
    ip = request.META.get("REMOTE_ADDR", "local")
    if not consumir(acao + ".rede", ip, por_ip):
        return False
    if identificador and not consumir(acao + ".conta", identificador, por_conta):
        return False
    LimiteAcesso.objects.filter(expira_em__lt=timezone.now() - timedelta(hours=1)).delete()
    return True
