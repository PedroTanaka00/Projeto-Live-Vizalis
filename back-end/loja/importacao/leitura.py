"""Converte o texto em mensagens ordenadas sem inferir autores ausentes."""

import re
from dataclasses import dataclass

from loja.lives.servicos import Problema

PERFIL = r"[a-zA-Z0-9_](?:[a-zA-Z0-9_.]{0,28}[a-zA-Z0-9_])?"
ISOLADO = re.compile(rf"^@({PERFIL})\s*:?$")
COM_PERFIL = re.compile(
    rf"^(?:@({PERFIL})(?:\s*[:|–—-]\s*|\s+)|({PERFIL})(?:\s*[:|]\s*|\s+[-–—]\s+))(.+)$"
)
CODIGO = re.compile(r"(?<!\w)(?:[A-Za-z]{1,10}[./_-]?\d+[a-zA-Z0-9_-]*|\d{2,}[a-zA-Z0-9_-]*)(?!\w)")
FOTO = re.compile(rf"Foto (?:do|de) perfil de @?({PERFIL}):?", re.IGNORECASE | re.ASCII)
NOME = re.compile(rf"@?({PERFIL}):?")
ENTRADA = re.compile(
    rf"(?:@?{PERFIL},\s*)*@?{PERFIL}(?: e (?:outras? \d+ pessoas?|@?{PERFIL}))?"
    r" entr(?:ou|aram)[.!]?",
    re.IGNORECASE | re.ASCII,
)


@dataclass(frozen=True)
class Mensagem:
    seq: int
    perfil: str
    texto: str
    linha: str


def blocos(texto):
    """Separa a cópia do Instagram das linhas manuais, sem alterar o texto salvo."""
    linhas = []
    for bruta in texto.splitlines():
        linha = bruta.strip().strip("\ufeff\u200b").rstrip("\\").strip()
        if linha:
            linhas.append(linha)

    def limite(linha):
        return linha.casefold() == "responder" or FOTO.fullmatch(linha) or ENTRADA.fullmatch(linha)

    i = 0
    while i < len(linhas):
        linha = linhas[i]
        i += 1
        foto = FOTO.fullmatch(linha)
        if foto:
            perfil = foto[1].lower()
            inicio = i
            while i < len(linhas) and not limite(linhas[i]):
                i += 1
            nome = NOME.fullmatch(linhas[inicio]) if inicio < i else None
            if nome and nome[1].lower() == perfil:
                inicio += 1
            elif nome and i - inicio > 1:
                # Dois nomes diferentes no cabeçalho. Não atribuir a compra a nenhum deles.
                perfil = ""
            if ".." in perfil:
                perfil = ""
            # Uma cópia interrompida não deve capturar linhas manuais posteriores.
            if i == len(linhas) or linhas[i].casefold() != "responder":
                i = min(i, inicio + 1)
            yield perfil, " ".join(linhas[inicio:i])
        elif linha.casefold() == "responder" or ENTRADA.fullmatch(linha):
            yield "", ""
        else:
            yield None, linha


def ler(texto):
    mensagens = []
    anterior = ""
    for autor, linha in blocos(texto):
        if autor is not None:
            anterior = ""
            if linha:
                mensagens.append(Mensagem(len(mensagens) + 1, autor, linha, linha))
            continue
        isolado = ISOLADO.fullmatch(linha)
        if isolado and ".." not in isolado[1]:
            anterior = isolado[1].lower()
            continue
        m = COM_PERFIL.fullmatch(linha)
        if m and ".." not in (m[1] or m[2]):
            perfil = (m[1] or m[2]).lower()
            conteudo = m[3].strip()
        else:
            perfil = anterior
            conteudo = linha
        anterior = ""
        mensagens.append(Mensagem(len(mensagens) + 1, perfil, conteudo, linha))
    if not mensagens:
        raise Problema(
            "Inclua ao menos uma mensagem. Um perfil sozinho não é um comentário.", "SEM_MENSAGENS"
        )
    return mensagens


def sem_autor(mensagem):
    tipo = "ambiguo" if CODIGO.search(mensagem.texto) else "ignorar"
    return {"seq": mensagem.seq, "tipo": tipo}
