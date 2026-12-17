import uuid
from datetime import date, timedelta
from unittest.mock import patch

from cryptography.fernet import InvalidToken
from django.conf import settings
from django.core.management import call_command
from django.db import IntegrityError, OperationalError, transaction
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from config.urls import PAGES
from contas.models import Usuario
from loja.models import Live

from . import fila
from .models import Atividade, SinalWorker, Tarefa
from .segredos import cifrar, decifrar


class TesteFila(TestCase):
    def test_rollback_da_atividade_e_tarefa(self):
        with self.assertRaises(RuntimeError):
            with transaction.atomic():
                fila.enfileirar("diagnostico")
                raise RuntimeError
        self.assertFalse(Tarefa.objects.exists())
        self.assertFalse(Atividade.objects.exists())

    def test_sem_dupla_reserva_e_sem_dupla_finalizacao(self):
        fila.enfileirar("diagnostico")
        tarefa = fila.reservar()
        self.assertIsNone(fila.reservar())
        self.assertTrue(fila.renovar(tarefa))
        self.assertTrue(fila.finalizar(tarefa, {"ok": True}))
        self.assertFalse(fila.finalizar(tarefa, {"ok": False}))
        self.assertFalse(fila.renovar(tarefa))
        self.assertEqual(Tarefa.objects.get().resultado, {"ok": True})

    def test_recuperar_worker_interrompido(self):
        fila.enfileirar("diagnostico")
        velha = fila.reservar()
        Tarefa.objects.update(reservado_ate=timezone.now() - timedelta(seconds=1))
        atual = fila.reservar()
        self.assertEqual(velha.pk, atual.pk)
        self.assertEqual(atual.tentativas, 2)
        self.assertFalse(fila.finalizar(velha))
        self.assertTrue(fila.finalizar(atual))

    def test_limite_reservas_interrompidas(self):
        fila.enfileirar("diagnostico")
        for _ in range(fila.MAX_TENTATIVAS):
            self.assertIsNotNone(fila.reservar())
            Tarefa.objects.update(reservado_ate=timezone.now() - timedelta(seconds=1))
        self.assertIsNone(fila.reservar())
        self.assertEqual(Tarefa.objects.get().estado, "falhou")

    def test_falha_retentativa_e_sanitizacao(self):
        fila.enfileirar("diagnostico")

        def falhar(tarefa):
            raise RuntimeError("valor-privado")

        with (
            self.assertLogs("vizalis.fila", level="ERROR") as logs,
            patch.dict(fila.HANDLERS, {"diagnostico": falhar}),
        ):
            for _ in range(fila.MAX_TENTATIVAS):
                Tarefa.objects.update(disponivel_em=timezone.now() - timedelta(seconds=1))
                fila.executar_uma()
                self.assertIsNone(fila.reservar())
        tarefa = Tarefa.objects.get()
        self.assertEqual(tarefa.estado, "falhou")
        self.assertEqual(tarefa.codigo_erro, "FALHA_EXECUCAO")
        self.assertNotIn("valor-privado", str(logs.output))
        self.assertNotIn("valor-privado", str(list(tarefa.atividades.values())))

    def test_concorrencia_por_live_e_auditoria(self):
        u = Usuario.objects.create_user("teste@example.com")
        live = Live.objects.create(titulo="Teste", criador=u, data=date.today())
        t = fila.enfileirar("diagnostico", usuario=u, live=live)
        with self.assertRaises(IntegrityError), transaction.atomic():
            fila.enfileirar("diagnostico", live=live)
        fila.executar_uma()
        self.assertEqual(
            Atividade.objects.filter(tarefa=t, live=live, usuario=u, rastreio=t.rastreio).count(), 3
        )
        fila.enfileirar("diagnostico", live=live)

    def test_tipo_desconhecido(self):
        with self.assertRaises(ValueError):
            fila.enfileirar("desconhecido")


