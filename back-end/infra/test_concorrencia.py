from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from django.db import connections
from django.test import TransactionTestCase

from infra import fila
from infra.models import Atividade


class TesteConcorrencia(TransactionTestCase):
    def test_dois_workers_disputando_a_mesma_tarefa(self):
        tarefa = fila.enfileirar("diagnostico")
        barreira = Barrier(2, timeout=15)

        def disputar():
            try:
                barreira.wait()
                reservada = fila.reservar()
                return reservada.pk if reservada else None
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            futuros = [pool.submit(disputar) for _ in range(2)]
            self.assertCountEqual([f.result() for f in futuros], [tarefa.pk, None])
        tarefa.refresh_from_db()
        self.assertEqual(tarefa.tentativas, 1)
        self.assertEqual(tarefa.atividades.filter(acao=Atividade.Acao.INICIADA).count(), 1)
