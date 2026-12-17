"""Coleta de arquivos estáticos na construção da imagem, sem segredos reais nem conexão."""

import os
import secrets

from cryptography.fernet import Fernet

os.environ["DJANGO_SECRET_KEY"] = secrets.token_urlsafe(64)
os.environ["VIZALIS_FIELD_KEY"] = Fernet.generate_key().decode()
os.environ["DJANGO_ALLOWED_HOSTS"] = "localhost"
os.environ["DATABASE_URL"] = "postgresql://localhost/nao_conectar"

from .base import *  # noqa: E402,F403
