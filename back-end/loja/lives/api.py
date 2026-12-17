import json
from functools import wraps

from django.core.exceptions import RequestDataTooBig
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods

from config.middleware import erro
from contas.seguranca import exigir_acesso
from loja.importacao import fluxo

from . import consultas, painel, servicos


def ler(request):
    try:
        if request.content_type == "application/json":
            if len(request.body) > 1_850_000:
                raise RequestDataTooBig
            dados = json.loads(request.body.decode("utf8"))
            if isinstance(dados, dict):
                return dados
    except (ValueError, RecursionError):
        pass
    raise servicos.Problema("Envie os dados da live em JSON.")


def endpoint(*metodos):
    def decorar(view):
        @exigir_acesso()
        @require_http_methods(metodos)
        @wraps(view)
        def executar(request, **kwargs):
            try:
                return JsonResponse({"data": view(request, **kwargs)})
            except servicos.Problema as exc:
                return erro(request, exc.status, exc.codigo, str(exc))
            except RequestDataTooBig:
                return erro(request, 413)

        return executar

    return decorar


@endpoint("GET", "POST")
def lives(request):
    if request.method == "POST":
        return consultas.cabecalho(servicos.criar(request, ler(request)))
    return consultas.listar(request.GET)


@endpoint("GET", "PATCH")
def live(request, pk):
    if request.method == "PATCH":
        return consultas.cabecalho(servicos.alterar(request, pk, ler(request)))
    return consultas.detalhe(servicos.localizar(pk))


@endpoint("POST")
def preparar(request, pk):
    return fluxo.preparar(request, pk, ler(request))


@endpoint("GET")
def processamento(request, pk):
    return fluxo.atual(servicos.localizar(pk).pk)


@endpoint("GET")
def registros(request, pk, recurso):
    return consultas.registros(servicos.localizar(pk), recurso, request.GET)


@endpoint("GET")
def dashboard(request):
    return painel.consultar()


@endpoint("GET")
def resumo(request, pk):
    return consultas.resumo_live(pk)


@endpoint("GET")
def pedidos(request, recurso):
    return consultas.registros(None, recurso, request.GET)
