import hashlib
import json
import time
from contextlib import contextmanager

from django.conf import settings
from django.db import connection, transaction
from django.utils import timezone

from contas.models import Usuario
from infra import fila
from infra.models import Atividade, Tarefa
from infra.segredos import cifrar, decifrar
from loja.integracoes.http import Falha
from loja.lives.servicos import (
    ATIVAS,
    ENVIO,
    Problema,
    conferir_texto,
    localizar,
    permissoes,
    registrar,
)
from loja.models import Importacao, Live, LoteInterpretado

from . import interpretador, leitura, publicacao

TIPO = "interpretar_live"
LOTE_REDUZIDO = 10
MENSAGENS = {
    "GEMINI_SEM_CHAVE": "Configure a chave do Gemini no servidor.",
    "MODELO_INVALIDO": "Verifique o modelo configurado para o Gemini.",
    "MODELO_INDISPONIVEL": "Modelo indisponível. Verifique a configuração do Gemini.",
    "GEMINI_RECUSOU": "O Gemini recusou a consulta. Verifique a chave e o modelo.",
    "GEMINI_RESPOSTA": "O Gemini retornou um lote incompleto ou inválido. Revise os comentários e tente de novo.",
    "LIMITE": "O Gemini atingiu o limite de consultas. Aguarde antes de tentar novamente.",
    "PERMISSAO": "A chave não tem acesso ao Gemini. Verifique a integração.",
    "CONEXAO": "Não foi possível conectar ao Gemini.",
    "INDISPONIVEL": "O Gemini está temporariamente indisponível.",
    "ACESSO_REVOGADO": "A conta que iniciou a importação perdeu o acesso.",
    "LIVE_PROTEGIDA": "Esta live não pode mais ser reimportada.",
    "RESERVA_EXPIRADA": "O processamento foi interrompido. Tente novamente.",
}


def situacao(registro):
    t = registro.tarefa
    return {
        "id": t.pk,
        "estado": t.estado,
        "lotes": registro.lotes,
        "concluidos": registro.concluidos,
        "comentarios": registro.total,
        "identificados": registro.identificados,
        "tentativas": t.tentativas,
        "resultado": t.resultado,
        "codigo": t.codigo_erro,
        "mensagem": MENSAGENS.get(t.codigo_erro, "Não foi possível concluir a importação.")
        if t.codigo_erro
        else "",
        "worker": fila.worker_ativo() if t.estado in ATIVAS else True,
    }


def atual(live_id):
    registro = Importacao.objects.filter(live_id=live_id).select_related("tarefa").first()
    return situacao(registro) if registro else None


def texto_da_importacao(registro, tarefa, live):
    """Uma reimportação sem edição reutiliza o original salvo e confere sua versão."""
    if registro.texto_cifrado is not None:
        return decifrar(registro.texto_cifrado)
    texto = live.texto_original
    if tarefa.parametros.get("original_sha256") != hashlib.sha256(texto.encode()).hexdigest():
        raise fila.Interrompida("LIVE_PROTEGIDA")
    return texto


