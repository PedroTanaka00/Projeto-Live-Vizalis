import logging
import time

from django.core.management.base import BaseCommand
from django.db import OperationalError, close_old_connections, connections

from infra.fila import INTERVALO_SINAL, executar_uma, sinalizar

log = logging.getLogger("vizalis.worker")


class Command(BaseCommand):
    help = "Consome a fila persistida no PostgreSQL. Use --once para um único ciclo."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true")

    def handle(self, *args, **options):
        proximo = 0
        while True:
            try:
                if not options["once"]:
                    close_old_connections()
                if time.monotonic() >= proximo:
                    sinalizar()
                    proximo = time.monotonic() + INTERVALO_SINAL
                processou = executar_uma()
                if options["once"]:
                    return
                if not processou:
                    time.sleep(1)
            except OperationalError:
                connections.close_all()
                log.error("PostgreSQL indisponível para o worker.")
                if options["once"]:
                    raise
                time.sleep(5)
            except KeyboardInterrupt:
                return
