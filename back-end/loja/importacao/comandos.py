"""Confere comandos curtos no texto original antes de aplicar as sugestões do Gemini."""

import re

from loja.identidade import normalizar_nome

NUMEROS = {
    "um": 1,
    "uma": 1,
    "dois": 2,
    "duas": 2,
    "tres": 3,
    "quatro": 4,
    "cinco": 5,
    "seis": 6,
    "sete": 7,
    "oito": 8,
    "nove": 9,
    "dez": 10,
}
NUMERO = r"(?P<n>[0-9]{1,3}|" + "|".join(NUMEROS) + ")"
# Um número como 19 pode ser tamanho ou quantidade. Só recuperamos códigos
# inequívocos aqui. Para outros formatos vale a interpretação validada da IA.
PECA = r"[a-z]{1,10}[./_-]?[0-9][a-z0-9_-]*"
ARTIGO = r"(?:(?:d?[ao]|de) )?(?:(?:peca|codigo|brinco|colar|pulseira|anel) )?"
REFERENCIA = r"d?es[st][ae](?: (?:peca|modelo))?"
ALVO = rf"(?:{REFERENCIA}|{ARTIGO}(?P<codigo>{PECA}))"
UNIDADES = r"(?: (?:unidades?|pecas?|un|unid))?"
PEDIDO = re.compile(rf"quero {NUMERO}{UNIDADES} {ALVO}")
SOMAR = (
    r"(?:adicion[ae]r?|acrescent[ae]r?|inclu[ia]r?|colocar?|coloque|somar?) (?:mais )?|mais |\+ *"
)
RETIRAR = r"(?:re)?tir[ae]r?|remov[ae]r?"
AJUSTE = re.compile(
    rf"(?:(?P<inicio>{PECA})(?: |(?=\+)))?(?:quero (?:que )?)?"
    rf"(?:{SOMAR}|(?P<subtrair>menos |(?:{RETIRAR}|diminuir?) ))"
    rf"{NUMERO}{UNIDADES}(?: {ALVO})?"
)
SUBSTITUIR = re.compile(r"\b(?:trocar?|troque|mud[ae]r?|substitu[ai]r?)\b")
RETIRADA = re.compile(rf"\b(?:{RETIRAR}|cancel[ae]r?)\b")
INCLUSAO = re.compile(r"\b(?:colocar?|coloque|poe|bota|adicion[ae]r?|no lugar)\b")
TROCA = re.compile(
    rf"(?:quero (?:que )?)?(?:{SUBSTITUIR.pattern}|{RETIRAR}) "
    rf"(?:{ALVO},? )?(?:por|pra|para|(?:e )?(?:coloque|colocar?|poe|bota|adicione)) "
    rf"{ARTIGO}(?P<novo>{PECA})(?: no lugar)?"
)


def conferir(texto, eventos):
    """Um comando completo tem precedência. Não procurar trechos soltos em frases livres."""
    frase = normalizar_nome(texto).strip(" .!,")
    frase = re.sub(r"^(?:ah,? |por favor,? )?(?:eu )?|,? (?:pfv|por favor)$", "", frase)
    seq = eventos[0]["seq"]
    incerto = [{"seq": seq, "tipo": "ambiguo"}]
    troca = TROCA.fullmatch(frase)
    if troca:
        if len(troca["novo"]) > 80 or len(troca["codigo"] or "") > 80:
            return incerto
        evento = {"seq": seq, "tipo": "alterar", "novo_codigo": troca["novo"].upper()}
        if troca["codigo"]:
            evento["codigo"] = troca["codigo"].upper()
        return [evento]
    if SUBSTITUIR.search(frase) or (RETIRADA.search(frase) and INCLUSAO.search(frase)):
        # Nunca publicar só a retirada ou só a inclusão de uma troca incompleta.
        if len(eventos) != 1 or eventos[0]["tipo"] != "alterar":
            return incerto
        if "no lugar" in frase and not (
            eventos[0].get("novo_codigo") or eventos[0].get("nova_variacao")
        ):
            return incerto
        return eventos

    ajuste = AJUSTE.fullmatch(frase)
    comando = ajuste or PEDIDO.fullmatch(frase)
    if not comando:
        return eventos
    codigo = comando["codigo"]
    if ajuste and ajuste["inicio"]:
        if codigo:
            return incerto
        codigo = ajuste["inicio"]
    n = comando["n"]
    valor = int(n) if n.isdigit() else NUMEROS[n]
    if not 1 <= valor <= 99 or (codigo and len(codigo) > 80):
        return incerto
    evento = {"seq": seq, "tipo": "alterar"}
    if codigo:
        evento["codigo"] = codigo.upper()
    if ajuste:
        evento["ajuste"] = -valor if ajuste["subtrair"] else valor
    else:
        evento["quantidade"] = valor
        if codigo:
            evento["tipo"] = "adicionar"
    return [evento]
