from django.urls import path

from . import api

urlpatterns = [
    path("settings", api.configuracoes, name="configuracoes_api"),
    path("settings/test-mode", api.modo, {"automatico": False}, name="modo_teste"),
    path("settings/automatic-mode", api.modo, {"automatico": True}, name="modo_automatico"),
    path("settings/sales-status", api.situacao, name="situacao_venda"),
    path("bling/status", api.status, name="bling_status"),
    path("bling/authorization", api.iniciar, name="bling_autorizar"),
    path("bling/disconnect", api.desconectar, name="bling_desconectar"),
    path("bling/tests/<str:etapa>", api.teste, name="bling_teste"),
    path("gemini/test", api.teste_gemini, name="gemini_teste"),
    path("operation-logs", api.atividades, name="atividades_integracoes"),
]