@transaction.atomic
def preparar(request, pk, dados):
    if set(dados) - {"texto", "versao", "reimportar"}:
        raise Problema("Dados de importação inválidos.")
    live = localizar(pk, True)
    if live.estado == Live.Estado.INTERPRETANDO or live.tarefas.filter(estado__in=ATIVAS).exists():
        raise Problema("Já existe uma operação em andamento nesta live.", "LIVE_EM_USO", 409)
    if dados.get("versao") != live.atualizado_em.isoformat():
        raise Problema(
            "A live foi alterada. Confira a versão mais recente antes de processar.",
            "LIVE_ALTERADA",
            409,
        )
    if not permissoes(live)["editar"]:
        raise Problema(
            "Esta live não permite importação. Verifique o arquivo e os envios.",
            "LIVE_PROTEGIDA",
            409,
        )
    reimportar = live.pedidos.exists() or live.comentarios.exists()
    if reimportar and dados.get("reimportar") is not True:
        raise Problema(
            "Confirme a substituição dos comentários e das correções anteriores.",
            "CONFIRMAR_REIMPORTACAO",
            409,
        )
    texto = conferir_texto(dados.get("texto", live.texto_original), 150000)
    mensagens = leitura.ler(texto)
    lotes = list(interpretador.lotes(mensagens))
    if lotes:
        interpretador.validar_configuracao()
    reutilizar = reimportar and texto == live.texto_original
    parametros = {}
    if reutilizar:
        parametros["original_sha256"] = hashlib.sha256(texto.encode()).hexdigest()
        if Importacao.objects.filter(
            live=live,
            tarefa__estado=Tarefa.Estado.FALHOU,
            tarefa__codigo_erro__in=["GEMINI_RESPOSTA", "CONEXAO"],
        ).exists():
            parametros["reduzir_lotes"] = True
    tarefa = fila.enfileirar(
        TIPO,
        live=live,
        usuario=request.user,
        rastreio=request.rastreio,
        parametros=parametros,
    )
    # Uma importação concluída já está materializada nas tabelas da live.
    Importacao.objects.filter(live=live).delete()
    registro = Importacao.objects.create(
        live=live,
        tarefa=tarefa,
        texto_cifrado=None if reutilizar else cifrar(texto),
        estado_anterior=live.estado,
        execucao_anterior=live.execucao,
        total=len(mensagens),
        lotes=len(lotes),
        identificados=sum(map(len, lotes)),
        modelo=settings.GEMINI_MODEL if lotes else "",
    )
    if not reimportar:
        live.texto_original = texto
    live.execucao = tarefa.pk
    live.estado = Live.Estado.INTERPRETANDO
    live.save(update_fields=["estado", "execucao", "texto_original", "atualizado_em"])
    registrar(request, live, Atividade.Acao.IMPORTAR)
    return situacao(registro)


def renovar(tarefa):
    if not fila.renovar(tarefa):
        raise fila.Interrompida("RESERVA_EXPIRADA")
    if (
        not tarefa.solicitante_id
        or not Usuario.objects.filter(
            pk=tarefa.solicitante_id, is_active=True, papel__in=["admin", "equipe"]
        ).exists()
    ):
        raise fila.Interrompida("ACESSO_REVOGADO")


@contextmanager
def vez_gemini(tarefa):
    # Trava de sessão entre workers, sem transação aberta durante a espera pela rede.
    with connection.cursor() as cursor:
        while True:
            renovar(tarefa)
            cursor.execute("SELECT pg_try_advisory_lock(723401, 6)")
            if cursor.fetchone()[0]:
                break
            time.sleep(1)
        try:
            yield
        finally:
            cursor.execute("SELECT pg_advisory_unlock(723401, 6)")


@transaction.atomic
def salvar_lote(tarefa, indice, eventos):
    atual = (
        Tarefa.objects.select_for_update()
        .filter(
            pk=tarefa.pk,
            reserva=tarefa.reserva,
            estado=Tarefa.Estado.EXECUTANDO,
            reservado_ate__gt=timezone.now(),
        )
        .first()
    )
    if not atual:
        raise fila.Interrompida("RESERVA_EXPIRADA")
    registro = Importacao.objects.get(tarefa=atual, concluidos=indice)
    LoteInterpretado.objects.create(
        importacao=registro, indice=indice, eventos_cifrados=cifrar(json.dumps(eventos))
    )
    registro.concluidos += 1
    registro.save(update_fields=["concluidos"])


def interpretar_lote(tarefa, lote):
    """Repete um lote grande incompleto em partes, sem renumerar as mensagens."""
    reduzir = tarefa.parametros.get("reduzir_lotes") or tarefa.codigo_erro == "CONEXAO"
    if not reduzir or len(lote) <= LOTE_REDUZIDO:
        try:
            with vez_gemini(tarefa):
                return interpretador.interpretar(lote)
        except Falha as exc:
            if exc.codigo != "GEMINI_RESPOSTA" or len(lote) <= LOTE_REDUZIDO:
                raise
    eventos = []
    for inicio in range(0, len(lote), LOTE_REDUZIDO):
        with vez_gemini(tarefa):
            eventos.extend(interpretador.interpretar(lote[inicio : inicio + LOTE_REDUZIDO]))
    return eventos


