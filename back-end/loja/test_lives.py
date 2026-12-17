from uuid import uuid4

from django.test import Client, TestCase
from django.utils import timezone

from contas.models import Usuario
from infra.models import Atividade, Tarefa
from loja.lives.consultas import listar
from loja.models import Comentario, ItemPedido, Live, Pedido

BASE = "/api/v1/lives"


class GestaoLives(TestCase):
    def setUp(self):
        self.usuario = Usuario.objects.create_user(
            "equipe@example.com", is_active=True, papel="equipe", first_name="Equipe"
        )
        self.client.force_login(self.usuario)
        self.campos = {"titulo": "Coleção de dezembro", "data": "2026-12-10"}

    def gravar(self, dados, pk=None, status=200, client=None):
        cliente = client or self.client
        if pk:
            r = cliente.patch(f"{BASE}/{pk}", dados, content_type="application/json")
        else:
            r = cliente.post(BASE, dados, content_type="application/json")
        self.assertEqual(r.status_code, status, r.content[:350])
        self.assertEqual(r["Cache-Control"], "no-store")
        return r.json()["data" if status == 200 else "error"]

    def ler(self, sufixo="", **filtros):
        r = self.client.get(BASE + sufixo, filtros)
        self.assertEqual(r.status_code, 200, r.content[:200])
        return r.json()["data"]

    def criar(self, **extra):
        return Live.objects.create(criador=self.usuario, **{**self.campos, **extra})

    def test_protecao_das_rotas_e_csrf(self):
        live = self.criar()
        publico = Client()
        pendente = Client()
        pendente.force_login(Usuario.objects.create_user("pendente@example.com", papel="pendente"))
        for trecho in (
            "",
            "/" + str(live.id),
            *[f"/{live.id}/{r}" for r in ("comments", "items", "orders", "comment-count")],
        ):
            self.assertEqual(publico.get(BASE + trecho).status_code, 401)
            self.assertEqual(pendente.get(BASE + trecho).status_code, 403)
        self.gravar(self.campos, status=403, client=pendente)
        protegido = Client(enforce_csrf_checks=True)
        protegido.force_login(self.usuario)
        self.gravar(self.campos, status=403, client=protegido)
        self.gravar(self.campos, live.id, 403, protegido)
        self.assertEqual(self.client.delete(f"{BASE}/{live.id}").status_code, 405)
        self.assertEqual(Live.objects.count(), 1)

    def test_entrada_invalida(self):
        for campos in (
            {"titulo": " "},
            {"titulo": None},
            {"titulo": "a" * 101},
            {"titulo": "\0"},
            {"data": "2026-02-29"},
            {"data": "10/12/2026"},
            {"data": False},
            {"estado": "concluida"},
            {"criador": str(uuid4())},
            {"chave": "erro"},
        ):
            self.gravar({**self.campos, **campos}, status=400)
        self.assertEqual(
            self.client.post(BASE, "{", content_type="application/json").status_code, 400
        )
        self.assertFalse(Live.objects.exists())
        for f in (
            {"estado": "outro"},
            {"arquivo": "errado"},
            {"inicio": "2026-02-01", "fim": "2026-01-01"},
        ):
            self.assertEqual(self.client.get(BASE, f).status_code, 400)

    def test_criador_idempotencia_e_acesso_compartilhado(self):
        dados = {**self.campos, "chave": str(uuid4()), "titulo": "  Coleção   de teste  "}
        primeira = self.gravar(dados)
        self.assertEqual(primeira, self.gravar(dados))
        self.assertEqual(primeira["estado"], "rascunho")
        self.assertEqual(primeira["titulo"], "Coleção de teste")
        self.assertEqual(Live.objects.get().criador, self.usuario)
        self.assertEqual(Atividade.objects.filter(acao="live.criada").count(), 1)
        self.gravar({**dados, "titulo": "Outra"}, status=409)
        self.client.force_login(
            Usuario.objects.create_user("admin@example.com", is_active=True, papel="admin")
        )
        self.gravar(dados, status=409)
        detalhe = self.ler("/" + primeira["id"])
        self.assertEqual(detalhe["criador"], "Equipe")
        self.assertEqual(self.ler()["total"], 1)
        alterada = self.gravar(
            {"versao": primeira["versao"], "data": "2026-11-30", "titulo": "Nova edição"},
            primeira["id"],
        )
        self.assertEqual(alterada["data"], "2026-11-30")
        self.assertEqual(Live.objects.get().criador, self.usuario)
        self.assertEqual(Atividade.objects.filter(acao="live.editada").count(), 1)

    def test_versao_e_texto_original(self):
        live = self.gravar(self.campos)
        texto = "  @perfil: 2 peças\n\nOutra linha  "
        salvo = self.gravar({"texto": texto, "versao": live["versao"]}, live["id"])
        self.assertNotEqual(live["versao"], salvo["versao"])
        self.assertEqual(
            self.gravar({"texto": "alterado", "versao": live["versao"]}, live["id"], 409)["code"],
            "LIVE_ALTERADA",
        )
        self.gravar({"texto": "x" * 150001, "versao": salvo["versao"]}, live["id"], 400)
        self.gravar({"texto": "a", "titulo": "outra", "versao": salvo["versao"]}, live["id"], 400)
        self.gravar({"estado": "enviado", "versao": salvo["versao"]}, live["id"], 400)
        self.assertEqual(self.ler("/" + live["id"])["texto"], texto)
        self.assertNotIn("texto", self.ler()["itens"][0])
        self.assertEqual(Live.objects.get().estado, "rascunho")
        self.assertFalse(Comentario.objects.exists())
        self.assertFalse(Tarefa.objects.exists())
        self.assertNotIn("perfil", str(list(Atividade.objects.values())))
        self.gravar({"texto": "x" * 150000, "versao": salvo["versao"]}, live["id"])

    def test_arquivar_e_restaurar_sem_perder_dados(self):
        live = self.criar(texto_original="anotações")
        alterada = self.gravar(
            {"versao": live.atualizado_em.isoformat(), "arquivada": True}, live.id
        )
        self.assertEqual(self.ler()["total"], 0)
        self.assertEqual(self.ler(arquivo="arquivadas")["total"], 1)
        self.assertEqual(self.ler(arquivo="todas")["total"], 1)
        self.gravar({"versao": alterada["versao"], "titulo": "Não permitido"}, live.id, 409)
        self.gravar({"versao": alterada["versao"], "texto": ""}, live.id, 409)
        self.gravar({"versao": alterada["versao"], "arquivada": False}, live.id)
        self.assertEqual(self.ler()["total"], 1)
        self.assertEqual(self.ler(f"/{live.id}")["texto"], "anotações")
        self.assertEqual(Atividade.objects.filter(live=live).count(), 2)

    def test_filtrar_e_ordenar_lives(self):
        self.criar(data="2026-10-05", titulo="Coleção antiga")
        alvo = self.criar(data="2026-10-08", titulo="Coleção especial", estado="conferencia")
        recente = self.criar(data="2026-10-09", titulo="Outra")
        self.assertEqual(self.ler()["itens"][0]["id"], str(recente.pk))
        r = self.ler(q="COLECAO", estado="conferencia", inicio="2026-10-08", fim="2026-10-08")
        self.assertEqual([i["id"] for i in r["itens"]], [str(alvo.pk)])
        with self.assertNumQueries(4):
            listar({})

    def test_fila_e_operacoes_bloqueiam_alteracoes(self):
        for estado in ("interpretando", "concluida", "rascunho"):
            live = self.criar(estado=estado)
            if estado == "rascunho":
                Tarefa.objects.create(live=live, tipo="teste")
            for campos in ({"titulo": "Alterar"}, {"texto": "Alterar"}):
                self.gravar({**campos, "versao": live.atualizado_em.isoformat()}, live.pk, 409)
            if estado != "concluida":
                self.gravar(
                    {"arquivada": True, "versao": live.atualizado_em.isoformat()}, live.pk, 409
                )
        live = self.criar()
        Comentario.objects.create(live=live, sequencia=1, texto="1", linha_original="1")
        self.gravar({"texto": "Alterar", "versao": live.atualizado_em.isoformat()}, live.pk, 409)

    def test_envio_e_pedido_congelado(self):
        for estado in ("enviado", "enviando", "excecao"):
            live = self.criar(estado="conferencia")
            campos = (
                {"pedido_bling": 5, "enviado_em": timezone.now()} if estado == "enviado" else {}
            )
            p = Pedido.objects.create(
                live=live, estado=estado, grupo="teste", chave_idempotencia=estado, **campos
            )
            if estado == "excecao":
                ItemPedido.objects.create(
                    pedido=p, perfil="teste", primeira_sequencia=1, codigo="A", bloqueado=True
                )
            for campos in ({"data": "2025-01-20"}, {"arquivada": True}, {"texto": "x"}):
                self.gravar({**campos, "versao": live.atualizado_em.isoformat()}, live.id, 409)
        self.assertFalse(Atividade.objects.filter(acao__startswith="live.").exists())

    def test_indicadores_sem_duplicar_por_comentario(self):
        live = self.criar(estado="conferencia")
        outro = self.criar()
        for n in range(3):
            Comentario.objects.create(
                live=live,
                sequencia=n + 1,
                texto="Teste",
                linha_original="Teste",
                classificacao="ambiguo" if n == 0 else "adicionar",
            )
        for n, estado in enumerate(["valido", "erro", "espera", "enviando"]):
            p = Pedido.objects.create(
                live=live, grupo=estado, estado=estado, chave_idempotencia=estado
            )
            ItemPedido.objects.create(
                pedido=p,
                codigo="A",
                perfil="teste",
                primeira_sequencia=n + 1,
                quantidade=2,
                alocada=2 if n < 2 else 1,
                estado="atendido" if n < 2 else "parcial",
                posicao_espera=None if n < 2 else n,
            )
        registro = self.ler(f"/{live.pk}")
        self.assertEqual(registro["comentarios"], 3)
        r = registro["resumo"]
        self.assertEqual((r["pecas"], r["clientes"], r["solicitadas"], r["espera"]), (4, 1, 8, 2))
        self.assertEqual((r["quantidade"], r["pedidos"], r["pendencias"]), (4, 3, 2))
        self.assertEqual(r["status"]["excecao"], 1)
        self.assertEqual(self.ler(f"/{live.pk}/comment-count")["total"], 3)
        self.assertEqual(self.ler(f"/{live.pk}/comments", tipo="adicionar")["total"], 2)
        self.assertEqual(self.ler(f"/{live.pk}/items", espera="1")["total"], 2)
        self.assertEqual(self.ler(f"/{live.pk}/orders", estado="excecao")["total"], 1)
        self.assertEqual(self.ler(f"/{outro.pk}/orders")["total"], 0)

    def test_paginacao_e_live_inexistente(self):
        live = self.criar()
        Comentario.objects.bulk_create(
            [
                Comentario(live=live, sequencia=n + 1, linha_original="linha", texto="linha")
                for n in range(26)
            ]
        )
        self.assertEqual(self.ler(f"/{live.id}/comments", pagina=2)["itens"][0]["sequencia"], 26)
        self.assertEqual(
            self.client.get(f"{BASE}/{live.id}/comments", {"pagina": 0}).status_code, 400
        )
        self.assertEqual(self.client.get(f"{BASE}/{uuid4()}").status_code, 404)
        self.assertEqual(self.client.get(f"{BASE}/{live.id}/outra").status_code, 404)
