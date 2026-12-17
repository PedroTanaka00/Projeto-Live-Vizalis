import logging
import uuid

from django.http import JsonResponse

logger = logging.getLogger("vizalis.http")
MESSAGES = {
    400: ("REQUISICAO_INVALIDA", "Revise os dados enviados."),
    401: ("SESSAO_NECESSARIA", "Entre novamente para continuar."),
    403: ("ACESSO_NEGADO", "Acesso não autorizado."),
    404: ("NAO_ENCONTRADO", "Recurso não encontrado."),
    405: ("METODO_INVALIDO", "Método não permitido."),
    409: ("CONFLITO", "Os dados foram alterados. Atualize a página."),
    413: ("LIMITE_EXCEDIDO", "O conteúdo excede o limite permitido."),
    429: ("LIMITE_REQUISICOES", "Aguarde antes de repetir a operação."),
    500: ("ERRO_INTERNO", "Não foi possível concluir a operação."),
    503: ("INDISPONIVEL", "Serviço temporariamente indisponível."),
}


def erro(request, status, code=None, message=None):
    c, m = MESSAGES.get(status, MESSAGES[500])
    return JsonResponse(
        {
            "error": {
                "code": code or c,
                "message": message or m,
                "request_id": getattr(request, "rastreio", ""),
            }
        },
        status=status,
    )


class RequestContext:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.rastreio = uuid.uuid4()
        response = self.get_response(request)
        if request.path.startswith("/api/"):
            if response.status_code >= 400 and not response.get("Content-Type", "").startswith(
                "application/json"
            ):
                anterior = response
                response = erro(request, anterior.status_code)
                if anterior.has_header("Allow"):
                    response["Allow"] = anterior["Allow"]
            response["Cache-Control"] = "no-store"
        response["X-Request-ID"] = str(request.rastreio)
        response["Content-Security-Policy"] = (
            "default-src 'self'; connect-src 'self'; img-src 'self' data:; "
            "style-src 'self' 'unsafe-inline'; object-src 'none'; "
            "base-uri 'self'; frame-ancestors 'none'; form-action 'self'"
        )
        if response.status_code >= 400:
            match = getattr(request, "resolver_match", None)
            logger.warning(
                "http=%s rota=%s rastreio=%s",
                response.status_code,
                getattr(match, "url_name", None) or "desconhecida",
                request.rastreio,
            )
        return response

    def process_exception(self, request, exception):
        from django.core.exceptions import PermissionDenied, SuspiciousOperation
        from django.db import DatabaseError
        from django.http import Http404

        if isinstance(exception, (Http404, PermissionDenied, SuspiciousOperation)):
            return None
        logger.error("rastreio=%s classe=%s", request.rastreio, type(exception).__name__)
        if request.path.startswith("/api/"):
            return erro(request, 503 if isinstance(exception, DatabaseError) else 500)
        return None
