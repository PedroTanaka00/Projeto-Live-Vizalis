"""Estrutura persistente. A política de agrupamento será definida na conferência."""

import uuid

from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Lower

from .identidade import normalizar_nome


class Registro(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class Cliente(Registro):
    nome = models.CharField(max_length=160)
    nome_busca = models.TextField(blank=True, editable=False)
    documento_cifrado = models.BinaryField(null=True, editable=False)
    documento_indice = models.CharField(max_length=64, blank=True, db_index=True, editable=False)
    contato_bling = models.PositiveBigIntegerField(unique=True, null=True, blank=True)

    def save(self, *args, **kwargs):
        self.nome = " ".join(self.nome.split())
        self.nome_busca = normalizar_nome(self.nome)
        if kwargs.get("update_fields") and "nome" in kwargs["update_fields"]:
            kwargs["update_fields"] = set(kwargs["update_fields"]) | {"nome_busca"}
        return super().save(*args, **kwargs)


class PerfilInstagram(Registro):
    cliente = models.ForeignKey(Cliente, on_delete=models.CASCADE, related_name="perfis")
    perfil = models.CharField(max_length=30)

    class Meta:
        constraints = [
            models.UniqueConstraint(Lower("perfil"), name="instagram_perfil_unico"),
            models.CheckConstraint(
                condition=Q(perfil__regex=r"^[a-z0-9_.]{1,30}$"), name="perfil_normalizado"
            ),
        ]

    def save(self, *args, **kwargs):
        self.perfil = self.perfil.strip().removeprefix("@").lower()
        return super().save(*args, **kwargs)


class Live(Registro):
    class Estado(models.TextChoices):
        RASCUNHO = "rascunho"
        INTERPRETANDO = "interpretando"
        CONFERENCIA = "conferencia"
        CONCLUIDA = "concluida"
        ERRO = "erro"

    titulo = models.CharField(max_length=100)
    data = models.DateField(db_index=True)
    criador = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="lives"
    )
    estado = models.CharField(max_length=16, choices=Estado, default=Estado.RASCUNHO)
    texto_original = models.TextField(blank=True)
    arquivada_em = models.DateTimeField(null=True, blank=True, db_index=True)
    chave_criacao = models.UUIDField(null=True, unique=True, editable=False)
    execucao = models.UUIDField(null=True)
    estoque_verificado_em = models.DateTimeField(null=True)
    estoque_conexao = models.UUIDField(null=True, editable=False)

    class Meta:
        ordering = ["-data", "-criado_em"]
        constraints = [models.CheckConstraint(condition=~Q(titulo=""), name="live_com_titulo")]


class Comentario(Registro):
    live = models.ForeignKey(Live, on_delete=models.CASCADE, related_name="comentarios")
    sequencia = models.PositiveIntegerField()
    perfil = models.CharField(max_length=30, blank=True)
    linha_original = models.TextField()
    texto = models.TextField()
    classificacao = models.CharField(max_length=24, blank=True)
    observacao = models.TextField(blank=True)
    revisado = models.BooleanField(default=False)

    class Meta:
        ordering = ["sequencia"]
        constraints = [
            models.UniqueConstraint(fields=["live", "sequencia"], name="ordem_unica_na_live"),
            models.CheckConstraint(condition=Q(sequencia__gte=1), name="sequencia_positiva"),
        ]


class EventoIA(Registro):
    class Tipo(models.TextChoices):
        ADICIONAR = "adicionar"
        ALTERAR = "alterar"
        CANCELAR = "cancelar"
        REPETIDO = "repetido"
        IGNORAR = "ignorar"
        AMBIGUO = "ambiguo"

    comentario = models.ForeignKey(Comentario, on_delete=models.CASCADE, related_name="eventos")
    ordem = models.PositiveIntegerField()
    tipo = models.CharField(max_length=16, choices=Tipo)
    dados = models.JSONField(default=dict)

    class Meta:
        ordering = ["ordem"]
        constraints = [
            models.UniqueConstraint(fields=["comentario", "ordem"], name="ordem_evento_unica")
        ]


class Pedido(Registro):
    class Estado(models.TextChoices):
        VALIDO = "valido"
        EXCECAO = "excecao"
        ESPERA = "espera"
        ENVIANDO = "enviando"
        ENVIADO = "enviado"
        ERRO = "erro"

    live = models.ForeignKey(Live, on_delete=models.PROTECT, related_name="pedidos")
    cliente = models.ForeignKey(
        Cliente, null=True, on_delete=models.PROTECT, related_name="pedidos"
    )
    grupo = models.CharField(max_length=128)
    chave_idempotencia = models.CharField(max_length=160, unique=True)
    estado = models.CharField(max_length=16, choices=Estado, default=Estado.EXCECAO)
    excecoes = models.JSONField(default=list)
    total = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    pedido_bling = models.PositiveBigIntegerField(null=True, unique=True)
    numero_bling = models.CharField(max_length=64, blank=True)
    criacao_incerta = models.BooleanField(default=False, editable=False)
    situacao_destino = models.PositiveBigIntegerField(null=True, editable=False)
    contato_envio = models.PositiveBigIntegerField(null=True, editable=False)
    conexao_envio = models.UUIDField(null=True, editable=False)
    tentativas = models.PositiveIntegerField(default=0)
    enviado_em = models.DateTimeField(null=True)
    codigo_erro = models.CharField(max_length=64, blank=True)

    class Meta:
        indexes = [models.Index(fields=["live", "estado"])]
        constraints = [
            models.UniqueConstraint(fields=["live", "grupo"], name="grupo_por_live"),
            models.CheckConstraint(condition=Q(total__gte=0), name="total_nao_negativo"),
            models.CheckConstraint(
                condition=~Q(estado="enviado")
                | Q(pedido_bling__isnull=False, enviado_em__isnull=False),
                name="pedido_enviado_identificado",
            ),
        ]


