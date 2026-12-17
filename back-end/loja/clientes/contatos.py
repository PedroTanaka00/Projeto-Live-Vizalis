"""Somente consultas ao Bling. O navegador escolhe um ID, nunca fornece o documento."""

import re

from contas.seguranca import permitido
from loja.identidade import documento, mascarar
from loja.integracoes import bling
from loja.integracoes.api import alterar, invalidar, registrar
from loja.integracoes.http import Falha

from .servicos import Acao, Invalido, pagina, texto


def numero(valor):
    if not re.fullmatch("[1-9][0-9]{0,18}", str(valor)) or int(valor) > 2**63 - 1:
        raise Invalido("Contato inválido.")
    return str(valor)


def consultar(request, rota, filtros=None):
    if not permitido(request, "contatos", str(request.user.pk), por_conta=120, por_ip=600):
        raise Invalido("Aguarde um pouco antes de consultar novamente.", "LIMITE_REQUISICOES", 429)
    falha = None
    with alterar() as (cfg, c):
        if not bling.conectado(c):
            falha = Falha(
                "BLING_DESCONECTADO",
                "Peça à administração para conectar o Bling em Configurações.",
                409,
            )
        else:
            try:
                dados = bling.consultar(c, rota, filtros)
            except Falha as exc:
                falha = exc
        if not bling.conectado(c):
            invalidar(cfg, True)
    # Preserva qualquer renovação ou revogação de token mesmo em caso de falha.
    if falha:
        raise falha
    return dados


def converter(item):
    if isinstance(item, dict):
        try:
            return {
                "contato": numero(item.get("id")),
                "nome": texto(item.get("nome")),
                "documento": documento(item.get("numeroDocumento")),
            }
        except Invalido:
            pass
    raise Falha("RESPOSTA_INVALIDA", "O Bling retornou um contato incompleto.")


def pesquisar(request, dados):
    termo = texto(dados.get("q"))
    atual = pagina(dados.get("pagina", 1))
    doc = documento(termo)
    if len(termo) < 2 or (not doc and re.fullmatch(r"[0-9\s./-]+", termo)):
        raise Invalido("Digite pelo menos duas letras do nome ou o CPF/CNPJ completo.")
    filtros = {"numeroDocumento": doc} if doc else {"pesquisa": termo}
    resultados = consultar(request, "/contatos", {**filtros, "pagina": atual, "limite": 25})
    if not isinstance(resultados, list):
        raise Falha("RESPOSTA_INVALIDA", "O Bling não retornou uma lista de contatos.")
    itens = []
    for item in resultados[:25]:
        contato = converter(item)
        contato["documento"] = mascarar(contato["documento"])
        itens.append(contato)
    registrar(request, Acao.BUSCA_BLING)
    return {"itens": itens, "pagina": atual, "mais": len(itens) == 25}


def verificar(request, dados):
    if "contato" not in dados:
        return None
    contato = numero(dados["contato"])
    oficial = converter(consultar(request, "/contatos/" + contato))
    if oficial["contato"] != contato:
        raise Falha(
            "RESPOSTA_INVALIDA", "O contato retornado pelo Bling não corresponde à seleção."
        )
    registrar(request, Acao.BUSCA_BLING)
    return oficial
