from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from django.db import connections
from django.test import Client, TransactionTestCase, override_settings

from contas.models import Usuario
from contas.test_acesso import cadastro, post
from loja.models import Configuracao


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class TesteCadastrosSimultaneos(TransactionTestCase):
    def test_apenas_um_administrador_local(self):
        Configuracao.objects.get_or_create(pk=1)
        barreira = Barrier(2, timeout=20)

        def cadastrar(email):
            try:
                cliente = Client()
                barreira.wait()
                resposta = post(cliente, "auth/cadastro", cadastro(email))
                return resposta.json()["data"]["papel"]
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as executor:
            papeis = list(executor.map(cadastrar, ["a@example.com", "b@example.com"]))
        self.assertCountEqual(papeis, ["admin", "pendente"])
        self.assertEqual(Usuario.objects.filter(is_active=True).count(), 1)
