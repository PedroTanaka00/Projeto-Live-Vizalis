import json
from datetime import timedelta
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from django.test import Client, TestCase, override_settings
from django.utils import timezone

from contas.models import Usuario
from infra import fila
from infra.models import Atividade
from loja.integracoes import bling, leituras
from loja.integracoes.http import Resposta
from loja.models import ConexaoBling, Configuracao, Pedido


def provedor(host, metodo, caminho, headers, corpo=None, timeout=9):
    caminho_url = urlsplit(caminho)
    rota = caminho_url.path.removeprefix("/Api/v3")
    if host == "generativelanguage.googleapis.com":
        assert metodo == "POST"
        assert headers["x-goog-api-key"] == "chave-google-teste"
        return Resposta(
            200,
            {
                "candidates": [
                    {
                        "content": {
                            "parts": [{"text": json.dumps({"codigo": "VZ123", "quantidade": 2})}]
                        }
                    }
                ]
            },
        )
    assert host == "api.bling.com.br"
    if rota == "/oauth/token":
        assert metodo == "POST" and headers["enable-jwt"] == "1"
        assert headers["Authorization"].startswith("Basic ")
        grant = parse_qs(corpo.decode())["grant_type"][0]
        novo = grant == "refresh_token"
        return Resposta(
            200,
            {
                "access_token": "acesso-rotacionado" if novo else "acesso-privado",
                "refresh_token": "renovado-privado" if novo else "refresh-privado",
                "expires_in": 7200,
            },
        )
    if rota == "/oauth/revoke":
        assert metodo == "POST"
        return Resposta(204, {})
    assert metodo == "GET" and headers["Authorization"].startswith("Bearer ")
    if rota == "/produtos":
        assert parse_qs(caminho_url.query)["codigo"] == ["VZ77"]
    if rota == "/estoques/saldos":
        assert parse_qs(caminho_url.query)["idsProdutos[]"] == ["17"]
    return Resposta(
        200,
        {
            "data": {
                "/empresas/me/dados-basicos": {"id": 123, "nome": "empresa-privada"},
                "/contatos": [{"id": 5, "nome": "cliente-privado"}],
                "/produtos": [{"id": 17, "nome": "Peça", "codigo": "VZ77"}],
                "/estoques/saldos": [{"produto": {"id": 17}, "saldoVirtualTotal": 0}],
                "/situacoes/modulos": [{"id": 34, "nome": "Pedidos de Venda"}],
                "/situacoes/modulos/34": [
                    {"id": 9, "nome": "Em aberto"},
                    {"id": 12, "nome": "Atendido"},
                ],
            }[rota]
        },
    )


