"""Servidor HTTP para execução atrás de um proxy HTTPS."""

import os

from waitress import serve

from config.wsgi import application

if __name__ == "__main__":
    serve(
        application,
        host=os.environ.get("WEB_HOST", "0.0.0.0"),
        port=int(os.environ.get("PORT", "8000")),
        threads=int(os.environ.get("WEB_THREADS", "6")),
        max_request_body_size=2621440,
        expose_tracebacks=False,
        trusted_proxy=os.environ.get("WEB_TRUSTED_PROXY") or None,
        trusted_proxy_headers={"x-forwarded-proto"}
        if os.environ.get("WEB_TRUSTED_PROXY")
        else None,
    )
