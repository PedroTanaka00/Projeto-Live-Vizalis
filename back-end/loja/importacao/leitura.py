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


@dataclass(frozen=True)
class Mensagem:
    seq: int
    perfil: str
    texto: str
    linha: str


def ler(texto):
    mensagens = []
    anterior = ""
    for bruta in texto.splitlines():
        linha = bruta.strip()
        if not linha:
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