@override_settings(
    PUBLIC_URL="http://testserver",
    BLING_REDIRECT_URI="",
    BLING_CLIENT_ID="id-exemplo",
    BLING_CLIENT_SECRET="segredo-bling",
    GEMINI_API_KEY="chave-google-teste",
    GEMINI_MODEL="gemini-3.1-flash-lite",
)
class Integracoes(TestCase):
    def setUp(self):
        self.admin = Usuario.objects.create_user("admin@example.com", is_active=True, papel="admin")
        self.client.force_login(self.admin)
        self.membro = Client()
        self.membro.force_login(
            Usuario.objects.create_user("equipe@example.com", is_active=True, papel="equipe")
        )
        patcher = patch("loja.integracoes.http.chamar", side_effect=provedor)
        self.chamar = patcher.start()
        self.addCleanup(patcher.stop)
        pausa = patch("loja.integracoes.bling.time.sleep")
        self.pausa = pausa.start()
        self.addCleanup(pausa.stop)

    def post(self, rota, body=None, cliente=None):
        return (cliente or self.client).post(
            "/api/v1/" + rota, body or {}, content_type="application/json"
        )

    def status(self, cliente=None):
        return (cliente or self.client).get("/api/v1/settings").json()["data"]

    def iniciar(self):
        r = self.post("bling/authorization")
        self.assertEqual(r.status_code, 200)
        url = urlsplit(r.json()["data"]["url"])
        self.assertEqual(url.hostname, "www.bling.com.br")
        self.assertNotIn("segredo-bling", r.content.decode())
        return parse_qs(url.query)["state"][0]

    def callback(self, state, cliente=None, code="teste"):
        return (cliente or self.client).get(bling.CALLBACK, {"state": state, "code": code})

    def conectar(self):
        r = self.callback(self.iniciar())
        self.assertEqual(r.url, "/configuracoes.html?bling=conectado#bling")
        self.assertTrue(self.status()["bling"]["conectado"])

    def aprovar(self):
        self.conectar()
        for etapa in leituras.ETAPAS:
            r = self.post("bling/tests/" + etapa, {"codigo": "VZ77"})
            self.assertEqual(r.status_code, 200, r.content)
        self.assertTrue(self.status()["validada"])
        self.assertEqual(self.post("settings/automatic-mode").status_code, 200)

    @override_settings(BLING_CLIENT_ID="", GEMINI_API_KEY="")
    def test_sem_chaves_nao_chama_provedores(self):
        self.assertFalse(self.status()["bling"]["configurado"])
        self.assertEqual(self.post("bling/authorization").status_code, 409)
        self.assertEqual(self.post("gemini/test").status_code, 409)
        self.assertEqual(self.post("settings/automatic-mode").status_code, 409)
        self.chamar.assert_not_called()

    def test_permissoes_e_csrf(self):
        anon = Client()
        pendente = Client()
        pendente.force_login(Usuario.objects.create_user("pendente@example.com"))
        self.assertEqual(anon.get("/api/v1/settings").status_code, 401)
        self.assertEqual(pendente.get("/api/v1/settings").status_code, 403)
        for rota in (
            "bling/authorization",
            "bling/disconnect",
            "bling/tests/produtos",
            "settings/sales-status",
            "settings/automatic-mode",
            "settings/test-mode",
            "gemini/test",
        ):
            self.assertEqual(self.post(rota, cliente=self.membro).status_code, 403)
            self.assertEqual(self.post(rota, cliente=anon).status_code, 401)
        c = Client(enforce_csrf_checks=True)
        c.force_login(self.admin)
        self.assertEqual(self.post("bling/authorization", cliente=c).status_code, 403)
        self.chamar.assert_not_called()

    def test_estado_temporario_uso_unico_e_sessao(self):
        estado = self.iniciar()
        c = ConexaoBling.objects.get()
        self.assertNotIn(estado, c.estado_oauth_hash)
        segunda = Client()
        segunda.force_login(self.admin)
        self.assertIn("invalido", self.callback(estado, segunda).url)
        self.assertIn("invalido", self.callback("errado").url)
        self.chamar.assert_not_called()
        self.assertIn("conectado", self.callback(estado).url)
        self.assertIn("invalido", self.callback(estado).url)
        self.chamar.assert_called_once()
        c.refresh_from_db()
        self.assertNotIn(b"acesso-privado", bytes(c.tokens_cifrados))
        self.assertNotIn(b"refresh-privado", bytes(c.tokens_cifrados))
        self.assertEqual(bling._tokens(c)["acesso"], "acesso-privado")
        self.assertFalse(c.estado_oauth_hash)

    def test_expirado_e_cancelado(self):
        estado = self.iniciar()
        ConexaoBling.objects.update(estado_expira_em=timezone.now() - timedelta(seconds=2))
        self.assertIn("invalido", self.callback(estado).url)
        estado = self.iniciar()
        self.assertIn("negado", self.callback(estado, code="").url)
        self.assertIn("invalido", self.callback(estado).url)
        self.chamar.assert_not_called()

    @override_settings(BLING_ORDER_WRITES_ENABLED=True)
    def test_somente_padrao_exige_consulta_real_de_pedidos_e_ativacao(self):
        self.conectar()
        for etapa in leituras.ETAPAS[:-1]:
            self.assertEqual(self.post("bling/tests/" + etapa, {"codigo": "VZ77"}).status_code, 200)
        self.chamar.side_effect = [Resposta(403, {}), Resposta(200, {"data": []})]
        r = self.post("bling/tests/situacoes")
        self.assertEqual(r.status_code, 200)
        consulta = self.chamar.call_args.args
        self.assertEqual(consulta[1], "GET")
        self.assertEqual(urlsplit(consulta[2]).path, "/Api/v3/pedidos/vendas")
        self.assertIn("numerosLojas[]", parse_qs(urlsplit(consulta[2]).query))
        status = self.status()
        self.assertTrue(status["validada"])
        self.assertFalse(status["envio_habilitado"])
        self.assertTrue(status["bling"]["testes"]["situacoes"]["pedidos_padrao"])
        self.assertEqual(self.post("settings/sales-status", {"id": "9"}).status_code, 409)
        self.assertEqual(self.post("settings/automatic-mode").status_code, 200)
        self.assertTrue(self.status()["envio_habilitado"])
        self.assertFalse(Pedido.objects.exists())

    def test_situacao_personalizada_e_indisponibilidade_nao_usam_padrao(self):
        self.aprovar()
        self.post("settings/sales-status", {"id": "9"})
        self.chamar.reset_mock()
        self.chamar.side_effect = [Resposta(403, {})]
        self.assertNotEqual(self.post("bling/tests/situacoes").status_code, 200)
        self.assertEqual(self.chamar.call_count, 1)
        self.assertEqual(self.status()["bling"]["situacao"], "9")
        self.assertFalse(self.status()["validada"])
        Configuracao.objects.update(situacao_bling=None)
        self.chamar.side_effect = [Resposta(503, {})]
        self.assertNotEqual(self.post("bling/tests/situacoes").status_code, 200)
        self.assertEqual(self.chamar.call_count, 2)

    def test_pedidos_recusados_ou_filtro_ignorado_bloqueiam_ativacao(self):
        self.aprovar()
        for resposta in [Resposta(403, {}), Resposta(200, {"data": [{"id": 4}]})]:
            self.chamar.side_effect = [Resposta(403, {}), resposta]
            self.assertNotEqual(self.post("bling/tests/situacoes").status_code, 200)
            self.assertFalse(self.status()["validada"])
            self.assertEqual(self.post("settings/automatic-mode").status_code, 409)

    @override_settings(BLING_ORDER_WRITES_ENABLED=True)
    def test_diagnostico_da_fila_nao_ativa_envio_nem_troca_conexao(self):
        self.aprovar()
        self.post("settings/test-mode")
        c = ConexaoBling.objects.get()
        self.chamar.reset_mock()
        self.chamar.side_effect = [Resposta(403, {}), Resposta(200, {"data": []})]
        for conexao, estado in [
            ("outra", "falhou"),
            (str(c.autorizacao), "falhou"),
            (str(c.autorizacao), "concluida"),
        ]:
            t = fila.enfileirar("verificar_pedidos_bling", parametros={"conexao": conexao})
            self.assertTrue(fila.executar_uma())
            t.refresh_from_db()
            self.assertEqual(t.estado, estado)
            self.assertEqual(self.status()["modo"], "teste")
            self.assertFalse(self.status()["envio_habilitado"])
        self.assertEqual(self.chamar.call_count, 2)
        self.assertTrue(t.resultado["validada"])
        self.assertTrue(t.resultado["escrita_liberada"])
        self.assertFalse(Pedido.objects.exists())

    def test_validacao_modo_e_desconexao(self):
        self.aprovar()
        self.assertTrue(self.pausa.called)
        self.assertEqual(self.status()["modo"], "automatico")
        self.assertFalse(self.status()["envio_habilitado"])
        for args, kwargs in self.chamar.call_args_list:
            if args[0] == "api.bling.com.br" and args[1] != "GET":
                self.assertEqual(args[2], "/Api/v3/oauth/token")
        self.assertFalse(Pedido.objects.exists())
        self.assertEqual(self.post("settings/sales-status", {"id": "504"}).status_code, 409)
        self.assertEqual(self.post("settings/sales-status", {"id": "9"}).status_code, 200)
        self.assertEqual(self.status()["bling"]["situacao"], "9")
        self.assertEqual(self.status()["modo"], "teste")
        self.post("settings/automatic-mode")
        self.post("settings/test-mode")
        self.assertEqual(self.status()["modo"], "teste")
        self.assertEqual(self.post("bling/disconnect").status_code, 200)
        self.assertIsNone(ConexaoBling.objects.get().tokens_cifrados)
        self.assertEqual(self.status()["bling"]["testes"], {})
        self.assertFalse(self.status()["validada"])

    def test_invalida_saldo_com_novo_produto_e_recusa_saldo_de_outro(self):
        self.aprovar()
        self.post("bling/tests/produtos", {"codigo": "VZ77"})
        self.assertNotIn("estoque", self.status()["bling"]["testes"])
        self.assertEqual(self.post("bling/tests/estoque", {"codigo": "OUTRO"}).status_code, 409)
        self.assertEqual(self.post("settings/automatic-mode").status_code, 409)
        self.chamar.side_effect = None
        self.chamar.return_value = Resposta(
            200, {"data": [{"produto": {"id": 15}, "saldoVirtualTotal": 10}]}
        )
        self.assertEqual(self.post("bling/tests/estoque", {"codigo": "VZ77"}).status_code, 502)

    def test_falhas_inutilizam_aprovacao_e_nao_vazam(self):
        self.aprovar()
        self.chamar.side_effect = None
        self.chamar.return_value = Resposta(500, {"error": "conteudo-privado"})
        r = self.post("bling/tests/clientes")
        self.assertEqual(r.status_code, 503)
        self.assertEqual(self.status()["modo"], "teste")
        self.assertFalse(self.status()["validada"])
        s = str(self.status()) + str(r.json()) + str(list(Atividade.objects.values()))
        for valor in [
            "conteudo-privado",
            "cliente-privado",
            "empresa-privada",
            "segredo-bling",
            "acesso-privado",
            "refresh-privado",
        ]:
            self.assertNotIn(valor, s)

    def test_renovacao_automatica_e_401(self):
        self.conectar()
        ConexaoBling.objects.update(expira_em=timezone.now())
        self.assertEqual(self.post("bling/tests/clientes").status_code, 200)
        self.assertEqual(bling._tokens(ConexaoBling.objects.get())["refresh"], "renovado-privado")
        self.chamar.side_effect = [
            Resposta(401, {}),
            Resposta(200, {"access_token": "novo", "refresh_token": "atual", "expires_in": 1200}),
            Resposta(200, {"data": []}),
        ]
        self.assertEqual(self.post("bling/tests/clientes").status_code, 200)
        self.assertEqual(self.chamar.call_args.args[3]["Authorization"], "Bearer novo")

    def test_renovacao_rejeitada_remove_tokens(self):
        self.aprovar()
        self.chamar.side_effect = [Resposta(401, {}), Resposta(400, {"error": "invalid_grant"})]
        self.assertEqual(self.post("bling/tests/clientes").status_code, 409)
        self.assertFalse(self.status()["bling"]["conectado"])
        self.assertFalse(self.status()["validada"])
        self.assertFalse(Configuracao.objects.get().testes)

    def test_tres_tentativas_e_respeita_espera(self):
        self.conectar()
        self.chamar.reset_mock()
        self.chamar.side_effect = [Resposta(429, {}), Resposta(429, {}), Resposta(429, {})]
        self.assertEqual(self.post("bling/tests/clientes").status_code, 429)
        self.assertEqual(self.chamar.call_count, 3)
        self.assertEqual(self.post("bling/tests/clientes").status_code, 429)
        self.assertEqual(self.chamar.call_count, 3)

    def test_nao_expoe_dados_e_credenciais_para_equipe(self):
        self.aprovar()
        self.post("gemini/test")
        dados = self.status(self.membro)
        self.assertNotIn("VZ77", str(dados))
        self.assertNotIn("assinatura", str(dados))
        linhas = self.membro.get("/api/v1/operation-logs").json()["data"]
        self.assertLessEqual(len(linhas), 30)
        self.assertNotIn("admin@example.com", str(linhas))
        self.assertNotIn("chave-google-teste", str(self.status()))
        self.assertNotIn("segredo-bling", str(self.status()))

    def test_gemini_direto_e_validacao_de_resposta(self):
        r = self.post("gemini/test", {"texto": "conteudo-nao-autorizado"})
        self.assertEqual(r.status_code, 200)
        args = self.chamar.call_args.args
        self.assertNotIn(b"conteudo-nao-autorizado", args[4])
        self.assertNotIn("chave-google-teste", args[2])
        self.assertIn("responseSchema", json.loads(args[4])["generationConfig"])
        self.assertTrue(self.status()["gemini"]["teste"]["ok"])
        self.chamar.side_effect = [Resposta(200, {"candidates": []}), Resposta(429, {})]
        self.assertEqual(self.post("gemini/test").status_code, 502)
        self.assertFalse(self.status()["gemini"]["teste"]["ok"])
        self.assertEqual(self.post("gemini/test").status_code, 429)
        with override_settings(GEMINI_API_KEY="outra"):
            self.assertEqual(self.status()["gemini"]["teste"], {})

    def test_mudanca_do_aplicativo_invalida_modo(self):
        self.aprovar()
        with override_settings(BLING_CLIENT_ID="outro"):
            self.assertEqual(self.status()["modo"], "teste")
            self.assertFalse(self.status()["bling"]["conectado"])
            self.assertEqual(self.post("settings/automatic-mode").status_code, 409)

    def test_nunca_retorna_o_erro_do_provedor_no_callback(self):
        estado = self.iniciar()
        self.chamar.side_effect = [Resposta(400, {"error": "corpo-privado"})]
        r = self.callback(estado)
        self.assertIn("falha", r.url)
        self.assertNotIn("corpo-privado", r.url)
        self.assertIn("invalido", self.callback(estado).url)
