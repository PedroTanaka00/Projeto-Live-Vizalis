"""Condições de envio compartilhadas pela conferência, API e fila."""

from decimal import Decimal

from django.conf import settings
from django.utils.crypto import salted_hmac

from loja.integracoes import bling, leituras
from loja.models import Configuracao, ItemPedido, Pedido, PerfilInstagram

Estado = Pedido.Estado
TIPO = "enviar_pedidos"
SITUACAO = "SITUACAO_PENDENTE"
MENSAGENS = {
    "ESCRITA_DESATIVADA": "A criação de vendas está desativada no servidor.",
    "SEM_CONEXAO": "Conecte a conta do Bling em Configurações.",
    "TESTES_PENDENTES": "Conclua as cinco verificações do Bling.",
    "MODO_TESTE": "O modo de teste mantém o envio bloqueado.",
    "CONFIGURACAO_ALTERADA": "A configuração da venda mudou. Confira o Bling antes de continuar.",
    "ESTOQUE_ANTERIOR": "Reprocesse a conferência com a conexão atual do Bling.",
    "SALDO_INSUFICIENTE": "O saldo mudou. Reprocesse a conferência antes de enviar.",
    "PEDIDO_INVALIDO": "Confira o contato, os itens e o total antes de enviar.",
    "PEDIDO_ALTERADO": "O pedido mudou. Atualize a conferência.",
    "PEDIDO_PROTEGIDO": "O pedido está protegido ou não está pronto para envio.",
    "ACESSO_REVOGADO": "A conta que iniciou o envio perdeu o acesso.",
    "VENDA_INCERTA": "O Bling ainda não confirmou a criação. A próxima tentativa apenas consultará a venda.",
    "VENDA_DIVERGENTE": "A referência retornou dados divergentes. Verifique a venda no Bling.",
    "VENDA_RECUSADA": "O Bling recusou a venda. Confira o cadastro, os produtos e as permissões.",
    "LIMITE": "Limite de requisições atingido. Aguarde antes de tentar de novo.",
    "PERMISSAO": "Confira as permissões de leitura e gravação de pedidos no Bling.",
    SITUACAO: "Venda confirmada. Falta confirmar a situação no Bling.",
}


def mensagem(codigo):
    return (
        MENSAGENS.get(
            codigo, "Não foi possível concluir a operação. Confira a integração e tente novamente."
        )
        if codigo
        else ""
    )


def configuracao():
    cfg = Configuracao.objects.select_related("conexaobling").get(pk=1)
    return cfg, getattr(cfg, "conexaobling", None)


def bloqueio(cfg, c):
    if not settings.BLING_ORDER_WRITES_ENABLED:
        return "ESCRITA_DESATIVADA"
    if not bling.conectado(c):
        return "SEM_CONEXAO"
    if not cfg.validada or not leituras.aprovados(cfg):
        return "TESTES_PENDENTES"
    if cfg.modo != "automatico":
        return "MODO_TESTE"
    if cfg.situacao_bling and str(cfg.situacao_bling) not in {
        str(o["id"]) for o in cfg.testes["situacoes"]["opcoes"]
    }:
        return "CONFIGURACAO_ALTERADA"
    return ""


def operacao(p):
    if p.estado == Estado.ENVIADO and p.pedido_bling and p.codigo_erro == SITUACAO:
        return "situacao"
    if (
        p.estado not in (Estado.VALIDO, Estado.ERRO)
        or p.pedido_bling
        or p.enviado_em
        or p.numero_bling
    ):
        return ""
    return "consultar" if p.criacao_incerta else "enviar"


def revisao(p, cfg):
    valor = f"{p.pk}:{p.atualizado_em.isoformat()}:{p.cliente_id}:{p.estado}:{p.total}:{cfg.situacao_bling}"
    return salted_hmac("vizalis.pedido", valor, algorithm="sha256").hexdigest()


def validar(p, live, itens, c):
    """Nunca aceitar preço, destinatário ou quantidade vindos da requisição de envio."""
    if p.criacao_incerta or p.pedido_bling:
        return "" if p.conexao_envio == c.autorizacao else "CONFIGURACAO_ALTERADA"
    if not live.estoque_verificado_em or live.estoque_conexao != c.autorizacao:
        return "ESTOQUE_ANTERIOR"
    perfil = p.grupo.removeprefix("h:")
    if not (
        p.cliente_id
        and p.cliente.contato_bling
        and p.grupo == "h:" + perfil
        and PerfilInstagram.objects.filter(cliente_id=p.cliente_id, perfil=perfil).exists()
        and not p.excecoes
        and p.chave_idempotencia
        and not live.comentarios.filter(
            perfil=perfil, classificacao="ambiguo", revisado=False
        ).exists()
    ):
        return "PEDIDO_INVALIDO"
    total = Decimal(0)
    quantidade = 0
    for i in itens:
        if (
            i.bloqueado
            or i.perfil != perfil
            or not i.produto_bling
            or i.preco is None
            or (i.possivel_duplicidade and not i.duplicidade_revisada)
        ):
            return "PEDIDO_INVALIDO"
        if i.estado == ItemPedido.Estado.ESPERA and not i.alocada:
            continue
        if i.estado != ItemPedido.Estado.ATENDIDO or i.alocada != i.quantidade or i.preco <= 0:
            return "PEDIDO_INVALIDO"
        total += i.alocada * i.preco
        quantidade += i.alocada
    return "" if quantidade and total == p.total else "PEDIDO_INVALIDO"


def detalhes(p, cfg):
    return {
        "revisao": revisao(p, cfg),
        "operacao": operacao(p),
        "numero": p.numero_bling,
        "id_bling": str(p.pedido_bling or ""),
        "tentativas": p.tentativas,
        "enviado_em": p.enviado_em,
        "erro": p.codigo_erro,
        "aviso": mensagem(p.codigo_erro),
        "referencia": p.chave_idempotencia if p.criacao_incerta or p.pedido_bling else "",
    }


def resumo(live, cfg, c):
    tarefa = live.tarefas.filter(tipo=TIPO).order_by("-criado_em").first()
    motivo = bloqueio(cfg, c)
    progresso = None
    if tarefa:
        progresso = {
            "id": tarefa.pk,
            "estado": tarefa.estado,
            "total": len(tarefa.parametros["pedidos"]),
            "hora": tarefa.finalizado_em or tarefa.criado_em,
            "erro": mensagem(tarefa.codigo_erro),
            **tarefa.resultado,
        }
    if not motivo and live.estoque_verificado_em and live.estoque_conexao != c.autorizacao:
        motivo = "ESTOQUE_ANTERIOR"
    return {"habilitado": not motivo, "motivo": mensagem(motivo), "progresso": progresso}


def pode_concluir(live):
    return (
        live.pedidos.filter(estado=Estado.ENVIADO).exists()
        and not live.pedidos.exclude(estado=Estado.ENVIADO, codigo_erro="").exists()
        and not live.comentarios.filter(classificacao="ambiguo", revisado=False).exists()
    )
