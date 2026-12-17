"""Operações da API v3 utilizadas pela fila de vendas."""

import re
from collections import Counter
from decimal import Decimal, InvalidOperation

from django.utils import timezone

from loja.conferencia import catalogo
from loja.integracoes import bling
from loja.integracoes.api import alterar, invalidar
from loja.integracoes.http import Falha
from loja.models import ItemPedido

from . import regras


def executar(tarefa, renovar, funcao, *args):
    """Confere a autorização novamente sob o mesmo bloqueio usado para trocar o modo."""
    renovar()
    erro = None
    with alterar() as (cfg, c):
        if codigo := regras.bloqueio(cfg, c):
            erro = Falha(codigo, regras.mensagem(codigo))
        elif (
            str(c.autorizacao) != tarefa.parametros["conexao"]
            or cfg.situacao_bling != tarefa.parametros["situacao"]
        ):
            erro = Falha("CONFIGURACAO_ALTERADA", "Confira a conexão e a situação da venda.")
        else:
            renovar()
            try:
                resultado = funcao(c, *args)
            except Falha as exc:
                erro = exc
        if not bling.conectado(c):
            invalidar(cfg, True)
    if erro:
        raise erro
    return resultado


def dados(venda):
    identificador = catalogo.identificador(venda)
    numero = str(venda.get("numero") or "")
    if not re.fullmatch(r"[0-9A-Za-z._/-]{0,64}", numero):
        numero = ""
    return identificador, numero


def procurar(chamar, p):
    vendas = chamar(
        bling.consultar,
        "/pedidos/vendas",
        {"numerosLojas[]": [p.chave_idempotencia], "limite": 100},
    )
    if not isinstance(vendas, list):
        raise Falha("FORMATO", "Resposta de consulta inválida.")
    if not vendas:
        return None
    # Um filtro ignorado, uma lista ambígua ou um contato divergente impedem a escrita.
    if (
        len(vendas) != 1
        or not isinstance(vendas[0], dict)
        or vendas[0].get("numeroLoja") != p.chave_idempotencia
    ):
        raise Falha("VENDA_DIVERGENTE", "Não foi possível identificar uma única venda.")
    venda = vendas[0]
    identificador, numero = dados(venda)
    if not venda.get("contato") or venda.get("totalProdutos") is None:
        venda = chamar(bling.consultar, f"/pedidos/vendas/{identificador}")
    try:
        confere = (
            isinstance(venda, dict)
            and venda.get("numeroLoja") == p.chave_idempotencia
            and str(venda.get("id")) == str(identificador)
            and isinstance(venda.get("contato"), dict)
            and str(venda["contato"].get("id")) == str(p.contato_envio)
            and Decimal(str(venda.get("totalProdutos"))) == p.total
        )
    except InvalidOperation:
        confere = False
    if not confere:
        raise Falha("VENDA_DIVERGENTE", "A venda encontrada diverge do pedido.")
    return identificador, numero or dados(venda)[1]


def preparar(p, itens, renovar):
    quantidades = Counter()
    linhas = []
    for i in itens:
        if i.estado != ItemPedido.Estado.ATENDIDO:
            continue
        quantidades[i.produto_bling] += i.quantidade
        linhas.append(
            {
                "produto": {"id": i.produto_bling},
                "quantidade": i.quantidade,
                "valor": float(i.preco),
                "descricao": i.nome_produto or i.codigo,
            }
        )
    saldos = catalogo.consultar_saldos(quantidades, renovar)
    if any(saldos[pid] < qtd for pid, qtd in quantidades.items()):
        raise Falha("SALDO_INSUFICIENTE", "O saldo mudou.")
    return {
        "numeroLoja": p.chave_idempotencia,
        "data": timezone.localdate().isoformat(),
        "contato": {"id": p.contato_envio},
        "itens": linhas,
    }


def situacao(chamar, p):
    atual = chamar(bling.consultar, f"/pedidos/vendas/{p.pedido_bling}")
    if (
        not isinstance(atual, dict)
        or str(atual.get("id")) != str(p.pedido_bling)
        or atual.get("numeroLoja") != p.chave_idempotencia
    ):
        raise Falha("VENDA_DIVERGENTE", "Confira a venda antes de alterar sua situação.")
    destino = atual.get("situacao")
    if not isinstance(destino, dict) or str(destino.get("id")) != str(p.situacao_destino):
        chamar(bling.aplicar_situacao, p.pedido_bling, p.situacao_destino)
