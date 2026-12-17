from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

from django.test import Client, TestCase
from django.utils import timezone

from contas.models import Usuario
from infra.models import Atividade, Tarefa
from loja.lives import painel
from loja.models import Live, Pedido


class Painel(TestCase):
    def setUp(self):
        self.usuario = Usuario.objects.create_user(
            "teste@example.com", is_active=True, papel="equipe", first_name="Lia"
        )
        self.client.force_login(self.usuario)
        self.hoje = timezone.localdate()
        self.live = self.criar(0)
        externo = patch(
            "loja.integracoes.http.chamar", side_effect=AssertionError("Chamada externa")
        )
        externo.start()
        self.addCleanup(externo.stop)

    def criar(self, dias, **campos):
        return Live.objects.create(
            titulo=f"Coleção {dias}",
            data=self.hoje - timedelta(days=dias),
            criador=self.usuario,
            estado="conferencia",
            texto_original="texto reservado",
            **campos,
        )

    def pedido(self, live, estado, **extra):
        return Pedido.objects.create(
            live=live,
            grupo="h:" + uuid4().hex,
            chave_idempotencia=str(uuid4()),
            estado=estado,
            **extra,
        )

    def ver(self, caminho="dashboard", **filtros):
        resposta = self.client.get("/api/v1/" + caminho, filtros)
        self.assertEqual(resposta.status_code, 200, resposta.content[:300])
        self.assertEqual(resposta["Cache-Control"], "no-store")
        return resposta.json()["data"]

    def test_acesso_exige_aprovacao(self):
        anonimo = Client()
        pendente = Client()
        pendente.force_login(Usuario.objects.create_user("sem@example.com", papel="pendente"))
        for nome in (
            "dashboard",
            "orders",
            "order-items",
            f"lives/{self.live.pk}/summary",
            f"lives/{self.live.pk}/activities",
        ):
            url = "/api/v1/" + nome
            self.assertEqual(anonimo.get(url).status_code, 401)
            self.assertEqual(pendente.get(url).status_code, 403)
            self.assertEqual(self.client.post(url).status_code, 405)

    def test_janelas_inclusivas_sem_sobreposicao(self):
        for dias in (-1, 6, 7, 13, 14, 29, 30, 59, 60, 89, 90, 179, 180):
            self.criar(dias)
        self.criar(0, arquivada_em=timezone.now())
        Tarefa.objects.create(live=self.live, tipo="resolver_estoque")
        with self.assertNumQueries(4):
            painel.consultar()
        dados = self.ver()
        self.assertEqual(dados["total"], 14)
        self.assertEqual(dados["itens"][1]["operacao"], "resolver_estoque")
        self.assertNotIn("texto reservado", str(dados))
        periodos = dados["periodos"]
        for dias, atual, anterior in [(7, 2, 2), (30, 6, 2), (90, 10, 2)]:
            periodo = periodos[str(dias)]
            self.assertEqual(periodo["inicio"], (self.hoje - timedelta(days=dias - 1)).isoformat())
            self.assertEqual(periodo["fim"], self.hoje.isoformat())
            self.assertEqual(periodo["totais"]["lives"], atual)
            self.assertEqual(periodo["anterior"]["lives"], anterior)
        self.assertIsNone(periodos["0"]["anterior"])
        self.assertEqual(periodos["0"]["totais"]["lives"], 14)

    def test_pedidos_e_fila_detalham_os_indicadores(self):
        for fora in (self.criar(7), self.criar(-1), self.criar(0, arquivada_em=timezone.now())):
            self.pedido(fora, "erro").itens.create(
                codigo="X", perfil="outra", estado="espera", primeira_sequencia=1, posicao_espera=1
            )
        for seq, perfil in enumerate(("", "ana", ""), 1):
            self.live.comentarios.create(
                sequencia=seq,
                perfil=perfil,
                texto="privado",
                classificacao="ambiguo",
                revisado=seq == 3,
            )
        p = self.pedido(self.live, "valido")
        for seq in (1, 2):
            p.itens.create(
                codigo="A",
                perfil="ana",
                estado="atendido",
                primeira_sequencia=seq,
                quantidade=2,
                alocada=2,
            )
        self.pedido(self.live, "excecao").itens.create(
            codigo="B",
            perfil="bia",
            estado="parcial",
            primeira_sequencia=3,
            quantidade=4,
            alocada=1,
            posicao_espera=1,
        )
        self.pedido(self.live, "espera").itens.create(
            codigo="B",
            perfil="eli",
            estado="espera",
            primeira_sequencia=4,
            quantidade=2,
            posicao_espera=2,
        )
        erro = self.pedido(self.live, "erro")
        self.pedido(
            self.live,
            "enviado",
            pedido_bling=3,
            enviado_em=timezone.now(),
            codigo_erro="SITUACAO_PENDENTE",
        )
        self.pedido(self.live, "enviando")
        dados = self.ver()["periodos"]["7"]
        r = dados["totais"]
        self.assertEqual(r["status"], dict(valido=1, espera=1, excecao=2, enviado=1, enviando=1))
        self.assertEqual(
            [
                r[k]
                for k in (
                    "clientes",
                    "pedidos",
                    "quantidade",
                    "pecas",
                    "solicitadas",
                    "espera",
                    "faltantes",
                )
            ],
            [1, 5, 6, 4, 10, 2, 5],
        )
        self.assertEqual(
            [r[k] for k in ("pendencias", "ambiguos", "situacoes_pendentes", "falhas_envio")],
            [4, 2, 1, 1],
        )
        filtro = dict(inicio=dados["inicio"], fim=dados["fim"])
        for estado, n in r["status"].items():
            self.assertEqual(self.ver("orders", estado=estado, **filtro)["total"], n)
        self.assertEqual(
            self.ver("orders", estado="erro", **filtro)["itens"][0]["id"], str(erro.pk)
        )
        fila = self.ver("order-items", espera=1, **filtro)
        self.assertEqual([i["posicao_espera"] for i in fila["itens"]], [1, 2])
        self.assertEqual(sum(i["quantidade"] - i["alocada"] for i in fila["itens"]), 5)
        self.assertEqual(self.ver("orders", estado="erro")["total"], 3)

    def test_detalhes_sem_texto_e_atividades_paginadas(self):
        url = f"lives/{self.live.pk}/"
        Atividade.objects.create(live=self.live, acao="tarefa.concluida")
        Atividade.objects.create(live=self.criar(3), acao="live.editada")
        for _ in range(26):
            Atividade.objects.create(live=self.live, acao="live.criada", usuario=self.usuario)
        resumo = self.ver(url + "summary")
        self.assertTrue(resumo["tem_texto"])
        self.assertNotIn("texto reservado", str(resumo))
        self.assertNotIn("texto", resumo)
        atividades = self.ver(url + "activities", pagina=2)
        self.assertEqual(atividades["total"], 26)
        self.assertEqual(len(atividades["itens"]), 1)
        self.assertEqual(atividades["itens"][0]["acao"], "Live criada")
        self.assertEqual(atividades["itens"][0]["autor"], "Lia")
        self.assertNotIn("@example.com", str(atividades))
        self.assertEqual(self.client.get(f"/api/v1/lives/{uuid4()}/summary").status_code, 404)

    def test_filtros_invalidos_e_banco_vazio(self):
        for sufixo in (
            "orders?estado=xxx",
            "orders?pagina=0",
            "orders?inicio=2026-05-10&fim=2026-05-01",
            "order-items?espera=xx",
            "orders?arquivo=todas",
            "order-items?fim=invalido",
        ):
            self.assertEqual(self.client.get("/api/v1/" + sufixo).status_code, 400, sufixo)
        self.live.arquivada_em = timezone.now()
        self.live.save()
        dados = self.ver()
        self.assertEqual(dados["total"], 0)
        self.assertEqual(dados["periodos"]["7"]["totais"]["faltantes"], 0)
