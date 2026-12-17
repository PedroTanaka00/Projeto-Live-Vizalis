from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from infra.models import Atividade


class Command(BaseCommand):
    help = "Lista as últimas atividades, sem parâmetros ou dados pessoais."

    def add_arguments(self, parser):
        parser.add_argument("--limite", type=int, default=20)

    def handle(self, *args, **options):
        limite = options["limite"]
        if not 1 <= limite <= 500:
            raise CommandError("Use um limite de 1 a 500.")
        for item in Atividade.objects.all()[:limite]:
            hora = timezone.localtime(item.criado_em).strftime("%d/%m/%Y %H:%M:%S")
            self.stdout.write(
                f"{hora} {item.acao} tarefa={item.tarefa_id} "
                f"rastreio={item.rastreio} codigo={item.codigo or '-'}"
            )
