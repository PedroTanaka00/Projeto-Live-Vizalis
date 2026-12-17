import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone


class Tarefa(models.Model):
    class Estado(models.TextChoices):
        AGUARDANDO = "aguardando"
        EXECUTANDO = "executando"
        CONCLUIDA = "concluida"
        FALHOU = "falhou"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tipo = models.CharField(max_length=48)
    estado = models.CharField(max_length=16, choices=Estado, default=Estado.AGUARDANDO)
    live = models.ForeignKey(
        "loja.Live", null=True, on_delete=models.PROTECT, related_name="tarefas"
    )
    solicitante = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    sessao_hash = models.CharField(max_length=64, blank=True)
    rastreio = models.UUIDField(default=uuid.uuid4)
    parametros = models.JSONField(default=dict)
    resultado = models.JSONField(default=dict)
    tentativas = models.PositiveSmallIntegerField(default=0)
    criado_em = models.DateTimeField(auto_now_add=True)
    disponivel_em = models.DateTimeField(default=timezone.now)
    iniciado_em = models.DateTimeField(null=True)
    finalizado_em = models.DateTimeField(null=True)
    reserva = models.UUIDField(null=True)
    reservado_ate = models.DateTimeField(null=True)
    codigo_erro = models.CharField(max_length=50, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["estado", "disponivel_em"]),
            models.Index(fields=["estado", "reservado_ate"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["live"],
                condition=Q(estado__in=["aguardando", "executando"]),
                name="tarefa_ativa_por_live",
            ),
            models.UniqueConstraint(
                fields=["sessao_hash", "tipo"],
                condition=~Q(sessao_hash="") & Q(estado__in=["aguardando", "executando"]),
                name="tarefa_ativa_por_sessao",
            ),
            models.CheckConstraint(
                condition=~Q(estado="executando")
                | Q(reserva__isnull=False, reservado_ate__isnull=False),
                name="execucao_com_reserva",
            ),
        ]


class Atividade(models.Model):
    class Acao(models.TextChoices):
        ENFILEIRADA = "tarefa.enfileirada"
        INICIADA = "tarefa.iniciada"
        CONCLUIDA = "tarefa.concluida"
        NOVA_TENTATIVA = "tarefa.nova_tentativa"
        FALHOU = "tarefa.falhou"
        CADASTRO = "conta.cadastro", "Cadastro realizado"
        LOGIN = "conta.login", "Entrada no sistema"
        LOGOUT = "conta.logout", "Saída do sistema"
        APROVACAO = "conta.aprovacao", "Acesso aprovado"
        REVOGACAO = "conta.revogacao", "Acesso revogado"
        RECUPERACAO = "conta.recuperacao", "Recuperação solicitada"
        REDEFINICAO = "conta.redefinicao", "Senha redefinida"
        ALTERACAO = "conta.alteracao", "Senha alterada"
        VENDA_SOLICITADA = "bling.envio", "Envio de vendas solicitado"
        VENDA_CRIADA = "bling.venda", "Pedido de venda criado"
        VENDA_LOCALIZADA = "bling.localizada", "Pedido existente confirmado"
        VENDA_FALHOU = "bling.falha_envio", "Falha no envio de pedido"
        SITUACAO_VENDA = "bling.situacao_pedido", "Atualização da situação de venda"
        BLING_INICIO = "bling.inicio", "Autorização do Bling solicitada"
        BLING_CONEXAO = "bling.conexao", "Conexão com o Bling"
        BLING_SAIDA = "bling.saida", "Desconexão do Bling"
        BLING_AUTH = "bling.autenticacao", "Teste de autenticação"
        BLING_CLIENTES = "bling.clientes", "Consulta de clientes"
        BLING_PRODUTOS = "bling.produtos", "Consulta de produto"
        BLING_ESTOQUE = "bling.estoque", "Consulta de estoque"
        BLING_SITUACOES = "bling.situacoes", "Consulta de situações de venda"
        BLING_SITUACAO = "bling.situacao", "Situação de venda selecionada"
        MODO_TESTE = "bling.modo_teste", "Modo de teste"
        MODO_AUTO = "bling.modo_automatico", "Modo automático"
        GEMINI = "gemini.teste", "Teste de interpretação do Gemini"
        ESTOQUE_LIVE = "live.estoque", "Conferência de estoque"
        ITEM_ADICIONADO = "item.adicionar", "Item incluído"
        ITEM_EDITADO = "item.editar", "Item corrigido"
        ITEM_REMOVIDO = "item.excluir", "Item removido"
        DUPLICIDADE = "item.duplicidade", "Duplicidade conferida"
        COMENTARIO_REVISTO = "comentario.revisado", "Comentário revisado"
        IMPORTAR = "live.importar", "Processamento de comentários solicitado"
        INTERPRETAR = "live.interpretar", "Comentários interpretados"
        IMPORTACAO_FALHOU = "live.falha_importacao", "Falha na interpretação de comentários"
        LIVE_CRIADA = "live.criada", "Live criada"
        LIVE_EDITADA = "live.editada", "Live editada"
        LIVE_RASCUNHO = "live.rascunho", "Rascunho de comentários salvo"
        LIVE_ARQUIVADA = "live.arquivada", "Live arquivada"
        LIVE_RESTAURADA = "live.restaurada", "Live restaurada"
        CLIENTE_NOVA = "cliente.criada", "Cliente cadastrada"
        CLIENTE_EDITADA = "cliente.editada", "Cadastro atualizado"
        CLIENTE_EXCLUIDA = "cliente.excluida", "Cadastro excluído"
        PERFIL_VINCULADO = "cliente.vinculo", "Perfil vinculado"
        PERFIL_TRANSFERIDO = "cliente.transferencia", "Perfil transferido"
        PERFIL_REMOVIDO = "cliente.desvinculo", "Perfil desvinculado"
        CONTATO_BLING = "cliente.bling", "Contato Bling vinculado"
        BUSCA_BLING = "bling.busca_contatos", "Pesquisa de contatos"

    acao = models.CharField(max_length=32, choices=Acao)
    criado_em = models.DateTimeField(auto_now_add=True, db_index=True)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    conta_afetada = models.UUIDField(null=True)
    pedido_referencia = models.UUIDField(null=True, editable=False)
    cliente_referencia = models.UUIDField(null=True, editable=False)
    live = models.ForeignKey("loja.Live", null=True, on_delete=models.SET_NULL)
    tarefa = models.ForeignKey(
        Tarefa, null=True, on_delete=models.SET_NULL, related_name="atividades"
    )
    rastreio = models.UUIDField(db_index=True, default=uuid.uuid4)
    codigo = models.CharField(max_length=50, blank=True)

    class Meta:
        ordering = ["-criado_em", "-pk"]


class SinalWorker(models.Model):
    nome = models.CharField(max_length=40, primary_key=True)
    visto_em = models.DateTimeField(default=timezone.now)
