from django.urls import path

from loja.conferencia import api as conferencia

from . import api

urlpatterns = [
    path("dashboard", api.dashboard, name="dashboard"),
    path("orders", api.pedidos, {"recurso": "orders"}, name="pedidos"),
    path("order-items", api.pedidos, {"recurso": "items"}, name="itens"),
    path("lives/<uuid:pk>/summary", api.resumo, name="live-resumo"),
    path("lives", api.lives, name="lives"),
    path("lives/<uuid:pk>", api.live, name="live"),
    path("lives/<uuid:pk>/prepare", api.preparar, name="live-preparar"),
    path("lives/<uuid:pk>/processing", api.processamento, name="live-processamento"),
    path("lives/<uuid:pk>/conference", conferencia.consultar, name="live-conferencia"),
    path("lives/<uuid:pk>/resolve", conferencia.recalcular, name="live-recalcular"),
    path("lives/<uuid:pk>/order-items", conferencia.adicionar, name="item-adicionar"),
    path("lives/<uuid:pk>/order-items/<uuid:item>", conferencia.modificar, name="item-modificar"),
    path(
        "lives/<uuid:pk>/order-items/<uuid:item>/resolve-duplicate",
        conferencia.duplicidade,
        name="item-duplicidade",
    ),
    path(
        "lives/<uuid:pk>/comments/<uuid:comentario>/resolve",
        conferencia.revisar,
        name="comentario-revisar",
    ),
    path("lives/<uuid:pk>/<str:recurso>", api.registros, name="live-registros"),
]
