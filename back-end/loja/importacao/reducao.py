"""Aplica sugestões na ordem de chegada, inclusive quando o alvo está em outro lote."""

import re
from collections import defaultdict
from dataclasses import dataclass, field

from loja.identidade import normalizar_nome

from .comandos import conferir
from .leitura import CODIGO, sem_autor


def chave(codigo):
    return re.sub("[^a-z0-9]", "", normalizar_nome(codigo))


def literal(codigo, texto):
    """Permite separadores de código, mas nunca aceita só um pedaço de outro código."""
    codigo_limpo = chave(codigo)
    if not codigo_limpo or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._ /-]*", codigo):
        return False
    padrao = r"[._ /-]*".join(codigo_limpo)
    return bool(re.search(r"(?<![a-z0-9])" + padrao + r"(?![a-z0-9])", normalizar_nome(texto)))


@dataclass
class Linha:
    perfil: str
    codigo: str
    variacao: str
    quantidade: int
    primeira: int
    texto: str
    origens: list = field(default_factory=list)
    duplicado: bool = False

    def corresponde(self, codigo, variacao):
        return (not codigo or chave(self.codigo) == chave(codigo)) and (
            not variacao or normalizar_nome(self.variacao) == normalizar_nome(variacao)
        )


def aplicar(linhas, m, e):
    tipo = e["tipo"]
    codigo = e.get("codigo", "")
    variacao = e.get("variacao", "")
    qtd = e.get("quantidade")
    ajuste = e.get("ajuste")
    if tipo == "ignorar":
        return tipo, ""
    if tipo == "ambiguo":
        return tipo, "Intenção ou quantidade incerta."
    if qtd is not None and (type(qtd) is not int or not 1 <= qtd <= 99):
        return "ambiguo", "Confira a quantidade."
    if ajuste is not None and (
        tipo != "alterar"
        or type(ajuste) is not int
        or not 1 <= abs(ajuste) <= 99
        or qtd is not None
        or e.get("novo_codigo")
        or e.get("nova_variacao")
    ):
        return "ambiguo", "Confira o ajuste de quantidade."
    if codigo and not literal(codigo, m.texto):
        return "ambiguo", "Código de referência ausente no comentário."
    alvos = [i for i in linhas if i.corresponde(codigo, variacao)]
    if ajuste is not None and ajuste > 0 and codigo and not alvos:
        # "CK341 mais 1" também pode ser a primeira menção da peça na live.
        tipo, qtd, ajuste = "adicionar", ajuste, None
    if tipo == "repetido" and not codigo:
        repetidas = [i for i in linhas if normalizar_nome(i.texto) == normalizar_nome(m.texto)]
        if repetidas:
            for item in repetidas:
                if m.seq not in item.origens:
                    item.origens.append(m.seq)
            return "repetido", "Mensagem repetida. A quantidade foi mantida."
    if tipo in ("adicionar", "repetido"):
        if not codigo:
            return "ambiguo", "Pedido sem código confirmado."
        mesma = next(
            (
                i
                for i in linhas
                if chave(i.codigo) == chave(codigo)
                and normalizar_nome(i.variacao) == normalizar_nome(variacao)
            ),
            None,
        )
        if mesma:
            if m.seq not in mesma.origens:
                mesma.origens.append(m.seq)
            if normalizar_nome(m.texto) != normalizar_nome(mesma.texto):
                mesma.duplicado = True
                return "repetido", "Possível duplicidade. Confira a quantidade."
            return "repetido", "Mensagem repetida. A quantidade foi mantida."
        if tipo == "repetido":
            return "ambiguo", "Repetição sem pedido anterior correspondente."
        linhas.append(Linha(m.perfil, codigo.upper(), variacao, qtd or 1, m.seq, m.texto, [m.seq]))
        return "adicionar", f"{codigo.upper()} × {qtd or 1}."
    if tipo == "cancelar":
        if not re.search(
            r"\b(cancel\w*|desist\w*|retir\w*|tir[ae]\w*|remov\w*|nao quero|exclu\w*|deixa pra la)\b",
            normalizar_nome(m.texto),
        ):
            return "ambiguo", "Confirme a intenção de cancelar."
        if not codigo and CODIGO.search(m.texto):
            return "ambiguo", "Confira o código do cancelamento."
        geral = not (codigo or variacao) and re.search(
            r"\b(?:tudo|tod[oa]s|(?:meu |o )?pedido inteiro)\b", normalizar_nome(m.texto)
        )
        if not alvos or (not geral and len(alvos) != 1):
            return "ambiguo", "Alvo de cancelamento incerto."
        for alvo in alvos:
            linhas.remove(alvo)
        return "cancelar", ""
    if tipo != "alterar" or len(alvos) != 1:
        return (
            "ambiguo",
            "Confira o código e a variação. É preciso identificar uma única peça anterior deste perfil.",
        )
    alvo = alvos[0]
    novo = e.get("novo_codigo")
    if novo and not literal(novo, m.texto):
        return "ambiguo", "O novo código não aparece nesta mensagem."
    if ajuste is not None:
        qtd = alvo.quantidade + ajuste
        if not 0 <= qtd <= 99:
            return "ambiguo", f"Confira o ajuste de {alvo.codigo}. O total ficaria em {qtd}."
        if qtd == 0:
            linhas.remove(alvo)
            return "cancelar", f"Última unidade de {alvo.codigo} retirada."
    if not (novo or e.get("nova_variacao") or qtd):
        return "ambiguo", "Alteração sem novo valor."
    novo_codigo = (novo or alvo.codigo).upper()
    nova_variacao = e.get(
        "nova_variacao", "" if chave(novo_codigo) != chave(alvo.codigo) else alvo.variacao
    )
    if any(
        i is not alvo
        and chave(i.codigo) == chave(novo_codigo)
        and normalizar_nome(i.variacao) == normalizar_nome(nova_variacao)
        for i in linhas
    ):
        return "ambiguo", "Já existe outro item com esse código e variação."
    antes = f"{alvo.codigo} × {alvo.quantidade}"
    alvo.codigo = novo_codigo
    alvo.variacao = nova_variacao
    alvo.quantidade = qtd or alvo.quantidade
    if m.seq not in alvo.origens:
        alvo.origens.append(m.seq)
    return "alterar", f"{antes} → {alvo.codigo} × {alvo.quantidade}."


def reduzir(mensagens, eventos):
    por_seq = defaultdict(list)
    for evento in eventos:
        por_seq[evento["seq"]].append(evento)
    if set(por_seq) != {m.seq for m in mensagens if m.perfil}:
        raise ValueError("Faltam eventos para concluir o processamento.")
    linhas = defaultdict(list)
    resultados = []
    for m in mensagens:
        grupo = por_seq[m.seq] if m.perfil else [sem_autor(m)]
        aplicados = (
            [aplicar(linhas[m.perfil], m, e) for e in conferir(m.texto, grupo)]
            if m.perfil
            else [
                (
                    grupo[0]["tipo"],
                    "Código sem perfil identificado." if grupo[0]["tipo"] == "ambiguo" else "",
                )
            ]
        )
        tipos = {t for t, _ in aplicados}
        tipo = next(
            t
            for t in ("ambiguo", "alterar", "cancelar", "adicionar", "repetido", "ignorar")
            if t in tipos
        )
        nota = " ".join(dict.fromkeys(n for _, n in aplicados if n))
        resultados.append((m, tipo, nota, grupo))
    return resultados, {p: itens for p, itens in linhas.items() if itens}
