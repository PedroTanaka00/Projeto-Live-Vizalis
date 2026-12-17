from functools import wraps

from django.db import IntegrityError
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods

from config.middleware import erro
from contas.seguranca import exigir_acesso
from loja.integracoes.api import falha, ler, resposta
from loja.integracoes.http import Falha

from . import contatos
from . import servicos as s


def endpoint(*metodos):
    def decorar(view):
        @exigir_acesso()
        @require_http_methods(metodos)
        @wraps(view)
        def executar(request, **kwargs):
            dados = request.GET.dict() if request.method == "GET" else ler(request)
            if dados is None:
                return erro(request, 400)
            try:
                return resposta(view(request, dados, **kwargs))
            except s.Invalido as exc:
                if exc.vinculo:
                    return JsonResponse(
                        {
                            "error": {
                                "code": exc.codigo,
                                "message": str(exc),
                                "request_id": request.rastreio,
                                "vinculo": exc.vinculo,
                            }
                        },
                        status=exc.status,
                    )
                return erro(request, exc.status, exc.codigo, str(exc))
            except Falha as exc:
                return falha(request, s.Acao.BUSCA_BLING, exc)
            except IntegrityError as exc:
                # Outra requisição pode ter criado o mesmo vínculo ou contato.
                if getattr(exc.__cause__, "sqlstate", None) not in ("23503", "23505"):
                    raise
                return erro(
                    request, 409, "CONFLITO", "Cadastro ou vínculo alterado. Atualize a página."
                )

        return executar

    return decorar


def validar_origem(dados, vinculo=False):
    opcoes = {"nome", "contato"}
    extras = set()
    if vinculo:
        opcoes.add("cliente")
        extras = {"perfil", "anterior"}
    if len(opcoes.intersection(dados)) != 1 or set(dados) - opcoes - extras:
        raise s.Invalido("Escolha uma única origem para o cadastro.")


@endpoint("GET", "POST")
def clientes(request, dados):
    if request.method == "GET":
        return s.listar(dados)
    validar_origem(dados)
    c = s.cadastrar(request, dados, contatos.verificar(request, dados))
    return s.apresentar(c, True)


@endpoint("POST")
def pesquisar(request, dados):
    return s.listar(dados)


@endpoint("GET", "PATCH", "DELETE")
def detalhes(request, dados, pk):
    if request.method == "DELETE":
        s.excluir(request, pk, dados)
        return {"excluida": True}
    if request.method == "PATCH":
        if set(dados) != {"nome", "versao"}:
            raise s.Invalido("Informe o nome e a versão do cadastro.")
        c = s.editar(request, pk, dados)
    else:
        c = s.localizar(pk)
    return s.apresentar(c, True)


@endpoint("POST")
def associar(request, dados, pk):
    if set(dados) != {"contato", "versao"}:
        raise s.Invalido("Escolha um contato do Bling.")
    c = s.editar(request, pk, dados, contatos.verificar(request, dados))
    return s.apresentar(c, True)


@endpoint("POST")
def vincular(request, dados):
    validar_origem(dados, True)
    perfil = s.instagram(dados.get("perfil"))
    c = s.vincular(request, perfil, dados, contatos.verificar(request, dados))
    return s.apresentar(c, True)


@endpoint("POST")
def resolver(request, dados):
    return s.resolver(dados.get("perfis"))


@endpoint("DELETE")
def remover(request, dados, perfil=None):
    s.desvincular(request, s.instagram(perfil or dados.get("perfil")), dados.get("vinculo"))
    return {"desvinculado": True}


@endpoint("GET", "POST")
def bling(request, dados):
    return contatos.pesquisar(request, dados)
