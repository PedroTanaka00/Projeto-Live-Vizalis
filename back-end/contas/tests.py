from django.db import IntegrityError, transaction
from django.test import TestCase

from .models import Usuario


class TesteUsuario(TestCase):
    def test_email_normalizado_senha_protegida_e_acesso_pendente(self):
        u = Usuario.objects.create_user(" Nome@Example.com ", "somente-teste")
        self.assertEqual(u.email, "nome@example.com")
        self.assertTrue(u.check_password("somente-teste"))
        self.assertNotEqual(u.password, "somente-teste")
        self.assertFalse(u.is_active)
        self.assertEqual(u.papel, "pendente")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Usuario.objects.create_user("NOME@example.com")

    def test_pendente_nao_pode_ser_ativado(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Usuario.objects.create_user("bloqueado@example.com", is_active=True)
