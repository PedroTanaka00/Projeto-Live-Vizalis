"""Teste de interpretação com um exemplo fixo. Nenhum dado de cliente é enviado."""

import json
import re

from django.conf import settings
from django.utils.crypto import salted_hmac

from . import http


def assinatura():
    return salted_hmac(
        "vizalis.gemini", settings.GEMINI_MODEL + "|" + settings.GEMINI_API_KEY, algorithm="sha256"
    ).hexdigest()


def testar():
    modelo = settings.GEMINI_MODEL
    if not settings.GEMINI_API_KEY:
        raise http.Falha("GEMINI_SEM_CHAVE", "Configure GEMINI_API_KEY no servidor.", 409)
    if not re.fullmatch(r"gemini-[a-zA-Z0-9._-]{1,75}", modelo):
        raise http.Falha("MODELO_INVALIDO", "Verifique GEMINI_MODEL no servidor.", 409)
    schema = {
        "type": "OBJECT",
        "properties": {"codigo": {"type": "STRING"}, "quantidade": {"type": "INTEGER"}},
        "required": ["codigo", "quantidade"],
    }
    dados = {
        "contents": [
            {
                "role": "user",
                "parts": [
                    {
                        "text": "Extraia o código da peça e a quantidade deste comentário fictício de compra: quero 2 unidades de VZ123."
                    }
                ],
            }
        ],
        "generationConfig": {"responseMimeType": "application/json", "responseSchema": schema},
    }
    resposta = http.chamar(
        "generativelanguage.googleapis.com",
        "POST",
        f"/v1beta/models/{modelo}:generateContent",
        {"x-goog-api-key": settings.GEMINI_API_KEY, "Content-Type": "application/json"},
        json.dumps(dados).encode(),
        timeout=20,
    )
    if resposta.status == 404:
        raise http.Falha(
            "MODELO_INDISPONIVEL", "Este modelo não está disponível para a chave configurada."
        )
    if resposta.status == 400:
        raise http.Falha(
            "GEMINI_RECUSOU",
            "Verifique a chave e a compatibilidade do modelo com a saída estruturada.",
        )
    retorno = http.validar(resposta)
    try:
        partes = retorno["candidates"][0]["content"]["parts"]
        saida = json.loads("".join(p["text"] for p in partes if not p.get("thought")))
        if (
            isinstance(saida, dict)
            and saida.get("codigo") == "VZ123"
            and type(saida.get("quantidade")) is int
            and saida["quantidade"] == 2
        ):
            return "Comentário de exemplo interpretado corretamente."
    except (KeyError, TypeError, ValueError, IndexError, AttributeError, RecursionError):
        pass
    raise http.Falha("GEMINI_RESPOSTA", "A resposta do Gemini não passou na validação do exemplo.")
