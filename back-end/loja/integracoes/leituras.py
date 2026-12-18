"""Verificações de leitura. Retemos apenas a evidência necessária para as configurações."""

import math
import unicodedata
import uuid

from .bling import consultar
from .http import Falha

ETAPAS = ("autenticacao", "clientes", "produtos", "estoque", "situacoes")


def _id(objeto):
    if isinstance(objeto, dict):
        valor = objeto.get("id")
        if (
            type(valor) in (int, str)
            and str(valor).isascii()
            and str(valor).isdigit()
            and 0 < int(valor) < 2**63
        ):
            return int(valor)
    return None


def _lista(c, rota, parametros=None):
    itens = consultar(c, rota, parametros)
    if not isinstance(itens, list) or not all(isinstance(item, dict) for item in itens):
        raise Falha("FORMATO", "Resposta inesperada na consulta ao Bling.")
    return itens


def _situacoes(c):
    modulos = _lista(c, "/situacoes/modulos")
    for modulo in modulos:
        nome = str(modulo.get("nome") or modulo.get("descricao") or "")
        texto = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode().lower()
        if "".join(texto.split()) in {
            "venda",
            "vendas",
            "pedidosdevenda",
            "pedidosdevendas",
            "pedidosvendas",
            "pedidosvenda",
        } and _id(modulo):
            itens = _lista(c, f"/situacoes/modulos/{_id(modulo)}")
            opcoes = []
            for item in itens:
                nome = item.get("nome") or item.get("descricao")
                if _id(item) and isinstance(nome, str) and nome.strip():
                    opcoes.append({"id": str(_id(item)), "nome": nome.strip()[:100]})
            if opcoes:
                return opcoes
    raise Falha(
        "SEM_SITUACOES",
        "O Bling não retornou situações de pedidos de venda. Confira o módulo e os escopos.",
    )


def pedidos_padrao(c):
    """Confere a leitura usada antes da inclusão, sem consultar uma cliente real."""
    referencia = "VZ" + uuid.uuid4().hex
    vendas = _lista(c, "/pedidos/vendas", {"numerosLojas[]": [referencia], "limite": 1})
    if vendas:
        raise Falha("VENDA_DIVERGENTE", "O Bling não confirmou o filtro por referência da venda.")
    return {
        "mensagem": "Consulta de pedidos aprovada. Será usada apenas a situação padrão do Bling.",
        "opcoes": [],
        "pedidos_padrao": True,
    }


def testar(c, etapa, codigo, produto, *, usar_padrao=False):
    if etapa == "autenticacao":
        empresa = consultar(c, "/empresas/me/dados-basicos")
        if not isinstance(empresa, dict) or not empresa:
            raise Falha("SEM_EMPRESA", "Não foi possível confirmar os dados da empresa.")
        return {"mensagem": "Conta autorizada pelo Bling."}
    if etapa == "clientes":
        _lista(c, "/contatos", {"limite": 1, "pagina": 1})
        return {"mensagem": "Permissão de leitura de contatos confirmada."}
    if etapa == "produtos":
        itens = _lista(c, "/produtos", {"codigo": codigo, "limite": 100})
        exatos = [
            p
            for p in itens
            if str(p.get("codigo", "")).strip().casefold() == codigo.casefold() and _id(p)
        ]
        if len(exatos) != 1:
            raise Falha(
                "CODIGO_PRODUTO",
                "Informe o código exato de uma peça ou variação encontrada uma única vez.",
                422,
            )
        return {
            "mensagem": "Produto localizado pelo código.",
            "codigo": codigo,
            "produto": str(_id(exatos[0])),
        }
    if etapa == "estoque":
        if not produto.get("ok") or produto.get("codigo") != codigo:
            raise Falha(
                "TESTE_PRODUTO",
                "Teste o produto com o mesmo código antes de consultar o saldo.",
                409,
            )
        itens = _lista(c, "/estoques/saldos", {"idsProdutos[]": [produto["produto"]]})
        for item in itens:
            if str(_id(item.get("produto"))) != produto["produto"]:
                continue
            saldo = item.get("saldoVirtualTotal")
            if type(saldo) in (int, float) and abs(saldo) < 10**15 and math.isfinite(saldo):
                return {
                    "mensagem": f"Saldo virtual de {saldo:g} un.",
                    "codigo": codigo,
                    "produto": produto["produto"],
                }
        raise Falha("SEM_SALDO", "O Bling não informou o saldo virtual da peça selecionada.")
    try:
        opcoes = _situacoes(c)
    except Falha as exc:
        if exc.codigo != "PERMISSAO" or not usar_padrao:
            raise
        return pedidos_padrao(c)
    return {"mensagem": f"{len(opcoes)} opções de situação disponíveis.", "opcoes": opcoes}


def aprovados(cfg):
    resultados = cfg.testes
    return (
        all(resultados.get(t, {}).get("ok") is True for t in ETAPAS)
        and resultados["produtos"].get("produto") == resultados["estoque"].get("produto")
        and resultados["produtos"].get("codigo") == resultados["estoque"].get("codigo")
        and (
            bool(resultados["situacoes"].get("opcoes"))
            or (
                cfg.situacao_bling is None and resultados["situacoes"].get("pedidos_padrao") is True
            )
        )
    )