class TesteInfra(TestCase):
    def test_cifra_autenticada(self):
        token = cifrar("teste")
        self.assertNotEqual(token, cifrar("teste"))
        self.assertEqual(decifrar(token), "teste")
        with self.assertRaises(InvalidToken):
            decifrar(token[:12] + b"alterado" + token[12:])

    def test_estado_worker(self):
        url = "/api/v1/health"
        self.assertEqual(self.client.get(url).json()["data"]["status"], "degradado")
        fila.sinalizar()
        self.assertEqual(self.client.get(url).json()["data"]["status"], "ok")
        SinalWorker.objects.update(visto_em=timezone.now() - timedelta(minutes=2))
        self.assertFalse(fila.worker_ativo())

    def test_conexao_api_fila_banco_e_isolamento_entre_sessoes(self):
        cliente = Client(enforce_csrf_checks=True)
        membro = Usuario.objects.create_user(
            "testeinfra@example.com", papel="equipe", is_active=True
        )
        cliente.force_login(membro)
        self.client.force_login(membro)
        url = "/api/v1/diagnostics"
        self.assertEqual(cliente.post(url).status_code, 403)
        token = cliente.get("/api/v1/bootstrap").json()["data"]["csrf"]

        def agendar():
            return cliente.post(
                url, data="{}", content_type="application/json", HTTP_X_CSRFTOKEN=token
            )

        inicio = agendar()
        self.assertEqual(inicio.status_code, 202)
        t = inicio.json()["data"]["id"]
        self.assertEqual(agendar().json()["data"]["id"], t)
        self.assertEqual(Tarefa.objects.count(), 1)
        detalhe = f"{url}/{t}"
        self.client.get("/api/v1/bootstrap")
        self.assertEqual(self.client.get(detalhe).status_code, 404)
        call_command("worker", once=True)
        final = cliente.get(detalhe).json()["data"]
        self.assertEqual(final["estado"], "concluida")
        self.assertEqual(final["resultado"], {"banco": "ok", "fila": "ok"})
        self.assertEqual(Atividade.objects.filter(rastreio=inicio["X-Request-ID"]).count(), 3)
        self.assertEqual(agendar().status_code, 429)

    def test_sem_diagnostico_remoto(self):
        self.assertEqual(
            self.client.post("/api/v1/diagnostics", REMOTE_ADDR="192.0.2.1").status_code, 404
        )
        with override_settings(LOCAL_DIAGNOSTICS=False):
            self.assertEqual(self.client.post("/api/v1/diagnostics").status_code, 404)

    def test_falha_banco_sem_dados_internos(self):
        with patch("infra.api.worker_ativo", side_effect=OperationalError("valor-privado")):
            resposta = self.client.get("/api/v1/health")
        self.assertEqual(resposta.status_code, 503)
        self.assertNotIn("valor-privado", str(resposta.json()))
        self.assertEqual(resposta.json()["error"]["request_id"], resposta["X-Request-ID"])

    def test_excecao_inesperada_sanitizada(self):
        with patch("infra.api.worker_ativo", side_effect=RuntimeError("valor-privado")):
            resposta = self.client.get("/api/v1/health")
        self.assertEqual(resposta.status_code, 500)
        self.assertNotIn("valor-privado", str(resposta.json()))

    def test_metodo_rota_e_cabecalhos(self):
        for resposta, status in [
            (self.client.get("/api/v1/ausente"), 404),
            (self.client.post("/api/v1/health"), 405),
        ]:
            self.assertEqual(resposta.status_code, status)
            self.assertEqual(resposta["Cache-Control"], "no-store")
            self.assertTrue(uuid.UUID(resposta["X-Request-ID"]))
            self.assertTrue(resposta.json()["error"]["code"])

    def test_paginas_e_estaticos_sem_segredos(self):
        membro = Usuario.objects.create_user("membro@example.com", papel="equipe", is_active=True)
        pendente = Usuario.objects.create_user("pendente@example.com")
        for nome in PAGES:
            self.client.logout()
            if nome == "aguardando-aprovacao":
                self.client.force_login(pendente)
            elif nome not in {"login", "cadastro", "recuperar-senha", "redefinir-senha"}:
                self.client.force_login(membro)
            r = self.client.get(f"/{nome}.html")
            self.assertEqual(r.status_code, 200)
            html = b"".join(r.streaming_content)
            self.assertIn(b"js/api.js", html)
            self.assertNotIn(settings.SECRET_KEY.encode(), html)
            self.assertIn("frame-ancestors 'none'", r["Content-Security-Policy"])
        for arquivo in ("css/global.css", "js/api.js", "assets/imagens/favicon.svg"):
            self.assertEqual(self.client.get("/" + arquivo).status_code, 200, arquivo)
        for arquivo in (
            ".env",
            "README.md",
            "manage.py",
            ".local/desenvolvimento.env",
            "config/settings/base.py",
        ):
            self.assertEqual(self.client.get("/" + arquivo).status_code, 404, arquivo)
