"""Leituras do catálogo e dos saldos do Bling. Nunca cria vendas ou movimentos."""

import re
from collections import defaultdict
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from loja.identidade import normalizar_nome
from loja.integracoes import bling
from loja.integracoes.api import alterar, invalidar
from loja.integracoes.http import Falha
from loja.models import ItemPedido

Estado = ItemPedido.Estado
LOTE = 40


@dataclass(frozen=True)
class Produto:
    estado: str
    id: int | None = None
    nome: str = ""
    preco: Decimal | None = None


@dataclass
class Consulta:
    produtos: dict
    saldos: dict


def forma(valor):
    return " ".join(re.findall(r"[a-z0-9]+", normalizar_nome(str(valor or ""))))


def codigo(valor):
    return str(valor or "").strip().upper()


def numero(valor):
    try:
        n = Decimal(str(valor))
        if n.is_finite() and n.copy_abs() < 10**10:
            return n
    except (InvalidOperation, ValueError):
        pass
    raise Falha("FORMATO", "O Bling retornou um valor numérico inválido.")


def identificador(dados):
    valor = dados.get("id") if isinstance(dados, dict) else None
    if not re.fullmatch("[1-9][0-9]{0,18}", str(valor)) or int(valor) >= 2**63:
        raise Falha("FORMATO", "Produto sem identificador válido.")
    return int(valor)


def rotulo(produto):
    variacao = produto.get("variacao")
    if isinstance(variacao, dict):
        variacao = variacao.get("nome")
    return str(variacao or produto.get("nome") or "")


def corresponde(texto, opcao):
    alvo = forma(opcao).split()
    palavras = forma(texto).split()
    return bool(alvo) and all(t in palavras for t in alvo)


def nome_curto(valor):
    nome = str(valor or "").strip()
    if "\x00" in nome or re.search(r"[\ud800-\udfff]", nome):
        raise Falha("FORMATO", "Nome de produto inválido.")
    return nome[:255]


def identificar(produtos, opcao):
    if not produtos:
        return Produto(Estado.NAO_ENCONTRADO)
    if len(produtos) != 1:
        return Produto(Estado.VARIACAO)
    pai = produtos[0]
    produto = pai
    if pai.get("formato") == "V":
        opcoes = pai.get("variacoes")
        if not isinstance(opcoes, list) or not all(isinstance(o, dict) for o in opcoes):
            raise Falha("FORMATO", "Variações inválidas no catálogo.")
        candidatas = [
            o
            for o in opcoes
            if o.get("situacao", "A") == "A"
            and (
                corresponde(rotulo(o), opcao)
                or corresponde(o.get("nome"), opcao)
                or (opcao and codigo(o.get("codigo")) == codigo(opcao))
            )
        ]
        if len(candidatas) != 1:
            return Produto(Estado.VARIACAO, nome=nome_curto(pai.get("nome")))
        produto = candidatas[0]
    elif opcao and not corresponde(rotulo(produto), opcao):
        return Produto(Estado.VARIACAO, nome=nome_curto(produto.get("nome")))
    preco = produto.get("preco")
    if preco is None and produto is not pai:
        variacao = produto.get("variacao")
        origem = variacao.get("produtoPai") if isinstance(variacao, dict) else None
        if isinstance(origem, dict) and origem.get("cloneInfo") is True:
            preco = pai.get("preco")
    if preco is None:
        return Produto(Estado.ERRO_BLING)
    preco = numero(preco)
    if preco < 0:
        return Produto(Estado.ERRO_BLING)
    nome = nome_curto(produto.get("nome") or pai.get("nome") or produto.get("codigo"))
    return Produto(
        Estado.PENDENTE,
        identificador(produto),
        nome,
        preco.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
    )


def lotes(valores):
    for inicio in range(0, len(valores), LOTE):
        yield valores[inicio : inicio + LOTE]


def consultar(rota, parametros, renovar):
    renovar()
    falha = None
    # A conexão persiste tokens renovados mesmo quando o provedor rejeita a leitura.
    with alterar() as (cfg, c):
        if not bling.conectado(c):
            falha = Falha("BLING_DESCONECTADO", "Conecte o Bling para verificar o estoque.")
        else:
            try:
                resultado = bling.consultar(c, rota, parametros)
            except Falha as exc:
                falha = exc
        if not bling.conectado(c):
            invalidar(cfg, True)
    if falha:
        raise falha
    return resultado


def lista(rota, parametros, renovar):
    dados = consultar(rota, parametros, renovar)
    if not isinstance(dados, list) or not all(isinstance(p, dict) for p in dados):
        raise Falha("FORMATO", "O Bling retornou uma lista inválida.")
    return dados


def buscar(pares, renovar):
    por_codigo = defaultdict(list)
    for grupo in lotes(sorted({k for k, _ in pares})):
        filtros = {"codigo": grupo[0]} if len(grupo) == 1 else {"codigos[]": grupo}
        encontrados = lista("/produtos", {**filtros, "pagina": 1, "limite": 100}, renovar)
        for produto in encontrados:
            sku = codigo(produto.get("codigo"))
            if sku in grupo and produto.get("situacao", "A") == "A":
                por_codigo[sku].append(produto)
    for sku, produtos in por_codigo.items():
        if len(produtos) == 1 and produtos[0].get("formato") == "V":
            pai = produtos[0]
            id_pai = identificador(pai)
            detalhe = consultar(f"/produtos/variacoes/{id_pai}", None, renovar)
            if identificador(detalhe) != id_pai or codigo(detalhe.get("codigo", sku)) != sku:
                raise Falha("FORMATO", "A identificação do produto retornado mudou.")
            produtos[0] = {**pai, **detalhe, "formato": "V"}
    resolvidos = {par: identificar(por_codigo[par[0]], par[1]) for par in pares}
    saldos = consultar_saldos({p.id for p in resolvidos.values() if p.id}, renovar)
    return Consulta(resolvidos, saldos)


def consultar_saldos(produtos, renovar):
    saldos = {}
    for ids in lotes(sorted(produtos)):
        for saldo in lista("/estoques/saldos", {"idsProdutos[]": ids}, renovar):
            pid = identificador(saldo.get("produto"))
            if pid not in ids:
                continue
            if pid in saldos:
                raise Falha("FORMATO", "Saldo duplicado na resposta do estoque.")
            valor = saldo.get("saldoVirtualTotal")
            if valor is None:
                valor = saldo.get("saldoFisicoTotal")
            n = numero(valor if valor is not None else 0)
            if n > 2147483647:
                raise Falha("FORMATO", "Saldo fora do intervalo.")
            saldos[pid] = max(0, int(n))
        for pid in ids:
            saldos.setdefault(pid, 0)
    return saldos
