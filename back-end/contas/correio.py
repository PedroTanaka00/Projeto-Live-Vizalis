from datetime import timedelta
from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.core.mail import send_mail
from django.core.mail.backends.base import BaseEmailBackend
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac

from .models import Usuario


class TokenRecuperacao(PasswordResetTokenGenerator):
    def _make_hash_value(self, user, timestamp):
        return super()._make_hash_value(user, timestamp) + ":" + str(user.versao_acesso)


tokens = TokenRecuperacao()


class CaixaLocal(BaseEmailBackend):
    """Caixa de desenvolvimento. Apenas o proprietário do projeto acessa os arquivos."""

    def send_messages(self, email_messages):
        pasta = Path(settings.EMAIL_FILE_PATH)
        pasta.mkdir(mode=0o700, parents=True, exist_ok=True)
        enviados = 0
        for msg in email_messages:
            agora = timezone.localtime()
            destino = pasta / f"{agora:%Y%m%d-%H%M%S}-{uuid4().hex}.txt"
            with destino.open("x", encoding="utf-8") as arquivo:
                arquivo.write(f"Para {', '.join(msg.to)}\n{msg.subject}\n\n{msg.body}\n")
            enviados += 1
        return enviados


def assinatura(usuario):
    valor = tokens._make_hash_value(usuario, 0)
    return salted_hmac("contas.pedido_recuperacao", valor, algorithm="sha256").hexdigest()


def enviar_link(tarefa):
    # O link é gerado no momento da entrega e não fica no banco nem no log da fila.
    if timezone.now() - tarefa.criado_em > timedelta(minutes=10):
        return {}
    u = Usuario.objects.filter(pk=tarefa.parametros["conta"]).first()
    if not u or not (u.aprovado or u.papel == Usuario.Papel.PENDENTE):
        return {}
    if not constant_time_compare(assinatura(u), tarefa.parametros["assinatura"]):
        return {}
    url = f"{settings.PUBLIC_URL}/redefinir-senha.html#uid={u.pk}&token={tokens.make_token(u)}"
    corpo = (
        "Recebemos uma solicitação para redefinir sua senha do Vizalis Live Shop.\n\n"
        f"Abra o link em até {settings.PASSWORD_RESET_TIMEOUT // 60} minutos.\n\n{url}\n\n"
        "Se você não solicitou a alteração, ignore esta mensagem."
    )
    if not send_mail(
        "Redefina sua senha do Vizalis", corpo, settings.DEFAULT_FROM_EMAIL, [u.email]
    ):
        raise RuntimeError("Falha no envio.")
    return {}
