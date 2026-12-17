from urllib.parse import urlsplit

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403
from .base import ALLOWED_HOSTS, DATABASES, PUBLIC_URL, env

if not ALLOWED_HOSTS or any(not h or "*" in h for h in ALLOWED_HOSTS):
    raise ImproperlyConfigured("Informe os nomes públicos da aplicação em DJANGO_ALLOWED_HOSTS.")
if DATABASES["default"]["OPTIONS"].get("sslmode") not in {"require", "verify-ca", "verify-full"}:
    raise ImproperlyConfigured("Configure sslmode na URL do PostgreSQL de produção.")
CSRF_TRUSTED_ORIGINS = env.list("DJANGO_CSRF_TRUSTED_ORIGINS", default=[])
if any(not origin.startswith("https://") or "*" in origin for origin in CSRF_TRUSTED_ORIGINS):
    raise ImproperlyConfigured("Origens CSRF precisam ser explícitas e usar HTTPS.")
SECURE_SSL_REDIRECT = True
if PUBLIC_URL:
    origem = urlsplit(PUBLIC_URL)
    if (
        origem.scheme != "https"
        or origem.hostname not in ALLOWED_HOSTS
        or origem.username
        or origem.path
        or origem.query
        or origem.fragment
    ):
        raise ImproperlyConfigured("Configure VIZALIS_PUBLIC_URL com a origem HTTPS do sistema.")
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = env.int("DJANGO_HSTS_SECONDS", default=3600)
SECURE_HSTS_INCLUDE_SUBDOMAINS = env.bool("DJANGO_HSTS_SUBDOMAINS", default=False)
SECURE_HSTS_PRELOAD = env.bool("DJANGO_HSTS_PRELOAD", default=False)
