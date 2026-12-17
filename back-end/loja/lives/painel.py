"""Indicadores operacionais calculados por data da transmissão no horário da loja."""

from datetime import timedelta

from django.utils import timezone

from .consultas import listar

CAMPOS = (
    "pedidos",
    "clientes",
    "pecas",
    "quantidade",
    "pendencias",
    "espera",
    "faltantes",
    "sem_consulta",
    "solicitadas",
    "falhas_envio",
    "situacoes_pendentes",
    "ambiguos",
)
ESTADOS = ("valido", "enviado", "excecao", "espera", "enviando")


def totais(lives):
    valores = [live["resumo"] for live in lives]
    return {
        "lives": len(lives),
        **{k: sum(r[k] for r in valores) for k in CAMPOS},
        "status": {k: sum(r["status"][k] for r in valores) for k in ESTADOS},
    }


def consultar():
    # A mesma leitura abastece o painel, a busca e os avisos. Cada período inclui
    # o dia de hoje e compara com uma janela imediatamente anterior, sem sobreposição.
    hoje = timezone.localdate()
    lista = listar({})
    lives = lista["itens"]
    periodos = {"0": {"inicio": None, "fim": None, "totais": totais(lives), "anterior": None}}
    for dias in (7, 30, 90):
        inicio = hoje - timedelta(days=dias - 1)
        anterior = inicio - timedelta(days=dias)
        periodos[str(dias)] = {
            "inicio": inicio,
            "fim": hoje,
            "totais": totais([live for live in lives if inicio <= live["data"] <= hoje]),
            "anterior": totais([live for live in lives if anterior <= live["data"] < inicio]),
        }
    return {**lista, "periodos": periodos, "atualizado_em": timezone.now()}
