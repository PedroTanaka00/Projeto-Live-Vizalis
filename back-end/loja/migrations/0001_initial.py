import django.db.models.deletion
import django.db.models.functions.text
import uuid
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Cliente",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4, editable=False, primary_key=True, serialize=False
                    ),
                ),
                ("criado_em", models.DateTimeField(auto_now_add=True)),
                ("atualizado_em", models.DateTimeField(auto_now=True)),
                ("nome", models.CharField(max_length=160)),
                ("documento_cifrado", models.BinaryField(null=True)),
                (
                    "contato_bling",
                    models.PositiveBigIntegerField(blank=True, null=True, unique=True),
                ),
            ],
            options={
                "abstract": False,
            },
        ),
        migrations.CreateModel(
            name="Comentario",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4, editable=False, primary_key=True, serialize=False
                    ),
                ),
                ("criado_em", models.DateTimeField(auto_now_add=True)),
                ("atualizado_em", models.DateTimeField(auto_now=True)),
                ("sequencia", models.PositiveIntegerField()),
                ("perfil", models.CharField(blank=True, max_length=30)),
                ("linha_original", models.TextField()),
                ("texto", models.TextField()),
                ("classificacao", models.CharField(blank=True, max_length=24)),
                ("observacao", models.TextField(blank=True)),
                ("revisado", models.BooleanField(default=False)),
            ],
            options={
                "ordering": ["sequencia"],
            },
        ),
        migrations.CreateModel(
            name="Configuracao",
            fields=[
                (
                    "id",
                    models.PositiveSmallIntegerField(
                        default=1, editable=False, primary_key=True, serialize=False
                    ),
                ),
                (
                    "modo",
                    models.CharField(
                        choices=[("teste", "Teste"), ("automatico", "Automático")],
                        default="teste",
                        max_length=12,
                    ),
                ),
                ("validada", models.BooleanField(default=False)),
                ("testes", models.JSONField(default=dict)),
                ("situacao_bling", models.PositiveBigIntegerField(null=True)),
            ],
        ),
        migrations.CreateModel(
            name="EventoIA",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4, editable=False, primary_key=True, serialize=False
                    ),
                ),
                ("criado_em", models.DateTimeField(auto_now_add=True)),
                ("atualizado_em", models.DateTimeField(auto_now=True)),
                ("ordem", models.PositiveIntegerField()),
                (
                    "tipo",
                    models.CharField(
                        choices=[
                            ("adicionar", "Adicionar"),
                            ("alterar", "Alterar"),
                            ("cancelar", "Cancelar"),
                            ("repetido", "Repetido"),
                            ("ignorar", "Ignorar"),
                            ("ambiguo", "Ambiguo"),
                        ],
                        max_length=16,
                    ),
                ),
                ("dados", models.JSONField(default=dict)),
            ],
            options={
                "ordering": ["ordem"],
            },
        ),
        migrations.CreateModel(
            name="ItemPedido",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4, editable=False, primary_key=True, serialize=False
                    ),
                ),
                ("criado_em", models.DateTimeField(auto_now_add=True)),
                ("atualizado_em", models.DateTimeField(auto_now=True)),
                ("perfil", models.CharField(max_length=30)),
                ("primeira_sequencia", models.PositiveIntegerField()),
                ("codigo", models.CharField(max_length=80)),
                ("variacao", models.CharField(blank=True, max_length=100)),
                ("produto_bling", models.PositiveBigIntegerField(db_index=True, null=True)),
                ("nome_produto", models.CharField(blank=True, max_length=255)),
                ("preco", models.DecimalField(decimal_places=2, max_digits=14, null=True)),
                ("quantidade", models.PositiveSmallIntegerField(default=1)),
                ("alocada", models.PositiveSmallIntegerField(default=0)),
                ("posicao_espera", models.PositiveIntegerField(null=True)),
                (
                    "estado",
                    models.CharField(
                        choices=[
                            ("pendente", "Pendente"),
                            ("atendido", "Atendido"),
                            ("parcial", "Parcial"),
                            ("espera", "Espera"),
                            ("nao_encontrado", "Nao Encontrado"),
                            ("variacao", "Variacao"),
                            ("sem_bling", "Sem Bling"),
                            ("erro_bling", "Erro Bling"),
                        ],
                        default="pendente",
                        max_length=24,
                    ),
                ),
                ("manual", models.BooleanField(default=False)),
                ("bloqueado", models.BooleanField(default=False)),
                ("possivel_duplicidade", models.BooleanField(default=False)),
                ("duplicidade_revisada", models.BooleanField(default=False)),
            ],
            options={
                "ordering": ["primeira_sequencia", "criado_em", "id"],
            },
        ),
        migrations.CreateModel(
            name="Live",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4, editable=False, primary_key=True, serialize=False
                    ),
                ),
                ("criado_em", models.DateTimeField(auto_now_add=True)),
                ("atualizado_em", models.DateTimeField(auto_now=True)),
                ("titulo", models.CharField(max_length=100)),
                ("data", models.DateField(db_index=True)),
                (
                    "estado",
                    models.CharField(
                        choices=[
                            ("rascunho", "Rascunho"),
                            ("interpretando", "Interpretando"),
                            ("conferencia", "Conferencia"),
                            ("concluida", "Concluida"),
                            ("erro", "Erro"),
                        ],
                        default="rascunho",
                        max_length=16,
                    ),
                ),
                ("texto_original", models.TextField(blank=True)),
                ("execucao", models.UUIDField(null=True)),
                ("estoque_verificado_em", models.DateTimeField(null=True)),
            ],
            options={
                "ordering": ["-data", "-criado_em"],
            },
        ),
        migrations.CreateModel(
            name="Pedido",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4, editable=False, primary_key=True, serialize=False
                    ),
                ),
                ("criado_em", models.DateTimeField(auto_now_add=True)),
                ("atualizado_em", models.DateTimeField(auto_now=True)),
                ("grupo", models.CharField(max_length=128)),
                ("chave_idempotencia", models.CharField(max_length=160, unique=True)),
                (
                    "estado",
                    models.CharField(
                        choices=[
                            ("valido", "Valido"),
                            ("excecao", "Excecao"),
                            ("espera", "Espera"),
                            ("enviando", "Enviando"),
                            ("enviado", "Enviado"),
                            ("erro", "Erro"),
                        ],
                        default="excecao",
                        max_length=16,
                    ),
                ),
                ("excecoes", models.JSONField(default=list)),
                ("total", models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                ("pedido_bling", models.PositiveBigIntegerField(null=True, unique=True)),
                ("numero_bling", models.CharField(blank=True, max_length=64)),
                ("tentativas", models.PositiveIntegerField(default=0)),
                ("enviado_em", models.DateTimeField(null=True)),
                ("codigo_erro", models.CharField(blank=True, max_length=64)),
            ],
        ),
        migrations.CreateModel(
            name="PerfilInstagram",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4, editable=False, primary_key=True, serialize=False
                    ),
                ),
                ("criado_em", models.DateTimeField(auto_now_add=True)),
                ("atualizado_em", models.DateTimeField(auto_now=True)),
                ("perfil", models.CharField(max_length=30)),
            ],
        ),
        migrations.CreateModel(
            name="ConexaoBling",
            fields=[
                (
                    "configuracao",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.PROTECT,
                        primary_key=True,
                        serialize=False,
                        to="loja.configuracao",
                    ),
                ),
                ("tokens_cifrados", models.BinaryField(null=True)),
                ("expira_em", models.DateTimeField(null=True)),
                ("bloqueio_ate", models.DateTimeField(null=True)),
                ("estado_oauth_hash", models.CharField(blank=True, max_length=64)),
                ("estado_expira_em", models.DateTimeField(null=True)),
                ("atualizado_em", models.DateTimeField(auto_now=True)),
            ],
        ),
        migrations.AddConstraint(
            model_name="configuracao",
            constraint=models.CheckConstraint(
                condition=models.Q(("id", 1)), name="configuracao_unica"
            ),
        ),
        migrations.AddConstraint(
            model_name="configuracao",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("modo", "teste"),
                    models.Q(("modo", "automatico"), ("validada", True)),
                    _connector="OR",
                ),
                name="modo_validado",
            ),
        ),
        migrations.AddField(
            model_name="eventoia",
            name="comentario",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="eventos",
                to="loja.comentario",
            ),
        ),
        migrations.AddField(
            model_name="itempedido",
            name="origens",
            field=models.ManyToManyField(blank=True, related_name="itens", to="loja.comentario"),
        ),
        migrations.AddField(
            model_name="live",
            name="criador",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="lives",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name="comentario",
            name="live",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="comentarios",
                to="loja.live",
            ),
        ),
        migrations.AddField(
            model_name="pedido",
            name="cliente",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="pedidos",
                to="loja.cliente",
            ),
        ),
        migrations.AddField(
            model_name="pedido",
            name="live",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT, related_name="pedidos", to="loja.live"
            ),
        ),
        migrations.AddField(
            model_name="itempedido",
            name="pedido",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE, related_name="itens", to="loja.pedido"
            ),
        ),
        migrations.AddField(
            model_name="perfilinstagram",
            name="cliente",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="perfis",
                to="loja.cliente",
            ),
        ),
        migrations.AddConstraint(
            model_name="eventoia",
            constraint=models.UniqueConstraint(
                fields=("comentario", "ordem"), name="ordem_evento_unica"
            ),
        ),
        migrations.AddConstraint(
            model_name="live",
            constraint=models.CheckConstraint(
                condition=models.Q(("titulo", ""), _negated=True), name="live_com_titulo"
            ),
        ),
        migrations.AddConstraint(
            model_name="comentario",
            constraint=models.UniqueConstraint(
                fields=("live", "sequencia"), name="ordem_unica_na_live"
            ),
        ),
        migrations.AddConstraint(
            model_name="comentario",
            constraint=models.CheckConstraint(
                condition=models.Q(("sequencia__gte", 1)), name="sequencia_positiva"
            ),
        ),
        migrations.AddIndex(
            model_name="pedido",
            index=models.Index(fields=["live", "estado"], name="loja_pedido_live_id_9d88a3_idx"),
        ),
        migrations.AddConstraint(
            model_name="pedido",
            constraint=models.UniqueConstraint(fields=("live", "grupo"), name="grupo_por_live"),
        ),
        migrations.AddConstraint(
            model_name="pedido",
            constraint=models.CheckConstraint(
                condition=models.Q(("total__gte", 0)), name="total_nao_negativo"
            ),
        ),
        migrations.AddConstraint(
            model_name="pedido",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("estado", "enviado"), _negated=True),
                    models.Q(("enviado_em__isnull", False), ("pedido_bling__isnull", False)),
                    _connector="OR",
                ),
                name="pedido_enviado_identificado",
            ),
        ),
        migrations.AddConstraint(
            model_name="itempedido",
            constraint=models.CheckConstraint(
                condition=models.Q(("quantidade__range", (1, 99))), name="quantidade_de_1_a_99"
            ),
        ),
        migrations.AddConstraint(
            model_name="itempedido",
            constraint=models.CheckConstraint(
                condition=models.Q(("alocada__lte", models.F("quantidade"))),
                name="alocacao_limitada",
            ),
        ),
        migrations.AddConstraint(
            model_name="itempedido",
            constraint=models.CheckConstraint(
                condition=models.Q(("preco__gte", 0)), name="preco_nao_negativo"
            ),
        ),
        migrations.AddConstraint(
            model_name="itempedido",
            constraint=models.CheckConstraint(
                condition=models.Q(("primeira_sequencia__gte", 1)), name="prioridade_positiva"
            ),
        ),
        migrations.AddConstraint(
            model_name="itempedido",
            constraint=models.CheckConstraint(
                condition=models.Q(("posicao_espera__gte", 1)), name="posicao_positiva"
            ),
        ),
        migrations.AddConstraint(
            model_name="perfilinstagram",
            constraint=models.UniqueConstraint(
                django.db.models.functions.text.Lower("perfil"), name="instagram_perfil_unico"
            ),
        ),
        migrations.AddConstraint(
            model_name="perfilinstagram",
            constraint=models.CheckConstraint(
                condition=models.Q(("perfil__regex", "^[a-z0-9_.]{1,30}$")),
                name="perfil_normalizado",
            ),
        ),
    ]
