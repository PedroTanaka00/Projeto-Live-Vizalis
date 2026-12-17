import json
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from django.test import Client, TestCase, override_settings

from contas.models import Usuario
from infra import fila
from infra.models import Atividade, Tarefa
from loja.conferencia import catalogo
from loja.integracoes import bling
from loja.integracoes.api import alterar
from loja.integracoes.http import Resposta
from loja.models import Cliente, ItemPedido, Live, Pedido, PerfilInstagram


@override_settings(
    PUBLIC_URL="http://testserver",
    BLING_CLIENT_ID="app",
    BLING_CLIENT_SECRET="segredo",
    BLING_REDIRECT_URI="",
    GEMINI_API_KEY="qa-gemini",
    GEMINI_MODEL="gemini-3.1-flash-lite",
)
class Conferencia(TestCase):
    def setUp(self):
        self.usuario = Usuario.objects.create_user(
            "conferencia@example.com", is_active=True, papel="equipe"
        )
        self.client.force_login(self.usuario)
        self.live = Live.objects.create(
            criador=self.usuario, titulo="Teste", estado="conferencia", data="2026-12-16"
        )
        self.url = f"/api/v1/lives/{self.live.pk}/"
        self.cliente = Cliente.objects.create(nome="Cliente QA", contato_bling=32)
        for perfil in ["ana", "bia", "cris"]:
            PerfilInstagram.objects.create(cliente=self.cliente, perfil=perfil)
        self.produtos = [
            {"id": 1, "codigo": "A", "nome": "Brinco", "preco": "12.345"},
            {"id": 2, "codigo": "B", "nome": "Colar", "preco": 25},
            {"id": 3, "codigo": "C", "nome": "Anel", "formato": "V", "preco": 80},
        ]
        self.detalhe = {
            "id": 3,
            "variacoes": [
                {
                    "id": 31,
                    "nome": "Anel Azul",
                    "variacao": {"nome": "Cor:Azul;Tamanho:16"},
                    "preco": 30,
                },
                {
                    "id": 32,
                    "nome": "Anel Azul",
                    "variacao": {"nome": "Cor:Azul;Tamanho:116"},
                    "preco": 31,
                },
                {
                    "id": 33,
                    "nome": "Anel Lilás",
                    "variacao": {"nome": "Cor:Lilás", "produtoPai": {"cloneInfo": True}},
                },
            ],
        }
        self.saldos = [
            {"produto": {"id": 1}, "saldoVirtualTotal": 3.9, "saldoFisicoTotal": 14},
            {"produto": {"id": 2}, "saldoVirtualTotal": 0, "saldoFisicoTotal": 7},
            {"produto": {"id": 31}, "saldoFisicoTotal": 1},
            {"produto": {"id": 33}, "saldoVirtualTotal": 1},
        ]
        self.chamadas = []
        self.http = self.enterContext(
            patch("loja.integracoes.http.chamar", side_effect=self.provedor)
        )
        self.enterContext(patch("loja.integracoes.bling.time.sleep"))

    def conectar(self):
        with alterar() as (_, c):
            bling._guardar(
                c, {"access_token": "acesso", "refresh_token": "rotacao", "expires_in": 3600}
            )
            self.assertTrue(bling.conectado(c))

    def provedor(self, host, metodo, caminho, headers, corpo=None, timeout=9):
        self.assertEqual((host, metodo, corpo), ("api.bling.com.br", "GET", None))
        url = urlsplit(caminho)
        rota = url.path.removeprefix("/Api/v3")
        filtros = parse_qs(url.query)
        self.chamadas.append((rota, filtros))
        if rota == "/produtos":
            codigos = filtros.get("codigo") or filtros["codigos[]"]
            self.assertLessEqual(len(codigos), 40)
            dados = [p for p in self.produtos if p["codigo"] in codigos]
        elif rota == "/produtos/variacoes/3":
            dados = self.detalhe
        else:
            self.assertEqual(rota, "/estoques/saldos")
            ids = filtros["idsProdutos[]"]
            self.assertLessEqual(len(ids), 40)
            dados = [s for s in self.saldos if str(s["produto"]["id"]) in ids]
        return Resposta(200, {"data": dados})

    def ler(self):
        r = self.client.get(self.url + "conference")
        self.assertEqual(r.status_code, 200, r.content[:250])
        return r.json()["data"]

    def enviar(self, rota="resolve", metodo="post", status=200, **dados):
        self.live.refresh_from_db()
        dados.setdefault("versao", self.live.atualizado_em.isoformat())
        r = getattr(self.client, metodo)(self.url + rota, dados, content_type="application/json")
        self.assertEqual(r.status_code, status, r.content[:300])
        return r.json()["data" if status == 200 else "error"]

    def novo(self, perfil="ana", codigo="A", qtd=1, variacao="", **extra):
        return self.enviar(
            "order-items", perfil=perfil, codigo=codigo, quantidade=qtd, variacao=variacao, **extra
        )["item"]

    def executar(self, estado="concluida"):
        self.assertTrue(fila.executar_uma())
        t = Tarefa.objects.order_by("-criado_em").first()
        self.assertEqual(t.estado, estado, t.codigo_erro)
        return t

    def calcular(self):
        self.conectar()
        self.assertTrue(self.enviar()["processando"])
        self.executar()
        return self.ler()

    def test_disputa_ordem_parcial_grupos_e_recalculo(self):
        primeiro = self.novo("ana", "a", 2)
        self.novo("bia", "A", 2)
        self.novo("cris", "A", 2)
        self.novo("ana", "B")
        d = self.calcular()
        self.assertEqual(len(d["pedidos"]), 3)
        self.assertEqual(
            [(i["alocada"], i["posicao"], i["status"]) for i in d["itens"]],
            [(2, None, "atendido"), (1, 1, "parcial"), (0, 2, "espera"), (0, 1, "espera")],
        )
        self.assertEqual([i["saldo"] for i in d["itens"]], [3, 3, 3, 0])
        self.assertEqual(
            [(p["status"], p["total"]) for p in d["pedidos"]],
            [("valido", "24.70"), ("excecao", "0.00"), ("espera", "0.00")],
        )
        self.assertTrue(d["estoque_verificado_em"])
        self.assertEqual(len(self.chamadas), 2)
        self.enviar("order-items/" + primeiro, "patch", quantidade=1)
        self.assertTrue(self.ler()["processando"])
        self.enviar(status=409)
        self.executar()
        itens = self.ler()["itens"]
        self.assertEqual(
            [(i["seq"], i["alocada"], i["posicao"]) for i in itens],
            [(1, 1, None), (2, 2, None), (3, 0, 1), (4, 0, 1)],
        )
        self.assertEqual(itens[0]["id"], primeiro)
        self.assertTrue(itens[0]["manual"])

    def test_variacoes_precos_e_inexistentes(self):
        for perfil, variacao in [
            ("ana", "azul 16"),
            ("bia", "Azul"),
            ("cris", "lilas"),
            ("d", ""),
            ("e", "azul 116"),
        ]:
            self.novo(perfil, "C", variacao=variacao)
        self.novo("outra", "X")
        d = self.calcular()
        self.assertEqual(
            [(i["status"], i["produto"], i["preco"]) for i in d["itens"]],
            [
                ("atendido", "31", "30.00"),
                ("variacao", None, None),
                ("atendido", "33", "80.00"),
                ("variacao", None, None),
                ("espera", "32", "31.00"),
                ("nao_encontrado", None, None),
            ],
        )
        self.assertEqual(
            [r for r, _ in self.chamadas],
            ["/produtos", "/produtos/variacoes/3", "/estoques/saldos"],
        )
        self.assertEqual(d["itens"][4]["saldo"], 0)

    def test_sem_bling_ligacao_posterior_e_erro_nao_e_espera(self):
        self.novo()
        self.http.assert_not_called()
        self.assertEqual(self.ler()["itens"][0]["status"], "sem_bling")
        self.calcular()
        self.http.side_effect = [
            Resposta(200, {"data": self.produtos}),
            Resposta(503, {"error": "detalhe sigiloso"}),
        ]
        self.enviar()
        self.executar("falhou")
        d = self.ler()
        self.assertNotIn("sigiloso", str(d))
        self.assertFalse(d["estoque_verificado_em"])
        self.assertEqual(d["erro"], "INDISPONIVEL")
        i = d["itens"][0]
        self.assertEqual(
            (i["status"], i["alocada"], i["posicao"], i["preco"], i["saldo"]),
            ("erro_bling", 0, None, None, None),
        )
        self.http.side_effect = self.provedor
        self.enviar()
        self.executar()
        self.assertEqual(self.ler()["pedidos"][0]["status"], "valido")

    def test_ambiguidade_duplicidade_manual_e_remocao(self):
        c = self.live.comentarios.create(
            sequencia=6,
            classificacao="ambiguo",
            linha_original="mensagem",
            texto="me separa",
            perfil="ana",
        )
        self.enviar("order-items", perfil="bia", codigo="B", comentario=str(c.pk), status=400)
        id1 = self.novo(comentario=str(c.pk))
        id2 = self.novo()
        d = self.ler()
        self.assertEqual([i["seq"] for i in d["itens"]], [6, 7])
        self.assertEqual(d["itens"][0]["origens"], [str(c.pk)])
        self.assertIn("possivel_duplicidade", d["pedidos"][0]["excecoes"])
        self.assertIn("comentario_ambiguo", d["pedidos"][0]["excecoes"])
        self.enviar("order-items/" + id2 + "/resolve-duplicate")
        self.assertTrue(ItemPedido.objects.get(pk=id2).duplicidade_revisada)
        self.enviar("order-items/" + id2 + "/resolve-duplicate", status=400)
        self.enviar("order-items/" + id1, "patch", quantidade=2)
        self.assertEqual(ItemPedido.objects.get(pk=id1).origens.get(), c)
        self.enviar(f"comments/{c.pk}/resolve")
        self.assertEqual(self.calcular()["pedidos"][0]["status"], "valido")
        self.enviar("order-items/" + id1, "delete")
        self.executar()
        self.enviar("order-items/" + id2, "delete")
        self.assertFalse(self.ler()["pedidos"])
        self.assertTrue(self.live.comentarios.get().revisado)
        self.assertTrue(Atividade.objects.filter(acao=Atividade.Acao.COMENTARIO_REVISTO).exists())

    def test_protecao_acesso_versao_e_campos(self):
        self.assertEqual(Client().get(self.url + "conference").status_code, 401)
        anon = Client(enforce_csrf_checks=True)
        anon.force_login(self.usuario)
        self.assertEqual(anon.post(self.url + "resolve").status_code, 403)
        self.enviar(versao="antiga", status=409)
        for invalido in [0, -1, 100, True, 1.2, "2"]:
            self.enviar("order-items", perfil="ana", codigo="A", quantidade=invalido, status=400)
        self.enviar("order-items", perfil="ana", codigo="A", preco=0, status=400)
        self.assertFalse(self.live.pedidos.exists())
        ident = self.novo()
        self.enviar("order-items/" + ident, "patch", perfil="mudou", status=400)
        outra = Live.objects.create(
            criador=self.usuario, data=self.live.data, titulo="Outra", estado="conferencia"
        )
        self.live = outra
        self.url = f"/api/v1/lives/{outra.pk}/"
        self.enviar("order-items/" + ident, "delete", status=404)
        self.live.estado = "concluida"
        self.live.save()
        self.enviar(status=409)
        self.assertFalse(self.ler()["editavel"])

    def test_preservar_grupo_bloqueado(self):
        ident = self.novo("ana", "A", 2)
        self.novo("bia", "A", 2)
        self.calcular()
        i = ItemPedido.objects.get(pk=ident)
        i.bloqueado = True
        i.save()
        for rota, metodo, dados in [
            ("order-items/" + ident, "delete", {}),
            ("order-items", "post", {"perfil": "ana", "codigo": "B"}),
        ]:
            self.enviar(rota, metodo, status=409, **dados)
        self.produtos[0]["preco"] = 1
        self.enviar()
        self.executar()
        itens = self.ler()["itens"]
        self.assertEqual([(i["preco"], i["alocada"]) for i in itens], [("12.35", 2), ("1.00", 1)])
        i.pedido.estado = "enviando"
        i.pedido.save()
        self.enviar(status=409)

    def test_revogacao_e_reserva_antiga(self):
        self.novo()
        self.conectar()
        self.enviar()
        tarefa = fila.reservar()
        resultado = fila.resolver_estoque(tarefa)
        self.usuario.is_active = False
        self.usuario.papel = "revogado"
        self.usuario.save()
        with self.assertRaises(fila.Interrompida):
            fila.finalizar(tarefa, resultado)
        self.assertTrue(fila.finalizar(tarefa, erro="ACESSO_REVOGADO", repetir=False))
        self.assertFalse(fila.finalizar(tarefa, resultado))
        self.assertEqual(ItemPedido.objects.get().estado, "erro_bling")

    def test_lotes_de_quarenta(self):
        self.conectar()
        self.produtos = [{"id": i + 1, "codigo": str(i), "preco": 10} for i in range(81)]
        dados = catalogo.buscar({(str(i), "") for i in range(81)}, lambda: None)
        self.assertEqual(len(dados.saldos), 81)
        self.assertEqual(len(self.chamadas), 6)

    def test_pos_importacao_automatico_e_sem_nova_ia(self):
        self.conectar()
        self.live.estado = "rascunho"
        self.live.save()
        eventos = {"eventos": [{"seq": 1, "tipo": "adicionar", "codigo": "A", "quantidade": 2}]}
        self.http.side_effect = None
        self.http.return_value = Resposta(
            200, {"candidates": [{"content": {"parts": [{"text": json.dumps(eventos)}]}}]}
        )
        self.enviar("prepare", texto="@ana: quero 2 A")
        self.assertTrue(fila.executar_uma())
        self.assertTrue(self.ler()["processando"])
        self.assertEqual(self.http.call_count, 1)
        self.http.side_effect = self.provedor
        self.executar()
        self.assertEqual(self.ler()["itens"][0]["alocada"], 2)
        self.assertEqual(self.live.tarefas.filter(tipo="interpretar_live").count(), 1)
        self.assertEqual(self.live.tarefas.filter(tipo="resolver_estoque").count(), 1)

    def test_erro_em_saldo_duplicado_e_ausencia_de_preco(self):
        self.novo()
        self.saldos.append(self.saldos[0])
        self.conectar()
        self.enviar()
        self.executar("falhou")
        self.assertEqual(self.ler()["itens"][0]["status"], "erro_bling")
        del self.produtos[0]["preco"]
        self.enviar()
        self.executar()
        self.assertEqual(self.ler()["itens"][0]["status"], "erro_bling")
        self.assertIsNone(self.ler()["itens"][0]["saldo"])

    def test_vincular_cliente_reavalia_misto_e_so_espera(self):
        from loja.clientes.servicos import atualizar_pedidos

        self.novo("sem", "A")
        self.novo("sem", "B")
        self.novo("segunda", "B")
        self.calcular()
        atualizar_pedidos(["sem", "segunda"], self.cliente)
        self.assertEqual(Pedido.objects.get(grupo="h:sem").estado, "valido")
        self.assertEqual(Pedido.objects.get(grupo="h:segunda").estado, "espera")

    def test_empate_mesmo_comentario_sem_perfil_e_revisao(self):
        c = self.live.comentarios.create(
            sequencia=2, classificacao="ambiguo", texto="duas", linha_original="duas"
        )
        a = self.novo("ana", "A", 2, comentario=str(c.pk))
        b = self.novo("bia", "A", 2, comentario=str(c.pk))
        self.enviar(f"comments/{c.pk}/resolve")
        d = self.calcular()
        self.assertEqual(
            [(i["id"], i["seq"], i["alocada"]) for i in d["itens"]], [(a, 2, 2), (b, 2, 1)]
        )
        self.assertFalse(d["comentarios"][0]["pendente"])
        self.enviar()
        self.executar()
        self.assertEqual(self.ler()["itens"], d["itens"])

    def test_encerramento_sem_itens_nao_inventa_pedido(self):
        c = self.live.comentarios.create(
            sequencia=1, perfil="ana", classificacao="ambiguo", texto="oi", linha_original="oi"
        )
        ident = self.novo(comentario=str(c.pk))
        self.enviar("order-items/" + ident, "delete")
        self.assertIn("comentario_ambiguo", self.ler()["pedidos"][0]["excecoes"])
        self.enviar(f"comments/{c.pk}/resolve")
        self.assertEqual(self.ler()["pedidos"], [])
        self.http.assert_not_called()
