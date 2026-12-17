import os

import environ

from config.paths import LOCAL

if "DJANGO_SECRET_KEY" not in os.environ:
    environ.Env.read_env(LOCAL / "desenvolvimento.env")
os.environ.pop("MIGRATION_DATABASE_URL", None)
environ.Env.read_env(LOCAL / "integracoes.env")
from .base import *  # noqa: E402,F403

DEBUG = env.bool("DJANGO_DEBUG", default=False)  # noqa: F405
LOCAL_DIAGNOSTICS = True
WHITENOISE_AUTOREFRESH = True
WHITENOISE_USE_FINDERS = True
WHITENOISE_MAX_AGE = 0
PRIMEIRO_ADMIN_LOCAL = True
PUBLIC_URL = os.environ.get("VIZALIS_PUBLIC_URL", "http://127.0.0.1:8012").rstrip("/")
if not os.environ.get("EMAIL_HOST"):
    EMAIL_BACKEND = "contas.correio.CaixaLocal"
    EMAIL_FILE_PATH = LOCAL / "emails"
    DEFAULT_FROM_EMAIL = "Vizalis <acesso@vizalis.local>"
