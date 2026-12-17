from unittest import TestCase
from unittest.mock import Mock, patch

from render_start import ambiente, executar


class PublicacaoRender(TestCase):
    configuracao = {
        "RENDER_EXTERNAL_HOSTNAME": "vizalis-qa.onrender.com",
        "PORT": "10000",
        "DJANGO_SECRET_KEY": "teste",
        "VIZALIS_FIELD_KEY": "teste",
        "DATABASE_URL": "postgresql://localhost/teste",
        "BLING_ORDER_WRITES_ENABLED": "false",
    }

    def test_origem_publica_e_modo_producao(self):
        env = ambiente(
            {
                **self.configuracao,
                "DJANGO_ALLOWED_HOSTS": "*",
                "DJANGO_SETTINGS_MODULE": "config.settings.development",
            }
        )
        self.assertEqual(env["DJANGO_ALLOWED_HOSTS"], "vizalis-qa.onrender.com")
        self.assertEqual(env["VIZALIS_PUBLIC_URL"], "https://vizalis-qa.onrender.com")
        self.assertEqual(env["DJANGO_CSRF_TRUSTED_ORIGINS"], env["VIZALIS_PUBLIC_URL"])
        self.assertEqual(env["DJANGO_SETTINGS_MODULE"], "config.settings.production")
        self.assertEqual(env["PORT"], "10000")
        self.assertEqual(env["BLING_ORDER_WRITES_ENABLED"], "false")

    def test_exige_host_e_segredos(self):
        for host in ("", "*", "teste.onrender.com.exemplo.org", "https://foo.onrender.com"):
            with self.assertRaises(SystemExit):
                ambiente({**self.configuracao, "RENDER_EXTERNAL_HOSTNAME": host})
        for chave in ("DATABASE_URL", "VIZALIS_FIELD_KEY", "DJANGO_SECRET_KEY"):
            with self.assertRaises(SystemExit):
                ambiente({**self.configuracao, chave: ""})

    @patch("render_start.signal.signal")
    @patch("render_start.subprocess.run")
    @patch("render_start.subprocess.Popen")
    @patch("render_start.Event")
    def test_falha_do_worker_encerra_a_web(self, evento, abrir, checar, sinal):
        worker, web = Mock(), Mock()
        worker.poll.return_value = 1
        web.poll.return_value = None
        abrir.side_effect = [worker, web]
        evento.return_value.is_set.return_value = False
        evento.return_value.wait.return_value = False
        with patch.dict("os.environ", self.configuracao, clear=True), self.assertRaises(SystemExit):
            executar()
        self.assertIn("--check", checar.call_args.args[0])
        self.assertIn("worker", abrir.call_args_list[0].args[0])
        web.terminate.assert_called_once()
        worker.wait.assert_called_once()
