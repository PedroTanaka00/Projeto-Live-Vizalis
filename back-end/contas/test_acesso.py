import re
from datetime import timedelta
from unittest.mock import patch
from urllib.parse import parse_qsl, urlsplit

from django.contrib.auth.hashers import check_password
from django.core import mail
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from config.urls import PAGES, PUBLICAS
from infra.fila import executar_uma
from infra.models import Atividade, Tarefa

from .correio import tokens
from .models import LimiteAcesso, Usuario

SENHA = "Contas!Local4321"
NOVA = "Outra-Escolha!4420"


def cadastro(email="teste@example.com", senha=SENHA):
    return {"nome": "Pessoa Exemplo", "email": email, "senha": senha, "confirmacao": senha}


def post(c, path, dados=None, **kwargs):
    return c.post("/api/v1/" + path, data=dados or {}, content_type="application/json", **kwargs)


def nova_senha(senha=NOVA):
    return {"senha": senha, "confirmacao": senha}


def entrar(c, email, senha=SENHA):
    return post(c, "auth/login", {"email": email, "senha": senha})


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class TesteFluxo(TestCase):
    def setUp(self):
        self.admin = Client()
        self.outro = Client()
        self.equipe = "/api/v1/admin/team"
        self.me = "/api/v1/me"

    def preparar(self):
        a = post(self.admin, "auth/cadastro", cadastro("admin@example.com"))
        b = post(self.outro, "auth/cadastro", cadastro("membro@example.com"))
        self.assertEqual(a.status_code, 201)
        self.assertEqual(b.status_code, 201)
        self.pk_admin = a.json()["data"]["id"]
        self.pk = b.json()["data"]["id"]
        self.url = f"admin/team/{self.pk}/staff-access"

    def aprovar(self):
        self.assertEqual(post(self.admin, self.url, {"ativo": True}).status_code, 200)

    def test_cadastro_administrador_pendente_aprovacao_e_saida(self):
        self.preparar()
        self.assertEqual(self.admin.get(self.me).json()["data"]["papel"], "admin")
        self.assertEqual(self.outro.get(self.me).json()["data"]["papel"], "pendente")
        self.assertTrue(check_password(SENHA, Usuario.objects.get(pk=self.pk).password))
        self.assertEqual(self.admin.get("/").status_code, 200)
        self.assertEqual(self.admin.get("/login.html").url, "/")
        self.assertEqual(self.outro.get("/aguardando-aprovacao.html").status_code, 200)
        self.assertEqual(self.outro.get("/").url, "/aguardando-aprovacao.html")
        self.assertEqual(self.outro.get(self.equipe).status_code, 403)
        self.assertEqual(len(self.admin.get(self.equipe).json()["data"]), 2)
        self.aprovar()
        self.assertEqual(self.outro.get(self.me).json()["data"]["papel"], "equipe")
        self.assertEqual(self.outro.get("/aguardando-aprovacao.html").url, "/")
        self.assertEqual(self.outro.get("/").status_code, 200)
        self.assertEqual(post(self.outro, "auth/logout").status_code, 200)
        self.assertEqual(self.outro.get(self.me).status_code, 401)
        self.assertEqual(entrar(self.outro, " MEMBRO@EXAMPLE.COM ").status_code, 200)

    def test_rotas_privadas_anonimo_pendente_e_equipe(self):
        self.preparar()
        for nome in set(PAGES) - PUBLICAS:
            self.assertEqual(self.client.get(f"/{nome}.html").url, "/login.html")
            if nome != "aguardando-aprovacao":
                r = self.outro.get(f"/{nome}.html")
                self.assertEqual(r.url, "/aguardando-aprovacao.html")
                self.assertIn("no-store", r["Cache-Control"])
        self.assertEqual(self.client.get(self.me).status_code, 401)
        self.assertEqual(self.client.get(self.equipe).status_code, 401)
        self.assertEqual(self.client.post("/api/v1/diagnostics").status_code, 401)
        self.assertEqual(self.outro.post("/api/v1/diagnostics").status_code, 403)
        self.aprovar()
        self.assertEqual(self.outro.get(self.equipe).status_code, 403)
        self.assertEqual(self.outro.get("/api/v1/admin/atividades").status_code, 403)
        self.assertEqual(post(self.outro, self.url, {"ativo": False}).status_code, 403)
        self.assertEqual(
            post(
                self.admin, f"admin/team/{self.pk_admin}/staff-access", {"ativo": False}
            ).status_code,
            403,
        )
        self.assertEqual(post(self.admin, self.url, {"ativo": "false"}).status_code, 400)
        self.assertEqual(post(self.admin, self.url, {"ativo": True}).status_code, 409)

    def test_revogar_e_restaurar_nao_reativa_sessoes_antigas(self):
        self.preparar()
        self.aprovar()
        self.assertEqual(entrar(self.client, "membro@example.com").status_code, 200)
        self.assertEqual(post(self.admin, self.url, {"ativo": False}).status_code, 200)
        self.assertEqual(self.outro.get(self.me).status_code, 401)
        self.assertEqual(entrar(Client(), "membro@example.com").status_code, 401)
        self.aprovar()
        self.assertEqual(self.client.get(self.me).status_code, 401)
        self.assertEqual(entrar(self.client, "membro@example.com").status_code, 200)
        self.assertTrue(
            Atividade.objects.filter(
                acao="conta.revogacao", usuario_id=self.pk_admin, conta_afetada=self.pk
            ).exists()
        )

    def test_formularios_e_chaves_inesperadas(self):
        for campos in [
            {"email": "errado"},
            {"nome": "   "},
            {"senha": "curta"},
            {"confirmacao": "x"},
            {"papel": "admin"},
            {"is_active": True},
            {"senha": "123456789", "confirmacao": "123456789"},
        ]:
            with self.subTest(campos=list(campos)):
                self.assertEqual(
                    post(self.client, "auth/cadastro", cadastro() | campos).status_code, 400
                )
        self.assertFalse(Usuario.objects.exists())
        self.preparar()
        self.assertEqual(
            post(self.client, "auth/cadastro", cadastro("MEMBRO@example.com")).status_code, 409
        )
        self.assertEqual(entrar(self.client, "admin@example.com", "incorreta!99").status_code, 401)
        self.assertEqual(post(self.client, "auth/login", "[1]").status_code, 400)

    def test_csrf_e_sessao(self):
        c = Client(enforce_csrf_checks=True)
        token = c.get("/api/v1/bootstrap").json()["data"]["csrf"]
        anterior = c.cookies["vizalis_session"].value
        self.assertEqual(post(c, "auth/cadastro", cadastro()).status_code, 403)
        self.assertEqual(
            post(c, "auth/cadastro", cadastro(), HTTP_X_CSRFTOKEN=token).status_code, 201
        )
        self.assertNotEqual(c.cookies["vizalis_session"].value, anterior)
        self.assertTrue(c.cookies["vizalis_session"]["httponly"])
        self.assertEqual(post(c, "auth/logout", HTTP_X_CSRFTOKEN=token).status_code, 403)
        self.assertEqual(c.get("/api/v1/auth/logout").status_code, 405)
        self.assertNotIn(SENHA, str(c.get(self.me).json()))

    @override_settings(PRIMEIRO_ADMIN_LOCAL=False)
    def test_primeiro_cadastro_publico_sem_privilegios(self):
        self.assertEqual(
            post(self.client, "auth/cadastro", cadastro()).json()["data"]["papel"], "pendente"
        )
        self.assertEqual(self.client.get(self.equipe).status_code, 403)

    def test_limite_temporario(self):
        for _ in range(8):
            self.assertEqual(entrar(self.client, "teste@example.com").status_code, 401)
        self.assertEqual(entrar(self.client, "teste@example.com").status_code, 429)
        LimiteAcesso.objects.update(expira_em=timezone.now() - timedelta(seconds=10))
        self.assertEqual(entrar(self.client, "teste@example.com").status_code, 401)

    def test_trocar_senha_preserva_somente_sessao_atual(self):
        self.preparar()
        entrar(self.client, "admin@example.com")
        url = "auth/alterar-senha"
        self.assertEqual(post(self.admin, url, nova_senha() | {"atual": "errada"}).status_code, 400)
        self.assertEqual(post(self.admin, url, nova_senha() | {"atual": SENHA}).status_code, 200)
        self.assertEqual(self.admin.get(self.me).status_code, 200)
        self.assertEqual(self.client.get(self.me).status_code, 401)
        self.assertEqual(entrar(self.client, "admin@example.com", NOVA).status_code, 200)

    def test_link_por_email_uso_unico_invalida_sessoes(self):
        self.preparar()
        url = "auth/recuperar-senha"
        r1 = post(self.client, url, {"email": "admin@example.com"})
        r2 = post(self.client, url, {"email": "naoexiste@example.com"})
        self.assertEqual(r1.status_code, 202)
        self.assertEqual(r1.json(), r2.json())
        self.assertTrue(executar_uma())
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["admin@example.com"])
        link = re.search(r"https?://\S+", mail.outbox[0].body)[0]
        dados = dict(parse_qsl(urlsplit(link).fragment))
        self.assertNotIn(dados["token"], str(list(Tarefa.objects.values())))
        self.assertNotIn(dados["token"], str(list(Atividade.objects.values())))
        self.assertNotIn(SENHA, str(list(Atividade.objects.values())))
        url = "auth/redefinir-senha"
        self.assertEqual(post(self.client, url, dados | nova_senha()).status_code, 200)
        self.assertEqual(post(self.client, url, dados | nova_senha(SENHA)).status_code, 400)
        self.assertEqual(self.admin.get(self.me).status_code, 401)
        self.assertEqual(entrar(self.client, "admin@example.com").status_code, 401)
        self.assertEqual(entrar(self.client, "admin@example.com", NOVA).status_code, 200)

    def test_expiracao_e_revogacao_invalidam_link(self):
        self.preparar()
        self.aprovar()
        u = Usuario.objects.get(pk=self.pk)
        dados = nova_senha() | {"uid": self.pk, "token": tokens.make_token(u)}
        url = "auth/redefinir-senha"
        with patch.object(tokens, "_now", return_value=tokens._now() + timedelta(minutes=31)):
            self.assertEqual(post(self.client, url, dados).status_code, 400)
        post(self.admin, self.url, {"ativo": False})
        self.aprovar()
        self.assertEqual(post(self.client, url, dados).status_code, 400)

    def test_recuperar_senha_pendente_nao_aprova(self):
        self.preparar()
        u = Usuario.objects.get(pk=self.pk)
        dados = nova_senha() | {"uid": self.pk, "token": tokens.make_token(u)}
        self.assertEqual(post(self.client, "auth/redefinir-senha", dados).status_code, 200)
        self.assertFalse(entrar(self.client, u.email, NOVA).json()["data"]["aprovado"])

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend", EMAIL_HOST="")
    def test_envio_indisponivel_sem_smtp(self):
        resposta = post(self.client, "auth/recuperar-senha", {"email": "teste@example.com"})
        self.assertEqual(resposta.status_code, 503)
        self.assertFalse(Tarefa.objects.exists())

    def test_entrada_posterior_cancela_email_na_fila(self):
        self.preparar()
        post(self.client, "auth/recuperar-senha", {"email": "admin@example.com"})
        u = Usuario.objects.get(pk=self.pk_admin)
        u.last_login += timedelta(minutes=1)
        u.save(update_fields=["last_login"])
        self.assertTrue(executar_uma())
        self.assertFalse(mail.outbox)

    def test_confirmacao_de_senha_incorreta_nao_troca_a_senha(self):
        self.preparar()
        u = Usuario.objects.get(pk=self.pk_admin)
        dados = {
            "uid": self.pk_admin,
            "token": tokens.make_token(u),
            "senha": NOVA,
            "confirmacao": SENHA,
        }
        self.assertEqual(post(self.client, "auth/redefinir-senha", dados).status_code, 400)
        u.refresh_from_db()
        self.assertTrue(u.check_password(SENHA))

    def test_perfil_e_auditoria_nao_incluem_segredos(self):
        self.preparar()
        self.aprovar()
        for url in [self.equipe, self.me, "/api/v1/admin/atividades"]:
            r = self.admin.get(url)
            self.assertEqual(r.status_code, 200)
            self.assertNotIn("password", str(r.json()))
            self.assertNotIn(SENHA, str(r.json()))
            self.assertEqual(r["Cache-Control"], "no-store")
        self.assertEqual(
            self.admin.get("/api/v1/admin/atividades").json()["data"][0]["acao"], "Acesso aprovado"
        )
