import django.db.models.deletion
import django.utils.timezone
import uuid
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("loja", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="SinalWorker",
            fields=[
                ("nome", models.CharField(max_length=40, primary_key=True, serialize=False)),
                ("visto_em", models.DateTimeField(default=django.utils.timezone.now)),
            ],
        ),
        migrations.CreateModel(
            name="Tarefa",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4, editable=False, primary_key=True, serialize=False
                    ),
                ),
                ("tipo", models.CharField(max_length=48)),
                (
                    "estado",
                    models.CharField(
                        choices=[
                            ("aguardando", "Aguardando"),
                            ("executando", "Executando"),
                            ("concluida", "Concluida"),
                            ("falhou", "Falhou"),
                        ],
                        default="aguardando",
                        max_length=16,
                    ),
                ),
                ("sessao_hash", models.CharField(blank=True, max_length=64)),
                ("rastreio", models.UUIDField(default=uuid.uuid4)),
                ("parametros", models.JSONField(default=dict)),
                ("resultado", models.JSONField(default=dict)),
                ("tentativas", models.PositiveSmallIntegerField(default=0)),
                ("criado_em", models.DateTimeField(auto_now_add=True)),
                ("disponivel_em", models.DateTimeField(default=django.utils.timezone.now)),
                ("iniciado_em", models.DateTimeField(null=True)),
                ("finalizado_em", models.DateTimeField(null=True)),
                ("reserva", models.UUIDField(null=True)),
                ("reservado_ate", models.DateTimeField(null=True)),
                ("codigo_erro", models.CharField(blank=True, max_length=50)),
                (
                    "live",
                    models.ForeignKey(
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="tarefas",
                        to="loja.live",
                    ),
                ),
                (
                    "solicitante",
                    models.ForeignKey(
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
        ),
        migrations.CreateModel(
            name="Atividade",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                (
                    "acao",
                    models.CharField(
                        choices=[
                            ("tarefa.enfileirada", "Enfileirada"),
                            ("tarefa.iniciada", "Iniciada"),
                            ("tarefa.concluida", "Concluida"),
                            ("tarefa.nova_tentativa", "Nova Tentativa"),
                            ("tarefa.falhou", "Falhou"),
                        ],
                        max_length=32,
                    ),
                ),
                ("criado_em", models.DateTimeField(auto_now_add=True, db_index=True)),
                ("rastreio", models.UUIDField(db_index=True, default=uuid.uuid4)),
                ("codigo", models.CharField(blank=True, max_length=50)),
                (
                    "live",
                    models.ForeignKey(
                        null=True, on_delete=django.db.models.deletion.SET_NULL, to="loja.live"
                    ),
                ),
                (
                    "usuario",
                    models.ForeignKey(
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "tarefa",
                    models.ForeignKey(
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="atividades",
                        to="infra.tarefa",
                    ),
                ),
            ],
            options={
                "ordering": ["-criado_em", "-pk"],
            },
        ),
        migrations.AddIndex(
            model_name="tarefa",
            index=models.Index(
                fields=["estado", "disponivel_em"], name="infra_taref_estado_518c3b_idx"
            ),
        ),
        migrations.AddIndex(
            model_name="tarefa",
            index=models.Index(
                fields=["estado", "reservado_ate"], name="infra_taref_estado_95b028_idx"
            ),
        ),
        migrations.AddConstraint(
            model_name="tarefa",
            constraint=models.UniqueConstraint(
                condition=models.Q(("estado__in", ["aguardando", "executando"])),
                fields=("live",),
                name="tarefa_ativa_por_live",
            ),
        ),
        migrations.AddConstraint(
            model_name="tarefa",
            constraint=models.UniqueConstraint(
                condition=models.Q(
                    models.Q(("sessao_hash", ""), _negated=True),
                    ("estado__in", ["aguardando", "executando"]),
                ),
                fields=("sessao_hash", "tipo"),
                name="tarefa_ativa_por_sessao",
            ),
        ),
        migrations.AddConstraint(
            model_name="tarefa",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("estado", "executando"), _negated=True),
                    models.Q(("reserva__isnull", False), ("reservado_ate__isnull", False)),
                    _connector="OR",
                ),
                name="execucao_com_reserva",
            ),
        ),
    ]
