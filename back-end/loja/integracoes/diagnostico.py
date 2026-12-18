from django.conf import settings
from django.utils import timezone

from infra import fila
from infra.models import Atividade

from . import bling, leituras
from .api import alterar, invalidar
from .http import Falha


def verificar_pedidos(tarefa):
    """Diagnóstico administrativo da conexão instalada. Nunca ativa o modo de envio."""
    with alterar() as (cfg, c):
        if (
            tarefa.solicitante_id is not None
            or tarefa.live_id is not None
            or not bling.conectado(c)
            or tarefa.parametros.get("conexao") != str(c.autorizacao)
            or cfg.modo != "teste"
            or cfg.situacao_bling is not None
        ):
            raise fila.Interrompida("CONFIGURACAO_ALTERADA")
        try:
            dados = leituras.pedidos_padrao(c)
        except Falha as exc:
            # Persistir uma eventual renovação OAuth mesmo se o GET for recusado.
            erro = exc.codigo
            invalidar(cfg, not bling.conectado(c))
            dados = {"ok": False, "mensagem": str(exc)}
        else:
            erro = ""
            dados["ok"] = True
        if bling.conectado(c):
            cfg.testes["situacoes"] = {**dados, "hora": timezone.now().isoformat()}
            cfg.validada = leituras.aprovados(cfg)
        fila.registrar(tarefa, Atividade.Acao.BLING_SITUACOES, erro)
    if erro:
        raise fila.Interrompida(erro)
    return {"validada": cfg.validada, "escrita_liberada": settings.BLING_ORDER_WRITES_ENABLED}
