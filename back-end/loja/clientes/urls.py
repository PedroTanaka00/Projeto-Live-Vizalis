from django.urls import path

from . import api

urlpatterns = [
    path("customers", api.clientes, name="clientes"),
    path("customers/search", api.pesquisar, name="clientes-busca"),
    path("customers/<uuid:pk>", api.detalhes, name="cliente"),
    path("customers/<uuid:pk>/bling", api.associar, name="cliente-contato"),
    path("customer-links", api.vincular, name="cliente-vinculo"),
    path("customer-links/resolve", api.resolver, name="clientes-resolver"),
    path("customer-links/unlink", api.remover, name="cliente-desvincular"),
    path("customer-links/<str:perfil>", api.remover, name="cliente-remover-perfil"),
    path("bling/contacts", api.bling, name="bling-contatos"),
]
