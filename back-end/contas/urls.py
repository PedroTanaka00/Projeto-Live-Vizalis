from django.urls import path

from . import api

urlpatterns = [
    path("auth/inicial", api.cadastro_inicial, name="contas_cadastro_inicial"),
    path("auth/cadastro", api.cadastro, name="contas_cadastro"),
    path("auth/login", api.entrar, name="contas_entrar"),
    path("auth/logout", api.sair, name="contas_sair"),
    path("auth/recuperar-senha", api.recuperar, name="contas_recuperar"),
    path("auth/redefinir-senha", api.redefinir, name="contas_redefinir"),
    path("auth/alterar-senha", api.alterar_senha, name="contas_alterar_senha"),
    path("me", api.eu, name="contas_eu"),
    path("admin/team", api.equipe, name="contas_equipe"),
    path("admin/team/<uuid:pk>/staff-access", api.acesso, name="contas_acesso"),
    path("admin/atividades", api.atividades, name="contas_atividades"),
]