def interpretar(tarefa):
    renovar(tarefa)
    registro = Importacao.objects.get(
        tarefa=tarefa, live__execucao=tarefa.pk, live__estado=Live.Estado.INTERPRETANDO
    )
    mensagens = leitura.ler(texto_da_importacao(registro, tarefa, registro.live))
    if registro.lotes and registro.modelo != settings.GEMINI_MODEL:
        raise fila.Interrompida("MODELO_INVALIDO")
    for indice, lote in enumerate(interpretador.lotes(mensagens)):
        if indice < registro.concluidos:
            continue
        try:
            eventos = interpretar_lote(tarefa, lote)
        except Falha as exc:
            raise fila.Interrompida(
                exc.codigo,
                exc.codigo in {"LIMITE", "INDISPONIVEL", "CONEXAO"},
                getattr(exc, "aguardar", 0),
            ) from None
        except Problema as exc:
            raise fila.Interrompida(exc.codigo) from None
        salvar_lote(tarefa, indice, eventos)
    renovar(tarefa)
    return {}


def limpar(registro):
    registro.blocos.all().delete()
    registro.texto_cifrado = None
    registro.save(update_fields=["texto_cifrado"])


def publicar(tarefa):
    """Executado dentro da transação de confirmação da reserva da fila."""
    live = localizar(tarefa.live_id, True)
    registro = Importacao.objects.get(tarefa=tarefa)
    if live.execucao != tarefa.id or live.estado != Live.Estado.INTERPRETANDO or live.arquivada_em:
        raise fila.Interrompida("LIVE_PROTEGIDA")
    if not tarefa.solicitante or not tarefa.solicitante.aprovado:
        raise fila.Interrompida("ACESSO_REVOGADO")
    # Confere novamente depois das chamadas externas e antes de substituir qualquer dado.
    list(live.pedidos.select_for_update().values_list("pk", flat=True))
    if live.pedidos.filter(ENVIO).exists() or live.pedidos.filter(itens__bloqueado=True).exists():
        raise fila.Interrompida("LIVE_PROTEGIDA")
    texto = texto_da_importacao(registro, tarefa, live)
    mensagens = leitura.ler(texto)
    blocos = list(interpretador.lotes(mensagens))
    salvos = list(registro.blocos.all())
    if not len(blocos) == len(salvos) == registro.concluidos == registro.lotes:
        raise fila.Interrompida("GEMINI_RESPOSTA")
    eventos = []
    for indice, (bloco, salvo) in enumerate(zip(blocos, salvos)):
        if salvo.indice != indice:
            raise fila.Interrompida("GEMINI_RESPOSTA")
        eventos.extend(
            interpretador.validar(
                {"eventos": json.loads(decifrar(salvo.eventos_cifrados))}, [seq for seq, _ in bloco]
            )
        )
    resultado = publicacao.gravar(live, mensagens, eventos)
    live.texto_original = texto
    live.estoque_verificado_em = None
    live.estoque_conexao = None
    live.estado = Live.Estado.CONFERENCIA
    live.save(
        update_fields=[
            "estado",
            "texto_original",
            "estoque_verificado_em",
            "estoque_conexao",
            "atualizado_em",
        ]
    )
    limpar(registro)
    fila.registrar(tarefa, Atividade.Acao.INTERPRETAR)
    return resultado


def falhar(tarefa):
    registro = Importacao.objects.filter(tarefa=tarefa).first()
    if not registro:
        return
    Live.objects.filter(
        pk=tarefa.live_id, execucao=tarefa.pk, estado=Live.Estado.INTERPRETANDO
    ).update(
        estado=registro.estado_anterior,
        execucao=registro.execucao_anterior,
        atualizado_em=timezone.now(),
    )
    limpar(registro)
    fila.registrar(tarefa, Atividade.Acao.IMPORTACAO_FALHOU, tarefa.codigo_erro)
