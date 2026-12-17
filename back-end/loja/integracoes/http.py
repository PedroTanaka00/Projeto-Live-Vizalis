"""Transporte HTTPS das integrações. Nunca encaminha credenciais em redirecionamentos."""

import json
from http.client import HTTPException, HTTPSConnection
from typing import NamedTuple


class Falha(Exception):
    def __init__(self, codigo, mensagem, status=502):
        super().__init__(mensagem)
        self.codigo = codigo
        self.status = status


class Resposta(NamedTuple):
    status: int
    dados: dict
    aguardar: int = 0


def chamar(host, metodo, caminho, headers, corpo=None, timeout=9):
    conexao = HTTPSConnection(host, timeout=timeout)
    try:
        conexao.request(
            metodo,
            caminho,
            body=corpo,
            headers={"Accept": "application/json", "User-Agent": "VizalisLive/1.0", **headers},
        )
        resposta = conexao.getresponse()
        bruto = resposta.read(2_000_001)
        espera = resposta.getheader("Retry-After", "").strip()
        if len(bruto) > 2_000_000:
            raise Falha("RESPOSTA_GRANDE", "O serviço enviou mais dados que o esperado.")
        try:
            dados = json.loads(bruto)
        except (ValueError, RecursionError):
            dados = {}
        return Resposta(
            resposta.status,
            dados if isinstance(dados, dict) else {},
            min(3600, int(espera))
            if espera.isascii() and espera.isdigit() and len(espera) < 10
            else 0,
        )
    except (OSError, HTTPException, UnicodeError, ValueError):
        raise Falha(
            "CONEXAO", "Não foi possível consultar o serviço. Tente novamente em instantes.", 503
        ) from None
    finally:
        conexao.close()


def validar(resposta):
    if resposta.status == 429:
        raise Falha(
            "LIMITE", "O serviço atingiu o limite de consultas. Aguarde antes de repetir.", 429
        )
    if resposta.status in (401, 403):
        raise Falha(
            "PERMISSAO", "Acesso recusado pelo serviço. Verifique as credenciais e permissões."
        )
    if resposta.status >= 500:
        raise Falha(
            "INDISPONIVEL", "Serviço externo indisponível. Tente novamente em instantes.", 503
        )
    if not 200 <= resposta.status < 300:
        raise Falha("RECUSADO", "O serviço recusou a consulta. Confira as configurações.")
    return resposta.dados