class ItemPedido(Registro):
    class Estado(models.TextChoices):
        PENDENTE = "pendente"
        ATENDIDO = "atendido"
        PARCIAL = "parcial"
        ESPERA = "espera"
        NAO_ENCONTRADO = "nao_encontrado"
        VARIACAO = "variacao"
        SEM_BLING = "sem_bling"
        ERRO_BLING = "erro_bling"

    pedido = models.ForeignKey(Pedido, on_delete=models.CASCADE, related_name="itens")
    origens = models.ManyToManyField(Comentario, related_name="itens", blank=True)
    perfil = models.CharField(max_length=30)
    primeira_sequencia = models.PositiveIntegerField()
    codigo = models.CharField(max_length=80)
    variacao = models.CharField(max_length=100, blank=True)
    produto_bling = models.PositiveBigIntegerField(null=True, db_index=True)
    nome_produto = models.CharField(max_length=255, blank=True)
    preco = models.DecimalField(max_digits=14, decimal_places=2, null=True)
    quantidade = models.PositiveSmallIntegerField(default=1)
    alocada = models.PositiveSmallIntegerField(default=0)
    posicao_espera = models.PositiveIntegerField(null=True)
    saldo_consultado = models.PositiveIntegerField(null=True, editable=False)
    estado = models.CharField(max_length=24, choices=Estado, default=Estado.PENDENTE)
    manual = models.BooleanField(default=False)
    bloqueado = models.BooleanField(default=False)
    possivel_duplicidade = models.BooleanField(default=False)
    duplicidade_revisada = models.BooleanField(default=False)

    class Meta:
        ordering = ["primeira_sequencia", "criado_em", "id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(quantidade__range=(1, 99)), name="quantidade_de_1_a_99"
            ),
            models.CheckConstraint(
                condition=Q(alocada__lte=F("quantidade")), name="alocacao_limitada"
            ),
            models.CheckConstraint(condition=Q(preco__gte=0), name="preco_nao_negativo"),
            models.CheckConstraint(
                condition=Q(primeira_sequencia__gte=1), name="prioridade_positiva"
            ),
            models.CheckConstraint(condition=Q(posicao_espera__gte=1), name="posicao_positiva"),
        ]


class Configuracao(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    modo = models.CharField(
        max_length=12, choices=[("teste", "Teste"), ("automatico", "Automático")], default="teste"
    )
    validada = models.BooleanField(default=False)
    testes = models.JSONField(default=dict)
    situacao_bling = models.PositiveBigIntegerField(null=True)
    teste_gemini = models.JSONField(default=dict)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(id=1), name="configuracao_unica"),
            models.CheckConstraint(
                condition=Q(modo="teste") | Q(modo="automatico", validada=True),
                name="modo_validado",
            ),
        ]


class ConexaoBling(models.Model):
    autorizacao = models.UUIDField(default=uuid.uuid4, editable=False)
    assinatura_app = models.CharField(max_length=64, blank=True)
    configuracao = models.OneToOneField(Configuracao, primary_key=True, on_delete=models.PROTECT)
    tokens_cifrados = models.BinaryField(null=True, editable=False)
    expira_em = models.DateTimeField(null=True)
    bloqueio_ate = models.DateTimeField(null=True)
    estado_oauth_hash = models.CharField(max_length=64, blank=True)
    estado_expira_em = models.DateTimeField(null=True)
    atualizado_em = models.DateTimeField(auto_now=True)


class Importacao(models.Model):
    """Área temporária. Só a execução atual da live pode publicar uma interpretação."""

    live = models.OneToOneField(Live, on_delete=models.CASCADE, related_name="importacao")
    tarefa = models.OneToOneField(
        "infra.Tarefa", on_delete=models.CASCADE, related_name="importacao"
    )
    texto_cifrado = models.BinaryField(null=True, editable=False)
    estado_anterior = models.CharField(max_length=16)
    execucao_anterior = models.UUIDField(null=True)
    total = models.PositiveIntegerField()
    lotes = models.PositiveIntegerField()
    concluidos = models.PositiveIntegerField(default=0)
    identificados = models.PositiveIntegerField()
    modelo = models.CharField(max_length=90, blank=True)


class LoteInterpretado(models.Model):
    importacao = models.ForeignKey(Importacao, on_delete=models.CASCADE, related_name="blocos")
    indice = models.PositiveIntegerField()
    eventos_cifrados = models.BinaryField(editable=False)

    class Meta:
        ordering = ["indice"]
        constraints = [
            models.UniqueConstraint(fields=["importacao", "indice"], name="lote_unico_importacao")
        ]
