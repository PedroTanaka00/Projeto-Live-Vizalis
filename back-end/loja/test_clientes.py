from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from django.db import connections
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.utils import timezone

from contas.models import Usuario
from infra.models import Atividade
from infra.segredos import decifrar
from loja.integracoes import bling
from loja.integracoes.api import alterar
from loja.integracoes.http import Resposta
from loja.models import Cliente, ItemPedido, Live, Pedido, PerfilInstagram

BASE = "/api/v1/"
CLIENTES = BASE + "customers"
VINCULOS = BASE + "customer-links"
CONTATOS = BASE + "bling/contacts"


@override_settings(
    PUBLIC_URL="http://testserver",
    BLING_REDIRECT_URI="",
    BLING_CLIENT_ID="app-qa",
    BLING_CLIENT_SECRET="teste",
)
class Clientes(TestCase):
    def setUp(self):
        self.usuario = Usuario.objects.create_user(
            "equipe@example.com", is_active=True, papel="equipe"
        )
        self.client.force_login(self.usuario)
        transporte = patch(
            "loja.integracoes.http.chamar", side_effect=AssertionError("Consulta inesperada")
        )
        self.http = transporte.start()
        self.addCleanup(transporte.stop)
        self.enterContext(patch("loja.integracoes.bling.time.sleep"))

    def enviar(self, url, dados, metodo="post", status=200):
        r = getattr(self.client, metodo)(url, dados, content_type="application/json")
        self.assertEqual(r.status_code, status, r.content)
        self.assertEqual(r["Cache-Control"], "no-store")
        return r.json()["error" if status >= 400 else "data"]

    def vincular(self, perfil="perfil.teste", **dados):
        return self.enviar(VINCULOS, {"perfil": perfil, **dados})

    def test_acesso_e_csrf(self):
        publico = Client()
        for rota in (CLIENTES, CONTATOS, VINCULOS):
            self.assertEqual(publico.get(rota).status_code, 401)
        publico.force_login(Usuario.objects.create_user("pendente@example.com", papel="pendente"))
        self.assertEqual(publico.get(CLIENTES).status_code, 403)
        self.assertEqual(publico.post(VINCULOS).status_code, 403)
        protegido = Client(enforce_csrf_checks=True)
        protegido.force_login(self.usuario)
        self.assertEqual(
            protegido.post(
                CLIENTES, {"nome": "Teste"}, content_type="application/json"
            ).status_code,
            403,
        )
        self.assertFalse(Cliente.objects.exists())

    def test_entrada_invalida(self):
        for dados in [
            {},
            {"nome": "  "},
            {"nome": "A" * 161},
            {"nome": "Teste", "documento": "1"},
            {"nome": "A", "contato": "1"},
            {"contato": "../"},
            {"nome": {}},
            {"nome": "\0"},
        ]:
            self.enviar(CLIENTES, dados, status=400)
        for perfil in ("", "@", "a b", "x/y", "@@a", "a..b", "a.", "a" * 31, None):
            self.enviar(VINCULOS, {"perfil": perfil, "nome": "Novo"}, status=400)
        self.enviar(VINCULOS, {"perfil": "perfil", "cliente": "-"}, status=400)
        self.enviar(VINCULOS + "/resolve", {"perfis": ["teste"] * 51}, status=400)
        self.assertFalse(Cliente.objects.exists())

    def test_equipe_compartilha_busca_perfis_e_resolucao(self):
        c = self.vincular(" @TEste_F.1 ", nome="  Amélia   QA ")
        self.assertEqual(c["nome"], "Amélia QA")
        self.assertEqual(c["perfis"], ["teste_f.1"])
        self.vincular("outro", cliente=c["id"])
        self.vincular("@Outro", cliente=c["id"])
        self.client.force_login(
            Usuario.objects.create_user("admin@example.com", is_active=True, papel="admin")
        )
        for termo in ("@TESTE_f", "amelia", "outro"):
            lista = self.enviar(CLIENTES + "/search", {"q": termo})
            self.assertEqual(lista["total"], 1)
            self.assertEqual(lista["itens"][0]["perfis"], ["outro", "teste_f.1"])
        r = self.enviar(VINCULOS + "/resolve", {"perfis": ["@OUTRO", "teste_f.1", "faltou"]})
        self.assertEqual(r["outro"]["id"], c["id"])
        self.assertEqual(r["outro"], r["teste_f.1"])
        self.assertNotIn("faltou", r)
        self.assertNotIn("documento", r["outro"])
        self.assertEqual(Atividade.objects.filter(acao="cliente.vinculo").count(), 2)

    def test_cadastro_edicao_concorrente_e_exclusao(self):
        c = self.enviar(CLIENTES, {"nome": "Teste"})
        rota = CLIENTES + "/" + c["id"]
        edicao = {"nome": "Novo Nome", "versao": c["versao"]}
        atualizado = self.enviar(rota, edicao, "patch")
        self.enviar(rota, edicao, "patch", 409)
        self.assertEqual(self.client.get(rota).json()["data"]["nome"], "Novo Nome")
        v = self.vincular(cliente=c["id"])
        self.enviar(rota, {"versao": atualizado["versao"]}, "delete", 409)
        self.enviar(
            VINCULOS + "/perfil.teste", {"vinculo": v["vinculos"]["perfil.teste"]}, "delete"
        )
        self.enviar(rota, {"versao": atualizado["versao"]}, "delete")
        self.assertEqual(self.client.get(rota).status_code, 404)

    def test_transferencia_confirmada_rollback_e_vinculo_desatualizado(self):
        c = self.vincular(nome="Anterior")
        dados = {"perfil": "PERFIL.teste", "nome": "Nova"}
        conflito = self.enviar(VINCULOS, dados, status=409)
        self.assertEqual(conflito["code"], "CONFIRMAR_TRANSFERENCIA")
        anterior = conflito["vinculo"]["id"]
        self.assertEqual(anterior, c["vinculos"]["perfil.teste"])
        self.assertEqual(Cliente.objects.count(), 1)
        novo = self.enviar(VINCULOS, {**dados, "anterior": anterior})
        self.assertNotEqual(anterior, novo["vinculos"]["perfil.teste"])
        self.enviar(VINCULOS, {**dados, "anterior": anterior}, status=409)
        self.enviar(VINCULOS + "/perfil.teste", {"vinculo": anterior}, "delete", 409)
        self.assertEqual(Cliente.objects.count(), 2)
        self.assertEqual(PerfilInstagram.objects.get().cliente.nome, "Nova")
        self.assertEqual(Atividade.objects.filter(acao="cliente.transferencia").count(), 1)

    def test_paginacao_local(self):
        for n in range(21):
            Cliente.objects.create(nome=f"Teste {n:02d}")
        pagina = self.client.get(CLIENTES, {"pagina": 2}).json()["data"]
        self.assertEqual(pagina["total"], 21)
        self.assertEqual(pagina["itens"][0]["nome"], "Teste 20")

    def pedido(self, n, **campos):
        live = Live.objects.create(
            titulo="Live " + str(n),
            data=f"2026-01-{n:02d}",
            criador=self.usuario,
            estado="conferencia",
        )
        pedido = Pedido.objects.create(
            live=live, grupo="teste", chave_idempotencia=str(n), **campos
        )
        ItemPedido.objects.create(
            pedido=pedido,
            perfil="@Perfil.Teste",
            primeira_sequencia=1,
            codigo="A",
            manual=True,
            quantidade=2,
            alocada=2,
            estado="atendido",
            produto_bling=22,
            preco=10,
        )
        return pedido

    def test_pendentes_ultima_live_e_protecao_do_historico(self):
        aberto = self.pedido(1, excecoes=["cliente_nao_identificada", "revisar_variacao"])
        espera = self.pedido(2, estado="espera")
        travado = self.pedido(3)
        travado.itens.update(bloqueado=True)
        anterior = Cliente.objects.create(nome="Histórico")
        enviado = self.pedido(
            4, estado="enviado", cliente=anterior, pedido_bling=3, enviado_em=timezone.now()
        )
        enviando = self.pedido(5, estado="enviando")
        itens = list(ItemPedido.objects.values())

        def pendentes():
            return self.enviar(CLIENTES + "/search", {"aba": "pendentes", "q": "@PERFIL"})

        self.assertEqual(pendentes()["itens"], [{"perfil": "perfil.teste", "live": "Live 2"}])
        c = self.vincular(nome="Nome local")
        self.assertEqual(pendentes()["total"], 0)
        for p in (aberto, espera, travado, enviado, enviando):
            p.refresh_from_db()
        self.assertEqual(aberto.excecoes, ["revisar_variacao", "cliente_sem_bling"])
        self.assertEqual(espera.estado, "espera")
        self.assertIsNone(travado.cliente)
        self.assertIsNone(enviando.cliente)
        self.assertEqual(enviado.cliente, anterior)
        self.enviar(
            VINCULOS + "/unlink",
            {"perfil": "@perfil.teste", "vinculo": c["vinculos"]["perfil.teste"]},
            "delete",
        )
        aberto.refresh_from_db()
        self.assertEqual(aberto.excecoes, ["revisar_variacao", "cliente_nao_identificada"])
        self.assertIsNone(aberto.cliente)
        self.assertEqual(pendentes()["total"], 1)
        self.assertEqual(itens, list(ItemPedido.objects.values()))

    def test_vinculo_preserva_live_concluida_e_arquivada(self):
        final = self.pedido(1)
        arquivo = self.pedido(2)
        Live.objects.filter(pk=final.live_id).update(estado="concluida")
        Live.objects.filter(pk=arquivo.live_id).update(arquivada_em=timezone.now())
        self.assertEqual(self.enviar(CLIENTES + "/search", {"aba": "pendentes"})["total"], 0)
        self.vincular(nome="Equipe")
        self.assertFalse(Pedido.objects.filter(cliente__isnull=False).exists())

    def conectar(self):
        with alterar() as (_, c):
            bling._guardar(
                c, {"access_token": "temporario", "refresh_token": "teste", "expires_in": 3600}
            )

        def responder(host, metodo, caminho, headers, corpo=None, timeout=9):
            self.assertEqual(metodo, "GET")
            contato = {"id": 5, "nome": "Oficial", "numeroDocumento": "123.456.789-01"}
            return Resposta(
                200, {"data": contato if caminho.endswith("/contatos/5") else [contato]}
            )

        self.http.side_effect = responder

    def test_bling_desconectado_nome_continua_disponivel(self):
        self.enviar(CONTATOS, {"q": "Nome"}, status=409)
        self.enviar(CLIENTES, {"contato": 5}, status=409)
        self.assertFalse(Cliente.objects.exists())
        self.vincular(nome="Local")
        self.http.assert_not_called()

    def test_consulta_documento_protegido_e_reuso_do_id(self):
        self.conectar()
        self.enviar(CONTATOS, {"q": "123"}, status=400)
        for termo, chave, valor in [
            ("Nome", "pesquisa", "Nome"),
            ("123.456.789-01", "numeroDocumento", "12345678901"),
        ]:
            dados = self.enviar(CONTATOS, {"q": termo})
            self.assertEqual(dados["itens"][0]["documento"], "•••8901")
            self.assertEqual(parse_qs(urlsplit(self.http.call_args.args[2]).query)[chave], [valor])
        c = self.vincular(contato="5")
        self.assertEqual(c["id"], self.vincular("outro", contato=5)["id"])
        cliente = Cliente.objects.get()
        self.assertEqual(decifrar(cliente.documento_cifrado), "12345678901")
        self.assertNotIn(b"12345678901", bytes(cliente.documento_cifrado))
        self.assertNotIn("12345678901", cliente.documento_indice)
        lista = self.enviar(CLIENTES + "/search", {"q": "12345678901"})
        self.assertEqual(lista["total"], 1)
        self.assertNotIn("12345678901", str(lista))
        self.assertNotIn("Oficial", str(list(Atividade.objects.values())))

    def test_associar_contato_reavalia_somente_identidade(self):
        p = self.pedido(1, excecoes=["cliente_nao_identificada"])
        c = self.vincular(nome="Local")
        self.conectar()
        rota = CLIENTES + "/" + c["id"] + "/bling"
        dados = {"versao": c["versao"], "contato": "5"}
        oficial = self.enviar(rota, dados)
        self.assertEqual(oficial["nome"], "Oficial")
        p.refresh_from_db()
        self.assertEqual(p.estado, "valido")
        self.assertEqual(p.excecoes, [])
        outro = self.enviar(CLIENTES, {"nome": "Outro"})
        self.enviar(
            CLIENTES + "/" + outro["id"] + "/bling",
            {**dados, "versao": outro["versao"]},
            status=409,
        )

    def test_resposta_bling_inconsistente_nao_cria_cadastro(self):
        self.conectar()
        self.http.side_effect = None
        self.http.return_value = Resposta(200, {"data": {"nome": "Outro", "id": 9}})
        self.enviar(CLIENTES, {"contato": "5"}, status=502)
        self.assertFalse(Cliente.objects.exists())


class DisputaDePerfil(TransactionTestCase):
    def test_apenas_um_cadastro_quando_duas_pessoas_vinculam_o_mesmo_perfil(self):
        inicio = Barrier(2)
        pessoas = [
            Usuario.objects.create_user(f"equipe{n}@example.com", is_active=True, papel="equipe")
            for n in range(2)
        ]

        def disputar(n):
            try:
                client = Client()
                client.force_login(pessoas[n])
                inicio.wait(timeout=12)
                resposta = client.post(
                    VINCULOS,
                    {"perfil": "@simultaneo", "nome": f"Cadastro {n}"},
                    content_type="application/json",
                )
                return resposta.status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as executor:
            self.assertEqual(sorted(executor.map(disputar, range(2))), [200, 409])
        self.assertEqual(Cliente.objects.count(), 1)
        self.assertEqual(PerfilInstagram.objects.get().cliente, Cliente.objects.get())
        self.assertEqual(Atividade.objects.filter(acao="cliente.criada").count(), 1)
