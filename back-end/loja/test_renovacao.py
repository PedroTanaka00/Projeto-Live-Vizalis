from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from unittest.mock import patch

from django.db import connections
from django.test import TransactionTestCase, override_settings
from django.utils import timezone

from loja.integracoes import bling
from loja.integracoes.api import alterar
from loja.models import Configuracao
from loja.test_integracoes import provedor


@override_settings(
    PUBLIC_URL="http://testserver",
    BLING_REDIRECT_URI="",
    BLING_CLIENT_ID="id-exemplo",
    BLING_CLIENT_SECRET="segredo-bling",
)
class TesteRenovacao(TransactionTestCase):
    def test_apenas_um_refresh_para_duas_consultas(self):
        Configuracao.objects.get_or_create(pk=1)
        inicio = Barrier(2, timeout=20)
        with alterar() as (_, c):
            bling._guardar(
                c, {"access_token": "teste", "refresh_token": "anterior", "expires_in": 60}
            )
            c.expira_em = timezone.now() - timedelta(seconds=1)

        def ler():
            try:
                inicio.wait()
                with alterar() as (_, conexao):
                    return bling.consultar(conexao, "/contatos")
            finally:
                connections.close_all()

        with patch("loja.integracoes.http.chamar", side_effect=provedor) as chamar:
            with ThreadPoolExecutor(max_workers=2) as executor:
                a, b = executor.submit(ler), executor.submit(ler)
                self.assertEqual(a.result(), b.result())
        self.assertEqual([c.args[1] for c in chamar.call_args_list], ["POST", "GET", "GET"])
        self.assertEqual(
            chamar.call_args_list[-1].args[3]["Authorization"], "Bearer acesso-rotacionado"
        )
