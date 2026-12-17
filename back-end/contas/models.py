import uuid

from django.contrib.auth.base_user import BaseUserManager
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models.functions import Lower
from django.utils.crypto import salted_hmac


class GerenteUsuario(BaseUserManager):
    def create_user(self, email, password=None, **extra):
        if not email or not email.strip():
            raise ValueError("E-mail obrigatório.")
        user = self.model(email=email, **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password, **extra):
        return self.create_user(
            email,
            password,
            is_superuser=True,
            is_staff=True,
            is_active=True,
            papel=Usuario.Papel.ADMIN,
            **extra,
        )


class Usuario(AbstractUser):
    class Papel(models.TextChoices):
        PENDENTE = "pendente", "Pendente"
        ADMIN = "admin", "Administrador"
        EQUIPE = "equipe", "Equipe"
        REVOGADO = "revogado", "Revogado"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    username = None
    email = models.EmailField(unique=True)
    is_active = models.BooleanField(default=False)
    papel = models.CharField(max_length=12, choices=Papel, default=Papel.PENDENTE)
    versao_acesso = models.PositiveIntegerField(default=0, editable=False)
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []
    objects = GerenteUsuario()

    class Meta:
        constraints = [
            models.UniqueConstraint(Lower("email"), name="usuario_email_unico"),
            models.CheckConstraint(
                condition=models.Q(is_active=False) | models.Q(papel__in=["admin", "equipe"]),
                name="usuario_ativo_aprovado",
            ),
        ]

    def save(self, *args, **kwargs):
        self.email = self.email.strip().lower()
        return super().save(*args, **kwargs)

    def _get_session_auth_hash(self, secret=None):
        # Uma reaprovação nunca pode reativar cookies anteriores à revogação.
        return salted_hmac(
            "vizalis.contas.sessao",
            f"{self.password}:{self.versao_acesso}",
            secret=secret,
            algorithm="sha256",
        ).hexdigest()

    @property
    def aprovado(self):
        return self.is_active and self.papel in (self.Papel.ADMIN, self.Papel.EQUIPE)


class LimiteAcesso(models.Model):
    chave = models.CharField(primary_key=True, max_length=64)
    expira_em = models.DateTimeField(db_index=True)
    tentativas = models.PositiveIntegerField(default=0)
