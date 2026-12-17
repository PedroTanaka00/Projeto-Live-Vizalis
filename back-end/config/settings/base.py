import environ
from cryptography.fernet import Fernet
from django.core.exceptions import ImproperlyConfigured

from config.paths import BACKEND, FRONTEND

env = environ.Env()
DEBUG = False
LOCAL_DIAGNOSTICS = False
SECRET_KEY = env("DJANGO_SECRET_KEY")
FIELD_KEY = env("VIZALIS_FIELD_KEY")
if len(SECRET_KEY) < 50 or len(set(SECRET_KEY)) < 5 or SECRET_KEY.startswith("django-insecure-"):
    raise ImproperlyConfigured("Configure DJANGO_SECRET_KEY com uma chave aleatória forte.")
try:
    Fernet(FIELD_KEY)
except (ValueError, TypeError):
    raise ImproperlyConfigured("VIZALIS_FIELD_KEY deve ser uma chave Fernet válida.") from None

ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS")
DATABASES = {"default": env.db("DATABASE_URL")}
db = DATABASES["default"]
if db["ENGINE"] != "django.db.backends.postgresql" or not db["NAME"]:
    raise ImproperlyConfigured("DATABASE_URL precisa apontar para um banco PostgreSQL.")
db["CONN_MAX_AGE"] = env.int("DB_CONN_MAX_AGE", default=0)
db["CONN_HEALTH_CHECKS"] = True
db.setdefault("OPTIONS", {}).update(connect_timeout=5)
db["DISABLE_SERVER_SIDE_CURSORS"] = True

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.staticfiles",
    "contas",
    "loja",
    "infra",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "config.middleware.RequestContext",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
AUTH_USER_MODEL = "contas.Usuario"
AUTHENTICATION_BACKENDS = ["contas.seguranca.AcessoVizalis"]
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
SESSION_COOKIE_AGE = 12 * 60 * 60
PASSWORD_RESET_TIMEOUT = 30 * 60
PRIMEIRO_ADMIN_LOCAL = False
PUBLIC_URL = env("VIZALIS_PUBLIC_URL", default="").rstrip("/")
EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
EMAIL_HOST = env("EMAIL_HOST", default="")
EMAIL_PORT = env.int("EMAIL_PORT", default=587)
EMAIL_HOST_USER = env("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", default="")
EMAIL_USE_SSL = env.bool("EMAIL_USE_SSL", default=False)
EMAIL_USE_TLS = not EMAIL_USE_SSL
EMAIL_TIMEOUT = 12
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="")
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation." + name}
    for name in (
        "UserAttributeSimilarityValidator",
        "MinimumLengthValidator",
        "CommonPasswordValidator",
        "NumericPasswordValidator",
    )
]
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
LANGUAGE_CODE = "pt-br"
TIME_ZONE = "America/Sao_Paulo"
USE_TZ = True
USE_I18N = True
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [FRONTEND],
        "APP_DIRS": False,
        "OPTIONS": {"context_processors": []},
    }
]

# Publicar exclusivamente as três pastas de recursos. Os HTMLs passam pela lista de rotas.
STATIC_URL = "/static/"
# Os HTMLs existentes também funcionam abertos diretamente, com URLs relativas.
WHITENOISE_STATIC_PREFIX = "/"
MEDIA_URL = "/media/"
STATICFILES_FINDERS = ["config.finders.FrontendFinder"]
STATIC_ROOT = BACKEND / "staticfiles"
STATICFILES_DIRS = [(name, FRONTEND / name) for name in ("css", "js", "assets")]
WHITENOISE_AUTOREFRESH = False
WHITENOISE_ALLOW_ALL_ORIGINS = False
WHITENOISE_USE_FINDERS = False
WHITENOISE_MAX_AGE = 60
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}

SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_NAME = "vizalis_session"
CSRF_COOKIE_NAME = "vizalis_csrf"
CSRF_COOKIE_HTTPONLY = True
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_FAILURE_VIEW = "infra.api.csrf_failure"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
DATA_UPLOAD_MAX_MEMORY_SIZE = 2_621_440
BLING_ORDER_WRITES_ENABLED = (
    env("BLING_ORDER_WRITES_ENABLED", default="false").strip().lower() == "true"
)
BLING_CLIENT_ID = env("BLING_CLIENT_ID", default="").strip()
BLING_CLIENT_SECRET = env("BLING_CLIENT_SECRET", default="").strip()
BLING_REDIRECT_URI = env("BLING_REDIRECT_URI", default="").strip()
GEMINI_API_KEY = env("GEMINI_API_KEY", default="").strip()
GEMINI_MODEL = env("GEMINI_MODEL", default="gemini-3.1-flash-lite").strip()

# Não enviar tracebacks, parâmetros de requisições ou respostas de provedores ao console.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"safe": {"format": "{asctime} {levelname} {name} {message}", "style": "{"}},
    "handlers": {
        "discard": {"class": "logging.NullHandler"},
        "console": {"class": "logging.StreamHandler", "formatter": "safe"},
    },
    "loggers": {
        "vizalis": {"handlers": ["console"], "level": "INFO", "propagate": False},
        "django.request": {"handlers": ["discard"], "propagate": False},
        "django.security": {"handlers": ["discard"], "propagate": False},
        "django.server": {"handlers": ["discard"], "propagate": False},
    },
}
