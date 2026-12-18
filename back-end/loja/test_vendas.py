import json
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

from django.test import Client, TestCase, override_settings
from django.utils import timezone

from contas.models import Usuario
from infra import fila
from infra.models import Atividade, Tarefa
from loja.integracoes import bling
from loja.integracoes.api import alterar
from loja.integracoes.http import Falha, Resposta
from loja.models import Cliente, Live, Pedido, PerfilInstagram
from loja.vendas import fluxo


@override_settings(
    BLING_ORDER_WRITES_ENABLED=True,
    BLING_CLIENT_ID="app-qa",
    BLING_CLIENT_SECRET="segredo-qa",
    BLING_REDIRECT_URI="",
    PUBLIC_URL="http://testserver",
)
class Vendas(TestCase):
    def setUp(self):
        self.user = Usuario.objects.create_user(
            "equipe@example.com", is_active=True, papel="equipe"
        )
        self.client.force_login(self.user)
        self.http = self.enterContext(patch("loja.integracoes.http.chamar", side_effect=self.falso))
        self.enterContext(patch("loja.integracoes.bling.time.sleep"))
        with alterar() as (cfg, c):
            bling._guardar(
                c, {"access_token": "teste", "refresh_token": "teste", "expires_in": 7200}
            )
            cfg.testes = {
                k: {"ok": True, "hora": "2026-01-01"}
                for k in ("autenticacao", "clientes", "produtos", "estoque", "situacoes")
            }
            for k in ("produtos", "estoque"):
                cfg.testes[k].update(produto="15", codigo="VZ1")
            cfg.testes["situacoes"]["opcoes"] = [{"id": "9", "nome": "Em aberto"}]
            cfg.validada = True
            cfg.modo = "automatico"
            cfg.situacao_bling = 9
        self.live = Live.objects.create(
            criador=self.user,
            titulo="QA",
            data="2026-12-16",
            estado="conferencia",
            estoque_verificado_em=timezone.now(),
            estoque_conexao=c.autorizacao,
        )
        self.url = f"/api/v1/lives/{self.live.pk}/"
        self.cliente = Cliente.objects.create(nome="Pessoa de teste", contato_bling=77)
        self.p = self.criar("ana", 1)
        self.log = []
        self.remotas = {}
        self.saldo = 20
        self.falha = ""
        self.patch = 0

    def criar(self, perfil, seq):
        PerfilInstagram.objects.create(cliente=self.cliente, perfil=perfil)
        p = self.live.pedidos.create(
            cliente=self.cliente,
            grupo="h:" + perfil,
            estado="valido",
            total=Decimal("23.50"),
            chave_idempotencia=str(self.live.pk) + ":" + uuid4().hex,
        )
        p.itens.create(
            perfil=perfil,
            primeira_sequencia=seq,
            codigo="VZ1",
            quantidade=2,
            alocada=2,
            estado="atendido",
            nome_produto="Brinco",
            produto_bling=15,
            saldo_consultado=20,
            preco=Decimal("11.75"),
        )
        return p

    def falso(self, host, metodo, caminho, headers, corpo=None, timeout=9):
        self.assertEqual(host, "api.bling.com.br")
        rota = urlsplit(caminho).path.removeprefix("/Api/v3")
        self.log.append((metodo, rota))
        if metodo == "GET":
            if rota == "/estoques/saldos":
                return Resposta(
                    200, {"data": [{"produto": {"id": 15}, "saldoVirtualTotal": self.saldo}]}
                )
            if rota == "/pedidos/vendas":
                chave = parse_qs(urlsplit(caminho).query)["numerosLojas[]"][0]
                if self.falha == "consulta":
                    return Resposta(403, {})
                return Resposta(
                    200, {"data": [self.remotas[chave]] if chave in self.remotas else []}
                )
            return Resposta(
                200,
                {
                    "data": next(
                        v for v in self.remotas.values() if rota == f"/pedidos/vendas/{v['id']}"
                    )
                },
            )
        if metodo == "PATCH":
            self.patch += 1
            self.assertTrue(rota.endswith("/situacoes/9"))
            if self.falha == "situacao":
                return Resposta(503, {})
            return Resposta(204, {})
        self.assertEqual((metodo, rota), ("POST", "/pedidos/vendas"))
        dados = json.loads(corpo)
        self.assertEqual(
            dados["itens"],
            [{"produto": {"id": 15}, "quantidade": 2, "valor": 11.75, "descricao": "Brinco"}],
        )
        self.assertEqual(dados["contato"], {"id": 77})
        self.assertNotIn("frete", dados)
        self.assertNotIn("ana", str(dados))
        if self.falha == "rejeitada":
            return Resposta(422, {"error": "valor-privado"})
        chave = dados["numeroLoja"]
        self.assertNotIn(chave, self.remotas)
        self.assertTrue(Pedido.objects.get(chave_idempotencia=chave).criacao_incerta)
        if self.falha == "incerta":
            raise Falha("CONEXAO", "Resposta perdida.")
        venda = self.venda(chave)
        if self.falha == "timeout":
            raise Falha("CONEXAO", "Resposta perdida.")
        return Resposta(201, {"data": {"id": venda["id"], "numero": venda["numero"]}})

    def venda(self, chave):
        venda = {
            "id": 100 + len(self.remotas),
            "numero": 200 + len(self.remotas),
            "numeroLoja": chave,
            "contato": {"id": 77},
            "totalProdutos": "23.50",
            "situacao": {"id": 1},
        }
        self.remotas[chave] = venda
        return venda

    def ler(self):
        r = self.client.get(self.url + "conference")
        self.assertEqual(r.status_code, 200, r.content[:300])
        return r.json()["data"]

    def solicitar(self, individual=None, status=200, **extras):
        dados = self.ler()
        rota = self.url + "send"
        selecao = {p["id"]: p["envio"]["revisao"] for p in dados["pedidos"]}
        corpo = {"versao": dados["versao"], "confirmar": True}
        if individual:
            rota = f"/api/v1/orders/{individual.pk}/send"
            corpo["revisao"] = selecao[str(individual.pk)]
        else:
            corpo["pedidos"] = selecao
        r = self.client.post(rota, {**corpo, **extras}, content_type="application/json")
        self.assertEqual(r.status_code, status, r.content[:250])
        return r.json()["data" if status == 200 else "error"]

    def executar(self, estado="concluida"):
        self.assertTrue(fila.executar_uma())
        t = Tarefa.objects.order_by("-criado_em").first()
        self.assertEqual(t.estado, estado, t.codigo_erro)
        self.p.refresh_from_db()
        self.live.refresh_from_db()
        return t.resultado

    def test_envio_na_situacao_padrao_sem_permissao_de_alterar_situacoes(self):
        with alterar() as (cfg, _):
            cfg.situacao_bling = None
            cfg.testes["situacoes"] = {"ok": True, "opcoes": [], "pedidos_padrao": True}
        self.solicitar(status=400, confirmar=False)
        self.assertEqual(self.log, [])
        self.solicitar()
        self.executar()
        self.assertEqual(self.log.count(("POST", "/pedidos/vendas")), 1)
        self.assertEqual(self.patch, 0)
        self.assertEqual(Pedido.objects.get().estado, "enviado")

    def test_venda_com_espera_segunda_solicitacao_e_conclusao(self):
        self.p.itens.create(
            perfil="ana",
            primeira_sequencia=2,
            codigo="ZZ",
            quantidade=1,
            alocada=0,
            estado="espera",
            produto_bling=48,
            saldo_consultado=0,
            preco=40,
            posicao_espera=1,
        )
        self.assertTrue(self.client.get("/api/v1/settings").json()["data"]["envio_habilitado"])
        self.solicitar()
        self.solicitar(self.p, 409)
        self.http.assert_not_called()
        self.assertEqual(self.ler()["pedidos"][0]["status"], "enviando")
        self.assertEqual(self.executar()["criados"], 1)
        self.assertEqual(
            (self.p.estado, self.p.pedido_bling, self.p.numero_bling, self.p.tentativas),
            ("enviado", 100, "200", 1),
        )
        self.assertEqual(self.live.estado, "concluida")
        self.assertFalse(self.p.itens.filter(bloqueado=False).exists())
        self.assertEqual(self.patch, 1)
        self.solicitar(self.p, 409)
        self.assertTrue(
            Atividade.objects.filter(pedido_referencia=self.p.pk, acao="bling.venda").exists()
        )
        self.assertFalse(self.ler()["editavel"])

    def test_lote_por_perfil_com_venda_existente(self):
        outro = self.criar("bia", 2)
        self.venda(self.p.chave_idempotencia)
        self.solicitar()
        self.assertEqual(self.executar(), {"reutilizados": 1, "criados": 1, "concluidos": 2})
        self.assertEqual(self.log.count(("POST", "/pedidos/vendas")), 1)
        outro.refresh_from_db()
        self.assertNotEqual(outro.pedido_bling, self.p.pedido_bling)
        self.assertEqual(outro.estado, "enviado")

    def test_negacao_por_padrao_acesso_csrf_e_confirmacao(self):
        self.assertEqual(Client().post(self.url + "send").status_code, 401)
        csrf = Client(enforce_csrf_checks=True)
        csrf.force_login(self.user)
        self.assertEqual(csrf.post(self.url + "send").status_code, 403)
        self.solicitar(self.p, 400, confirmar=False)
        self.solicitar(self.p, 400, valor=1)
        self.solicitar(self.p, 409, revisao="outra")
        self.solicitar(status=409, versao="outra")
        self.solicitar(status=404, pedidos={str(uuid4()): "x"})
        with override_settings(BLING_ORDER_WRITES_ENABLED=False):
            self.assertEqual(self.solicitar(status=409)["code"], "ESCRITA_DESATIVADA")
        with alterar() as (cfg, _):
            cfg.modo = "teste"
        self.assertEqual(self.solicitar(status=409)["code"], "MODO_TESTE")
        with alterar() as (cfg, _):
            cfg.modo = "automatico"
            cfg.testes.pop("estoque")
        self.assertEqual(self.solicitar(status=409)["code"], "TESTES_PENDENTES")
        self.assertFalse(Tarefa.objects.exists())
        self.http.assert_not_called()

    def test_estoque_mudou_e_reprocessamento(self):
        self.saldo = 1
        self.solicitar()
        self.assertEqual(self.executar()["falhas"], 1)
        self.assertEqual(self.p.codigo_erro, "SALDO_INSUFICIENTE")
        self.assertFalse(self.remotas)
        self.assertFalse(self.p.criacao_incerta)
        self.assertFalse(self.ler()["pedidos"][0]["protegido"])

    def test_estado_e_preco_inconsistentes_bloqueiam_lote_inteiro(self):
        outro = self.criar("bia", 2)
        for estado in ("espera", "excecao"):
            outro.estado = estado
            outro.save()
            self.solicitar(status=409)
        outro.estado = "valido"
        outro.save()
        outro.itens.update(estado="parcial", alocada=1)
        self.solicitar(status=409)
        outro.itens.update(estado="atendido", alocada=2, preco="7.50")
        self.solicitar(status=409)
        self.assertFalse(Tarefa.objects.exists())
        self.http.assert_not_called()

    def test_timeout_recuperado_sem_outro_post(self):
        self.falha = "timeout"
        self.solicitar()
        self.executar()
        self.assertEqual(self.p.estado, "erro")
        self.assertTrue(self.p.criacao_incerta)
        self.assertTrue(self.ler()["pedidos"][0]["protegido"])
        self.falha = "consulta"
        self.solicitar(self.p)
        self.executar()
        self.assertTrue(self.p.criacao_incerta)
        self.falha = ""
        self.solicitar(self.p)
        self.assertEqual(self.executar()["reutilizados"], 1)
        self.assertEqual(self.log.count(("POST", "/pedidos/vendas")), 1)
        self.assertEqual(self.p.estado, "enviado")

    def test_resposta_incerta_sem_resultado_e_recalculo_protegido(self):
        self.falha = "incerta"
        self.solicitar()
        self.executar()
        self.falha = ""
        self.solicitar()
        self.executar()
        self.assertEqual(self.p.codigo_erro, "VENDA_INCERTA")
        self.assertEqual(self.log.count(("POST", "/pedidos/vendas")), 1)
        r = self.client.delete(
            self.url + f"order-items/{self.p.itens.get().pk}",
            {"versao": self.ler()["versao"]},
            content_type="application/json",
        )
        self.assertEqual(r.status_code, 409)
        self.assertFalse(self.remotas)

    def test_contato_divergente_nunca_aplica_situacao(self):
        venda = self.venda(self.p.chave_idempotencia)
        venda["contato"] = {"id": 7000}
        self.solicitar()
        self.executar()
        self.assertEqual(self.p.codigo_erro, "VENDA_DIVERGENTE")
        self.assertEqual(self.log, [("GET", "/pedidos/vendas")])

    def test_situacao_pendente_e_retentativa_so_patch(self):
        self.falha = "situacao"
        self.solicitar(self.p)
        self.assertEqual(self.executar()["avisos"], 1)
        self.assertEqual(self.p.estado, "enviado")
        self.assertEqual(self.p.codigo_erro, "SITUACAO_PENDENTE")
        self.assertEqual(self.live.estado, "conferencia")
        self.assertTrue(self.p.itens.get().bloqueado)
        self.falha = ""
        self.solicitar(self.p)
        self.assertEqual(self.executar()["situacoes"], 1)
        self.assertEqual(self.log.count(("POST", "/pedidos/vendas")), 1)
        self.assertEqual(self.patch, 2)
        self.assertEqual(self.p.tentativas, 1)
        self.assertEqual(self.p.codigo_erro, "")
        self.assertEqual(self.live.estado, "concluida")

    def test_recusa_explicita_permite_corrigir_e_repetir(self):
        self.falha = "rejeitada"
        self.solicitar()
        self.executar()
        self.assertEqual(self.p.codigo_erro, "VENDA_RECUSADA")
        self.assertFalse(self.p.criacao_incerta)
        self.assertNotIn("valor-privado", str(self.ler()))
        self.assertNotIn("valor-privado", str(list(Tarefa.objects.values())))
        self.falha = ""
        with alterar() as (cfg, _):
            cfg.situacao_bling = None
        self.solicitar()
        self.executar()
        self.assertEqual(self.p.estado, "enviado")
        self.assertEqual(self.patch, 0)

    def test_modo_desligado_entre_confirmacao_e_execucao(self):
        self.solicitar()
        with alterar() as (cfg, _):
            cfg.modo = "teste"
        self.executar()
        self.http.assert_not_called()
        self.assertEqual(self.p.codigo_erro, "MODO_TESTE")

    def test_revogacao_e_isolamento_conexao(self):
        self.solicitar()
        self.user.is_active = False
        self.user.papel = "revogado"
        self.user.save()
        self.executar("falhou")
        self.assertEqual(self.p.codigo_erro, "ACESSO_REVOGADO")
        self.http.assert_not_called()

    def test_reconectar_exige_nova_consulta(self):
        with alterar() as (_, c):
            c.autorizacao = uuid4()
        self.assertEqual(self.solicitar(status=409)["code"], "ESTOQUE_ANTERIOR")
        self.http.assert_not_called()

    def test_retomada_de_reserva_apos_gravacao(self):
        self.solicitar()
        t = fila.reservar()
        fluxo.enviar(t, Pedido.objects.get(pk=self.p.pk))
        Tarefa.objects.filter(pk=t.pk).update(reservado_ate=timezone.now() - timedelta(seconds=2))
        self.assertFalse(fila.finalizar(t, {}))
        self.executar()
        self.assertEqual(self.log.count(("POST", "/pedidos/vendas")), 1)
        self.assertEqual(self.live.estado, "concluida")

    def test_interrupcao_entre_criacao_e_confirmacao_local(self):
        self.solicitar()
        tarefa = fila.reservar()
        with (
            patch("loja.vendas.fluxo.confirmar", side_effect=RuntimeError("Interrupção")),
            self.assertRaises(RuntimeError),
        ):
            fluxo.processar(tarefa)
        self.p.refresh_from_db()
        self.assertTrue(self.p.criacao_incerta)
        self.assertIsNone(self.p.pedido_bling)
        Tarefa.objects.filter(pk=tarefa.pk).update(
            reservado_ate=timezone.now() - timedelta(seconds=1)
        )
        self.assertEqual(self.executar()["reutilizados"], 1)
        self.assertEqual(self.log.count(("POST", "/pedidos/vendas")), 1)

    def test_lote_com_falha_parcial_nao_repete_sucessos(self):
        outra = self.criar("bia", 2)
        self.venda(self.p.chave_idempotencia)
        self.falha = "rejeitada"
        self.solicitar()
        r = self.executar()
        self.assertEqual((r["reutilizados"], r["falhas"], r["concluidos"]), (1, 1, 2))
        self.assertEqual(self.p.estado, "enviado")
        self.assertEqual(self.live.estado, "conferencia")
        outra.refresh_from_db()
        self.assertEqual(outra.estado, "erro")
        self.falha = ""
        self.solicitar(outra)
        self.executar()
        self.assertEqual(self.p.tentativas, 1)
        self.assertEqual(self.live.estado, "concluida")

    def test_revisar_ultima_ambiguidade_conclui_live_sem_nova_venda(self):
        c = self.live.comentarios.create(
            sequencia=3, classificacao="ambiguo", texto="oi", linha_original="oi"
        )
        self.solicitar()
        self.executar()
        self.assertEqual(self.live.estado, "conferencia")
        r = self.client.post(
            self.url + f"comments/{c.pk}/resolve",
            {"versao": self.ler()["versao"]},
            content_type="application/json",
        )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.ler()["estado"], "concluida")
        self.assertEqual(self.log.count(("POST", "/pedidos/vendas")), 1)

    def test_configuracao_muda_depois_do_clique(self):
        self.solicitar()
        with alterar() as (cfg, _):
            cfg.situacao_bling = None
        self.executar()
        self.http.assert_not_called()
        self.assertEqual(self.p.codigo_erro, "CONFIGURACAO_ALTERADA")

    def test_situacao_ja_aplicada_e_alerta_no_painel(self):
        self.falha = "situacao"
        self.solicitar()
        self.executar()
        painel = self.client.get(self.url.rstrip("/")).json()["data"]
        self.assertEqual(painel["resumo"]["pendencias"], 1)
        self.remotas[self.p.chave_idempotencia]["situacao"]["id"] = 9
        self.solicitar(self.p)
        self.executar()
        self.assertEqual(self.patch, 1)
        self.assertEqual(self.live.estado, "concluida")
        painel = self.client.get(self.url.rstrip("/")).json()["data"]
        self.assertEqual(painel["resumo"]["pendencias"], 0)
