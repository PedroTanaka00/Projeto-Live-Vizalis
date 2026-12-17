"""Cifra explícita para valores sigilosos que precisam ser recuperados pelo servidor."""

from cryptography.fernet import Fernet
from django.conf import settings


def cifrar(valor: str) -> bytes:
    return Fernet(settings.FIELD_KEY).encrypt(valor.encode("utf-8"))


def decifrar(valor: bytes) -> str:
    return Fernet(settings.FIELD_KEY).decrypt(bytes(valor)).decode("utf-8")
