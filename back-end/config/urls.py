from django.conf import settings
from django.http import FileResponse, HttpResponse
from django.shortcuts import redirect
from django.urls import include, path
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from config.middleware import erro
from config.paths import FRONTEND
from infra import api
from loja.integracoes.api import callback
from loja.vendas.api import enviar

PAGES = (
    "index",
    "login",
    "cadastro",
    "aguardando-aprovacao",
    "recuperar-senha",
    "redefinir-senha",
    "clientes",
    "configuracoes",
    "conferencia",
    "lista-espera",
    "nova-live",
    "historico",
    "importar",
)


PUBLICAS = {"login", "cadastro", "recuperar-senha", "redefinir-senha"}


@never_cache
@require_safe
def pagina(request, nome="index"):
    usuario = request.user
    if not usuario.is_authenticated:
        if nome not in PUBLICAS:
            return redirect("login")
    elif nome not in {"recuperar-senha", "redefinir-senha"}:
        if not usuario.aprovado:
            if nome != "aguardando-aprovacao":
                return redirect("aguardando-aprovacao")
        elif nome in PUBLICAS or nome == "aguardando-aprovacao":
            return redirect("inicio")
    return FileResponse(
        (FRONTEND / f"{nome}.html").open("rb"), content_type="text/html; charset=utf-8"
    )


def handler500(request):
    if request.path.startswith("/api/"):
        return erro(request, 500)
    return HttpResponse("Não foi possível carregar esta página.", status=500)


urlpatterns = [
    path("", pagina, name="inicio"),
    *(path(f"{nome}.html", pagina, {"nome": nome}, name=nome) for nome in PAGES),
    path("api/v1/health", api.health, name="health"),
    path("api/v1/bootstrap", api.bootstrap, name="bootstrap"),
    path("api/v1/", include("contas.urls")),
    path("api/v1/", include("loja.integracoes.urls")),
    path("api/v1/", include("loja.clientes.urls")),
    path("api/v1/orders/<uuid:pk>/send", enviar, name="pedido-enviar"),
    path("api/v1/lives/<uuid:live_id>/send", enviar, name="live-enviar"),
    path("api/v1/", include("loja.lives.urls")),
    path("api/public/bling/callback", callback, name="bling_callback"),
]
if settings.LOCAL_DIAGNOSTICS:
    urlpatterns.extend(
        [
            path("api/v1/diagnostics", api.diagnostico, name="diagnostico"),
            path("api/v1/diagnostics/<uuid:pk>", api.consultar, name="consultar-diagnostico"),
        ]
    )
