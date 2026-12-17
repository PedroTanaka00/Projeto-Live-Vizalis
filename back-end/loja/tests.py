from datetime import date

from django.db import IntegrityError, transaction
from django.test import TestCase

from contas.models import Usuario

from .models import (
    Cliente,
    Comentario,
    Configuracao,
    EventoIA,
    ItemPedido,
    Live,
    Pedido,
    PerfilInstagram,
)


class TesteBanco(TestCase):
    @classmethod
    def setUpTestData(cls):
        u = Usuario.objects.create_user("exemplo@example.com")
        cls.live = Live.objects.create(criador=u, titulo="Teste", data=date.today())
        cls.cliente = Cliente.objects.create(nome="Teste")
        cls.pedido = Pedido.objects.create(
            live=cls.live, grupo="a", chave_idempotencia="x", cliente=cls.cliente
        )

    def test_configuracao_inicial_sem_escrita(self):
        conf = Configuracao.objects.get(pk=1)
        self.assertEqual(conf.modo, "teste")
        self.assertFalse(conf.validada)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Configuracao.objects.filter(pk=1).update(modo="automatico")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Configuracao.objects.create(pk=2)

    def test_relacoes_do_comentario_ate_o_pedido(self):
        c = Comentario.objects.create(
            live=self.live,
            sequencia=1,
            perfil="teste",
            linha_original="@teste: ABC12",
            texto="ABC12",
        )
        evento = EventoIA.objects.create(
            comentario=c, ordem=1, tipo="adicionar", dados={"codigo": "ABC12"}
        )
        item = ItemPedido.objects.create(
            pedido=self.pedido, perfil="teste", primeira_sequencia=1, codigo="ABC12"
        )
        item.origens.add(c)
        self.assertEqual(self.pedido.itens.get().origens.get().eventos.get(), evento)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Comentario.objects.create(live=self.live, sequencia=1, texto="duplicado")

    def test_perfil_unico_e_varios_por_cliente(self):
        perfil = PerfilInstagram.objects.create(cliente=self.cliente, perfil="@Teste")
        self.assertEqual(perfil.perfil, "teste")
        PerfilInstagram.objects.create(cliente=self.cliente, perfil="segundo")
        with self.assertRaises(IntegrityError), transaction.atomic():
            PerfilInstagram.objects.create(cliente=self.cliente, perfil="teste")

    def test_alocacao_quantidades_e_preco(self):
        for dados in ({"quantidade": 0}, {"quantidade": 100}, {"alocada": 2}, {"preco": -1}):
            with self.subTest(dados=dados), self.assertRaises(IntegrityError), transaction.atomic():
                ItemPedido.objects.create(
                    pedido=self.pedido,
                    perfil="teste",
                    primeira_sequencia=1,
                    codigo="ABC12",
                    **dados,
                )

    def test_identidade_e_confirmacao_de_envio(self):
        for grupo, chave in (("a", "outra"), ("b", "x")):
            with self.assertRaises(IntegrityError), transaction.atomic():
                Pedido.objects.create(live=self.live, grupo=grupo, chave_idempotencia=chave)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Pedido.objects.filter(pk=self.pedido.pk).update(estado="enviado")
