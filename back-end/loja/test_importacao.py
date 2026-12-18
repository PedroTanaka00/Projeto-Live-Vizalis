import json
from datetime import timedelta
from unittest.mock import patch

from django.test import Client, SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from contas.models import Usuario
from infra import fila
from infra.models import Atividade, Tarefa
from loja.importacao import interpretador as ia
from loja.importacao import leitura, reducao
from loja.integracoes.http import Falha, Resposta
from loja.lives.servicos import Problema
from loja.models import (
    Cliente,
    Comentario,
    EventoIA,
    Importacao,
    ItemPedido,
    Live,
    LoteInterpretado,
    Pedido,
    PerfilInstagram,
)


def resposta(eventos):
    texto = json.dumps({"eventos": eventos}, ensure_ascii=False)
    return Resposta(
        200, {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": texto}]}}]}
    )


class Regras(SimpleTestCase):
    def test_copia_instagram_mantem_apenas_mensagens_e_prioridade(self):
        texto = (
            "visitante_1, visitante_2 e outras 3 pessoas entraram\r\n\r\n"
            "Foto do perfil de Perfil.Um_7\\\r\nperfil.um_7\\\r\nBoa noite 🥰\\\r\nResponder\r\n"
            "\r\nFoto do perfil de teste_2\\\r\nteste_2\\\r\nTC005 2 unidades\\\r\nResponder\r\n"
            "Foto do perfil de perfil.um_7\\\r\nperfil.um_7\\\r\nCK341 mais 1\\\r\nResponder"
        )
        mensagens = leitura.ler(texto)
        self.assertEqual(
            [(m.seq, m.perfil, m.texto) for m in mensagens],
            [
                (1, "perfil.um_7", "Boa noite 🥰"),
                (2, "teste_2", "TC005 2 unidades"),
                (3, "perfil.um_7", "CK341 mais 1"),
            ],
        )
        lote = list(ia.lotes(mensagens))[0]
        self.assertEqual([json.loads(registro)["autor"] for _, registro in lote], [1, 2, 1])
        self.assertNotIn("perfil.um_7", str(lote))

    def test_instagram_limites_mencoes_e_formato_manual(self):
        mensagens = leitura.ler(
            "@manual: BR10\nFoto do perfil de @Loja.Teste\n\n@loja.teste\n"
            "@amiga olha esse\nanel 19!\nResponder\n"
            "pessoa_1 entrou\nFoto do perfil de outro\noutro\nResponder\n"
            "CL123\nFoto do perfil de perfil_3\nperfil_3\nTem tamanho 19?\n"
            "Foto do perfil de perfil_4\nperfil_4\nTC005\nResponder\n"
            "@manual\nBR11"
        )
        self.assertEqual(
            [(m.perfil, m.texto) for m in mensagens],
            [
                ("manual", "BR10"),
                ("loja.teste", "@amiga olha esse anel 19!"),
                ("", "CL123"),
                ("perfil_3", "Tem tamanho 19?"),
                ("perfil_4", "TC005"),
                ("manual", "BR11"),
            ],
        )

    def test_instagram_nao_inventa_perfil_em_bloco_conflitante_ou_vazio(self):
        mensagens = leitura.ler(
            "Foto do perfil de primeiro\nsegundo\nBR123\nResponder\n"
            "Foto do perfil de terceiro\nterceiro\nBR124"
        )
        self.assertEqual([m.perfil for m in mensagens], ["", "terceiro"])
        self.assertEqual(leitura.sem_autor(mensagens[0])["tipo"], "ambiguo")
        with self.assertRaises(Problema):
            leitura.ler("Foto do perfil de teste\\\nteste\\\nResponder")

    def test_instagram_copia_truncada_nao_absorve_linhas_manuais(self):
        mensagens = leitura.ler(
            "\ufeffFoto do perfil de ana_1\\\nana_1\\\nBR123\\\n@outra: TC001\nCL234"
        )
        self.assertEqual(
            [(m.perfil, m.texto) for m in mensagens],
            [("ana_1", "BR123"), ("outra", "TC001"), ("", "CL234")],
        )

    def test_ordem_e_separadores(self):
        msgs = leitura.ler(
            " @Conta.Teste:\r\n\r\n BR123\r\n@Loja - quero 3\nsem perfil\nnome: pedido\n@Outro | cancela\n\n@final"
        )
        self.assertEqual([m.perfil for m in msgs], ["conta.teste", "loja", "", "nome", "outro"])
        self.assertEqual([m.seq for m in msgs], [1, 2, 3, 4, 5])
        self.assertEqual(msgs[0].texto, "BR123")
        with self.assertRaises(Problema):
            leitura.ler(" \n@perfil:\n")

    def test_repetido_sem_codigo_preserva_item(self):
        mensagens = leitura.ler("loja | BR123\nloja - BR123")
        dados, linhas = reducao.reduzir(
            mensagens,
            [{"seq": 1, "tipo": "adicionar", "codigo": "BR123"}, {"seq": 2, "tipo": "repetido"}],
        )
        self.assertEqual(dados[1][1], "repetido")
        self.assertEqual(linhas["loja"][0].origens, [1, 2])
        self.assertEqual(linhas["loja"][0].quantidade, 1)

    def test_limites_e_privacidade(self):
        mensagens = leitura.ler("\n".join("@autor_privado: BR1 " + ("🎁" * 230) for _ in range(66)))
        blocos = list(ia.lotes(mensagens))
        self.assertGreater(len(blocos), 1)
        self.assertEqual(sum(map(len, blocos)), 66)
        for bloco in blocos:
            self.assertLessEqual(len(bloco), 60)
            self.assertLessEqual(
                ia.unidades(ia.INSTRUCOES + "[" + ",".join(v for _, v in bloco) + "]"), 32000
            )
        with self.assertRaises(Problema):
            list(ia.lotes(leitura.ler("@perfil: " + ("🎁" * 18000))))
        dados = str(
            list(ia.lotes(leitura.ler("@perfil: BR123 @marcado 999.999.999-99 email@example.com")))
        )
        for campo in ("perfil", "marcado", "999", "email"):
            self.assertNotIn(campo, dados)

    def test_validar_bloco_completo(self):
        for eventos in [
            [],
            [{"seq": 2, "tipo": "ignorar"}],
            [{"seq": 1, "tipo": "vender"}],
            [{"seq": True, "tipo": "ignorar"}],
            [{"seq": 1, "tipo": "ignorar", "injetado": 1}],
            [{"seq": 1, "tipo": "adicionar", "codigo": "x" * 81}],
        ]:
            with self.assertRaises(Falha):
                ia.validar({"eventos": eventos}, [1])
        for qtd in (True, 0, 1.5, 100, "3"):
            self.assertEqual(
                ia.validar({"eventos": [{"seq": 1, "tipo": "adicionar", "quantidade": qtd}]}, [1])[
                    0
                ]["tipo"],
                "ambiguo",
            )

    def test_validacao_do_ajuste_da_ia(self):
        evento = {"seq": 1, "tipo": "alterar", "ajuste": -2}
        self.assertEqual(ia.validar({"eventos": [evento]}, [1]), [evento])
        invalidos = [{"ajuste": valor} for valor in (0, 100, -100, True, 1.5, "1")]
        invalidos.extend([{"quantidade": 3}, {"novo_codigo": "BR19"}, {"tipo": "adicionar"}])
        for campos in invalidos:
            with self.subTest(campos=campos):
                self.assertEqual(
                    ia.validar({"eventos": [evento | campos]}, [1]),
                    [{"seq": 1, "tipo": "ambiguo"}],
                )

    def test_comandos_claros_corrigem_total_repeticao_e_troca_dividida_pela_ia(self):
        mensagens = leitura.ler(
            "@ana: eu quero dois do BR-001\n@ana: BR001 mais 1\n"
            "@ana: quero que adicione mais uma dessa\n@ana: tira uma do BR001\n"
            "@ana: quero que retire o BR001 e coloque o CL002 no lugar\n"
            "@ana: CL002 +2\n@ana: agora deixa só duas"
        )
        eventos = [
            {"seq": 1, "tipo": "adicionar", "codigo": "BR001"},
            {"seq": 2, "tipo": "alterar", "codigo": "BR001", "quantidade": 1},
            {"seq": 3, "tipo": "repetido"},
            {"seq": 4, "tipo": "ambiguo"},
            {"seq": 5, "tipo": "cancelar", "codigo": "BR001"},
            {"seq": 5, "tipo": "adicionar", "codigo": "CL002"},
            {"seq": 6, "tipo": "adicionar", "codigo": "CL002"},
            {"seq": 7, "tipo": "alterar", "quantidade": 2},
        ]
        dados, linhas = reducao.reduzir(mensagens, eventos)
        self.assertEqual([r[1] for r in dados], ["adicionar"] + ["alterar"] * 6)
        self.assertIn("× 3", dados[1][2])
        self.assertIn("× 4", dados[2][2])
        self.assertIn("CL002 × 3", dados[4][2])
        self.assertIn("CL002 × 5", dados[5][2])
        (item,) = linhas["ana"]
        self.assertEqual((item.codigo, item.quantidade, item.primeira), ("CL002", 2, 1))
        self.assertFalse(item.duplicado)
        self.assertEqual(item.origens, list(range(1, 8)))

    def test_referencias_incertas_e_trocas_incompletas_nao_removem_itens(self):
        mensagens = leitura.ler(
            "@ana: BR11\n@ana: TC005\n@ana: mais uma dessa\n@bia: adiciona mais uma\n"
            "@ana: retire essa e coloque essa no lugar\n@ana: tira essa\n"
            "@ana: troque BR11 por TC005\n@ana: tira BR11 e coloca outra no lugar\n"
            "@ana: quero trocar por CL03"
        )
        eventos = [
            {"seq": 1, "tipo": "adicionar", "codigo": "BR11"},
            {"seq": 2, "tipo": "adicionar", "codigo": "TC005"},
            {"seq": 3, "tipo": "alterar", "codigo": "TC005", "ajuste": 1},
            {"seq": 4, "tipo": "alterar", "ajuste": 1},
            {"seq": 5, "tipo": "cancelar"},
            {"seq": 6, "tipo": "cancelar"},
            {"seq": 7, "tipo": "cancelar", "codigo": "BR11"},
            {"seq": 7, "tipo": "adicionar", "codigo": "TC005"},
            {"seq": 8, "tipo": "cancelar", "codigo": "BR11"},
            {"seq": 9, "tipo": "adicionar", "codigo": "CL03"},
        ]
        resultados, itens = reducao.reduzir(mensagens, eventos)
        self.assertEqual([r[1] for r in resultados[2:]], ["ambiguo"] * 7)
        self.assertEqual(list(itens), ["ana"])
        self.assertEqual(
            [(item.codigo, item.quantidade) for item in itens["ana"]], [("BR11", 1), ("TC005", 1)]
        )

    def test_limites_da_soma_e_retirada_parcial(self):
        mensagens = leitura.ler(
            "@p: CK341 mais 1\n@p: acrescenta mais 98 por favor\n@p: +1\n"
            "@p: tira 100\n@p: menos 98\n@p: tire duas dessa\n@p: tira uma dessa"
        )
        eventos = [{"seq": m.seq, "tipo": "ambiguo"} for m in mensagens]
        resultados, itens = reducao.reduzir(mensagens, eventos)
        self.assertEqual(
            [r[1] for r in resultados],
            ["adicionar", "alterar", "ambiguo", "ambiguo", "alterar", "ambiguo", "cancelar"],
        )
        self.assertEqual(itens, {})

    def test_ajuste_em_frase_livre_respeita_variacao_e_pergunta(self):
        mensagens = leitura.ler(
            "@p: BR123 ouro\n@p: BR123 prata\n@p: BR123 mais 1\n"
            "@p: separa duas extras do BR123 prata pra mim\n@p: tem mais duas do BR123?"
        )
        eventos = [
            {"seq": 1, "tipo": "adicionar", "codigo": "BR123", "variacao": "ouro"},
            {"seq": 2, "tipo": "adicionar", "codigo": "BR123", "variacao": "prata"},
            {"seq": 3, "tipo": "alterar", "codigo": "BR123", "ajuste": 1},
            {"seq": 4, "tipo": "alterar", "codigo": "BR123", "variacao": "prata", "ajuste": 2},
            {"seq": 5, "tipo": "ignorar"},
        ]
        resultados, itens = reducao.reduzir(mensagens, eventos)
        self.assertEqual([r[1] for r in resultados[2:]], ["ambiguo", "alterar", "ignorar"])
        self.assertEqual([linha.quantidade for linha in itens["p"]], [1, 3])

    def test_alteracao_prioridade_colisao_cancelamento_e_alvo(self):
        m = leitura.ler(
            "@a: BR-22 e CL89\n@b: BR22\n@a: alterar para 4\n@a: trocar BR22 por CL15\n@a: tira CL89\n@b: cancelar tudo"
        )
        eventos = [
            {"seq": 1, "tipo": "adicionar", "codigo": "BR22"},
            {"seq": 1, "tipo": "adicionar", "codigo": "CL89"},
            {"seq": 2, "tipo": "adicionar", "codigo": "BR22"},
            {"seq": 3, "tipo": "alterar", "quantidade": 4},
            {"seq": 4, "tipo": "alterar", "codigo": "BR22", "novo_codigo": "CL15"},
            {"seq": 5, "tipo": "cancelar", "codigo": "CL89"},
            {"seq": 6, "tipo": "cancelar"},
        ]
        resultado, linhas = reducao.reduzir(m, eventos)
        self.assertEqual(resultado[2][1], "ambiguo")
        self.assertEqual(list(linhas), ["a"])
        item = linhas["a"][0]
        self.assertEqual(
            (item.codigo, item.primeira, item.quantidade, item.origens), ("CL15", 1, 1, [1, 4])
        )
        with self.assertRaises(ValueError):
            reducao.reduzir(m, eventos[:-1])

    def test_codigo_inventado_repeticoes_e_variacao(self):
        m = leitura.ler(
            "@p: BR123 dourado\n@p: BR123 dourado\n@p: mais BR123 dourado\n@p: BR123 prata\n@p: BR1234\n@p: trocar por outro\n@p: cancelar BR123"
        )
        eventos = [
            {
                "seq": n,
                "tipo": "adicionar",
                "codigo": "BR123",
                "variacao": "prata" if n == 4 else "dourado",
            }
            for n in range(1, 6)
        ]
        eventos.extend(
            [
                {"seq": 6, "tipo": "alterar", "variacao": "prata", "novo_codigo": "NAO22"},
                {"seq": 7, "tipo": "cancelar", "codigo": "BR123"},
            ]
        )
        resultados, itens = reducao.reduzir(m, eventos)
        self.assertEqual(
            [r[1] for r in resultados],
            ["adicionar", "repetido", "repetido", "adicionar", "ambiguo", "ambiguo", "ambiguo"],
        )
        self.assertEqual(len(itens["p"]), 2)
        self.assertTrue(itens["p"][0].duplicado)
        self.assertEqual(itens["p"][0].quantidade, 1)
        self.assertFalse(itens["p"][1].duplicado)


@override_settings(
    GEMINI_API_KEY="chave-ficticia",
    GEMINI_MODEL="gemini-3.1-flash-lite",
    BLING_CLIENT_ID="",
    BLING_CLIENT_SECRET="",
)
class Fluxo(TestCase):
    def setUp(self):
        self.usuario = Usuario.objects.create_user(
            "teste@example.com", is_active=True, papel="equipe"
        )
        self.client.force_login(self.usuario)
        self.live = Live.objects.create(titulo="Teste", data="2026-12-16", criador=self.usuario)
        self.url = f"/api/v1/lives/{self.live.pk}"
        self.http = self.enterContext(
            patch(
                "loja.integracoes.http.chamar",
                side_effect=AssertionError("Chamada externa inesperada"),
            )
        )

    def preparar(self, texto="@teste: BR123", status=200, **extra):
        self.live.refresh_from_db()
        r = self.client.post(
            self.url + "/prepare",
            {"texto": texto, "versao": self.live.atualizado_em.isoformat(), **extra},
            content_type="application/json",
        )
        self.assertEqual(r.status_code, status, r.content[:300])
        return r.json()["data" if status == 200 else "error"]

    def status(self):
        return self.client.get(self.url + "/processing").json()["data"]

    def test_reimportar_copia_salva_corrige_coluna_perfil_e_pedidos(self):
        texto = (
            "Foto do perfil de exemplo.7\\\nexemplo.7\\\nTem tamanho 19?\\\nResponder\n"
            "Foto do perfil de perfil_2\\\nperfil_2\\\nTC005 2 unidades\\\nResponder"
        )
        self.live.estado = Live.Estado.CONFERENCIA
        self.live.texto_original = texto
        self.live.save()
        Comentario.objects.create(
            live=self.live, sequencia=1, texto="Responder", linha_original="Responder"
        )
        self.preparar(texto, status=409)
        dados = self.preparar(texto, reimportar=True)
        self.assertEqual((dados["comentarios"], dados["identificados"]), (2, 2))
        self.assertIsNone(Importacao.objects.get().texto_cifrado)
        self.http.side_effect = [
            resposta(
                [
                    {"seq": 1, "tipo": "ignorar"},
                    {"seq": 2, "tipo": "adicionar", "codigo": "TC005", "quantidade": 2},
                ]
            )
        ]
        self.assertTrue(fila.executar_uma())
        itens = self.client.get(self.url + "/comments").json()["data"]["itens"]
        self.assertEqual(
            [(c["sequencia"], c["perfil"], c["texto"]) for c in itens],
            [(1, "exemplo.7", "Tem tamanho 19?"), (2, "perfil_2", "TC005 2 unidades")],
        )
        item = ItemPedido.objects.get()
        self.assertEqual(
            (item.perfil, item.quantidade, item.primeira_sequencia), ("perfil_2", 2, 2)
        )
        self.assertEqual(item.pedido.grupo, "h:perfil_2")
        self.live.refresh_from_db()
        self.assertEqual(self.live.texto_original, texto)
        self.assertEqual(self.http.call_count, 1)

    def test_ajuste_entre_lotes_e_troca_mantem_perfil_origens_e_prioridade(self):
        texto = (
            "@ana: quero duas da peça BR09\n@bia: BR09\n"
            + "@bia: oi\n" * 58
            + "@ana: separa outra igual pra mim\n@ana: muda essa pra CL010"
        )
        self.preparar(texto)
        self.http.side_effect = [
            resposta(
                [
                    {"seq": 1, "tipo": "adicionar", "codigo": "BR09", "quantidade": 2},
                    {"seq": 2, "tipo": "adicionar", "codigo": "BR09"},
                    *({"seq": seq, "tipo": "ignorar"} for seq in range(3, 61)),
                ]
            ),
            resposta(
                [
                    {"seq": 61, "tipo": "alterar", "ajuste": 1},
                    {"seq": 62, "tipo": "alterar", "novo_codigo": "CL010"},
                ]
            ),
        ]
        self.assertTrue(fila.executar_uma())
        self.assertEqual(self.status()["estado"], "concluida")
        self.assertEqual(self.http.call_count, 2)
        item = ItemPedido.objects.get(perfil="ana")
        self.assertEqual((item.codigo, item.quantidade, item.primeira_sequencia), ("CL010", 3, 1))
        self.assertEqual(list(item.origens.values_list("sequencia", flat=True)), [1, 61, 62])
        self.assertEqual(ItemPedido.objects.get(perfil="bia").quantidade, 1)
        self.assertEqual(EventoIA.objects.get(comentario__sequencia=61).dados, {"ajuste": 1})
        self.assertIn("CL010 × 3", Comentario.objects.get(sequencia=62).observacao)

    def test_reimportacao_sem_edicao_confere_original_antes_da_ia(self):
        antigo = self.pedido()
        self.preparar(self.live.texto_original, reimportar=True)
        Live.objects.filter(pk=self.live.pk).update(texto_original="@outro: BR123")
        fila.executar_uma()
        self.http.assert_not_called()
        self.assertEqual(self.status()["codigo"], "LIVE_PROTEGIDA")
        self.assertEqual(ItemPedido.objects.get().pk, antigo.pk)

    def test_protecao_e_bloqueio_concorrente(self):
        self.assertEqual(Client().post(self.url + "/prepare").status_code, 401)
        self.assertEqual(Client().get(self.url + "/processing").status_code, 401)
        anon = Client(enforce_csrf_checks=True)
        anon.force_login(self.usuario)
        self.assertEqual(anon.post(self.url + "/prepare").status_code, 403)
        self.preparar("  ", 400)
        self.preparar(versao="desatualizada", status=409)
        self.preparar()
        self.preparar(status=409)
        self.assertEqual(Tarefa.objects.count(), 1)
        self.assertEqual(self.status()["estado"], "aguardando")
        self.live.refresh_from_db()
        self.assertEqual(self.live.estado, "interpretando")

    @override_settings(GEMINI_API_KEY="")
    def test_sem_chave_e_sem_autor(self):
        self.preparar(status=409)
        self.assertFalse(Tarefa.objects.exists())
        self.preparar("  sem perfil\nBR123")
        self.assertTrue(fila.executar_uma())
        self.assertEqual(self.status()["estado"], "concluida")
        self.assertEqual(
            list(self.live.comentarios.values_list("classificacao", flat=True)),
            ["ignorar", "ambiguo"],
        )
        self.assertFalse(Pedido.objects.exists())
        self.http.assert_not_called()

    def test_persistencia_identidade_e_isolamento(self):
        c = Cliente.objects.create(nome="Cliente local")
        for perfil in ("perfil_1", "perfil_2"):
            PerfilInstagram.objects.create(perfil=perfil, cliente=c)
        texto = "@perfil_1: quero 2 BR123 ouro\n@perfil_2: BR123\n@perfil_1: agora quero 3 BR123\nsem perfil CL123"
        self.preparar(texto)
        self.http.side_effect = [
            resposta(
                [
                    {"seq": 2, "tipo": "adicionar", "codigo": "BR123"},
                    {
                        "seq": 1,
                        "tipo": "adicionar",
                        "codigo": "BR123",
                        "quantidade": 2,
                        "variacao": "ouro",
                    },
                    {"seq": 3, "tipo": "alterar", "codigo": "BR123", "quantidade": 3},
                ]
            )
        ]
        fila.executar_uma()
        self.assertEqual(self.status()["estado"], "concluida", self.status())
        self.live.refresh_from_db()
        self.assertEqual(self.live.estado, "conferencia")
        self.assertEqual(self.live.texto_original, texto)
        self.assertEqual(self.live.pedidos.count(), 2)
        self.assertEqual(EventoIA.objects.count(), 4)
        item = ItemPedido.objects.get(perfil="perfil_1")
        self.assertEqual((item.primeira_sequencia, item.quantidade, item.variacao), (1, 3, "ouro"))
        self.assertEqual(list(item.origens.values_list("sequencia", flat=True)), [1, 3])
        self.assertEqual(item.pedido.cliente, c)
        self.assertIn("cliente_sem_bling", item.pedido.excecoes)
        self.assertEqual(item.estado, "sem_bling")
        self.assertEqual(item.alocada, 0)
        self.assertIsNone(item.preco)
        self.assertFalse(LoteInterpretado.objects.exists())
        self.assertIsNone(Importacao.objects.get().texto_cifrado)
        args = self.http.call_args.args
        self.assertEqual(args[0], "generativelanguage.googleapis.com")
        self.assertNotIn("perfil_1", args[4].decode())
        self.assertNotIn("sem perfil", args[4].decode())
        self.assertEqual(self.http.call_count, 1)
        for dados in (
            list(Atividade.objects.values()),
            list(Tarefa.objects.values()),
            self.status(),
        ):
            self.assertNotIn("BR123", str(dados))
            self.assertNotIn("chave-ficticia", str(dados))
        self.assertEqual(self.client.get(self.url + "/comments").json()["data"]["total"], 4)

    def test_lote_grande_incompleto_recupera_em_partes_na_ordem(self):
        texto = "\n".join(
            f"Foto do perfil de perfil_{n}\nperfil_{n}\nOi\nResponder" for n in range(30)
        )
        self.preparar(texto)
        eventos = [{"seq": n, "tipo": "ignorar"} for n in range(1, 31)]
        self.http.side_effect = [
            resposta(eventos[:20]),
            resposta(eventos[:10]),
            resposta(eventos[10:20]),
            resposta(eventos[20:]),
        ]
        fila.executar_uma()
        self.assertEqual(self.status()["estado"], "concluida")
        self.assertEqual(self.http.call_count, 4)
        self.assertEqual(
            list(self.live.comentarios.values_list("perfil", flat=True)),
            [f"perfil_{n}" for n in range(30)],
        )

    def test_falha_em_parte_preserva_resultado_e_reimportacao_usa_lotes_menores(self):
        antigo = self.pedido()
        texto = "@perfil: Oi\n" * 11
        self.live.texto_original = texto
        self.live.save()
        self.preparar(texto, reimportar=True)
        eventos = [{"seq": n, "tipo": "ignorar"} for n in range(1, 12)]
        self.http.side_effect = [resposta([]), resposta(eventos[:10]), resposta([])]
        fila.executar_uma()
        self.assertEqual(self.status()["codigo"], "GEMINI_RESPOSTA")
        self.assertEqual(ItemPedido.objects.get().pk, antigo.pk)
        self.preparar(texto, reimportar=True)
        self.http.side_effect = [resposta(eventos[:10]), resposta(eventos[10:])]
        fila.executar_uma()
        self.assertEqual(self.status()["estado"], "concluida")
        self.assertEqual(self.http.call_count, 5)

    def test_retomada_sem_repetir_lote(self):
        texto = "@a: BR10\n" + ("@a: oi\n" * 59) + "@a: alterar quantidade para 5"
        self.assertEqual(self.preparar(texto)["lotes"], 2)
        primeiro = [{"seq": 1, "tipo": "adicionar", "codigo": "BR10"}] + [
            {"seq": n, "tipo": "ignorar"} for n in range(2, 61)
        ]
        self.http.side_effect = [
            resposta(primeiro),
            Resposta(429, {}, 4),
            resposta([{"seq": 61, "tipo": "alterar", "quantidade": 5}]),
        ]
        fila.executar_uma()
        self.assertEqual(self.status()["concluidos"], 1)
        self.assertEqual(self.status()["estado"], "aguardando")
        self.assertFalse(Comentario.objects.exists())
        Tarefa.objects.update(disponivel_em=timezone.now())
        fila.executar_uma()
        self.assertEqual(self.status()["estado"], "concluida")
        self.assertEqual(self.http.call_count, 3)
        item = ItemPedido.objects.get()
        self.assertEqual((item.quantidade, item.primeira_sequencia), (5, 1))

    def pedido(self, **campos):
        self.live.estado = "conferencia"
        self.live.texto_original = "versão preservada"
        self.live.save()
        Comentario.objects.create(
            live=self.live, sequencia=1, texto="teste", linha_original="teste"
        )
        pedido = Pedido.objects.create(
            live=self.live, grupo="h:teste", chave_idempotencia="chave", **campos
        )
        return ItemPedido.objects.create(
            pedido=pedido, perfil="teste", primeira_sequencia=1, codigo="CL123", manual=True
        )

    def test_resposta_incompleta_preserva_publicacao(self):
        antigo = self.pedido()
        self.preparar(status=409)
        self.preparar(reimportar=True)
        self.http.side_effect = [resposta([])]
        fila.executar_uma()
        self.assertEqual(self.status()["codigo"], "GEMINI_RESPOSTA")
        self.assertEqual(self.status()["estado"], "falhou")
        self.live.refresh_from_db()
        self.assertEqual(self.live.estado, "conferencia")
        self.assertEqual(self.live.texto_original, "versão preservada")
        self.assertEqual(ItemPedido.objects.get().pk, antigo.pk)
        self.assertFalse(LoteInterpretado.objects.exists())
        self.preparar(reimportar=True)
        self.http.side_effect = [resposta([{"seq": 1, "tipo": "ignorar"}])]
        fila.executar_uma()
        self.assertFalse(ItemPedido.objects.exists())
        self.assertEqual(self.live.comentarios.get().classificacao, "ignorar")

    def test_rejeita_enviados_bloqueados_e_arquivados(self):
        item = self.pedido(estado="enviando")
        self.preparar(status=409, reimportar=True)
        Pedido.objects.update(estado="enviado", pedido_bling=77, enviado_em=timezone.now())
        self.preparar(status=409, reimportar=True)
        Pedido.objects.update(estado="excecao", pedido_bling=None, enviado_em=None)
        item.bloqueado = True
        item.save()
        self.preparar(status=409, reimportar=True)
        ItemPedido.objects.update(bloqueado=False)
        Live.objects.update(arquivada_em=timezone.now())
        self.preparar(status=409, reimportar=True)
        self.assertFalse(Tarefa.objects.exists())

    def test_revalidar_bloqueio_na_publicacao(self):
        item = self.pedido()
        self.preparar(reimportar=True)
        ItemPedido.objects.update(bloqueado=True)
        self.http.side_effect = [resposta([{"seq": 1, "tipo": "ignorar"}])]
        fila.executar_uma()
        self.assertEqual(self.status()["codigo"], "LIVE_PROTEGIDA")
        self.assertTrue(ItemPedido.objects.filter(pk=item.pk).exists())

    def test_rollback_na_ultima_gravacao(self):
        item = self.pedido()
        self.preparar(reimportar=True)
        self.http.side_effect = [resposta([{"seq": 1, "tipo": "adicionar", "codigo": "BR123"}])]
        with patch(
            "loja.importacao.publicacao.EventoIA.objects.bulk_create",
            side_effect=RuntimeError("teste"),
        ):
            fila.executar_uma()
        self.assertEqual(self.status()["estado"], "aguardando")
        self.assertEqual(ItemPedido.objects.get().pk, item.pk)
        Tarefa.objects.update(disponivel_em=timezone.now())
        fila.executar_uma()
        self.assertEqual(self.status()["estado"], "concluida")
        self.assertEqual(self.http.call_count, 1)
        self.assertEqual(ItemPedido.objects.get().codigo, "BR123")

    def test_expiracao_e_revogacao(self):
        self.preparar()
        for _ in range(fila.MAX_TENTATIVAS):
            self.assertIsNotNone(fila.reservar())
            Tarefa.objects.update(reservado_ate=timezone.now() - timedelta(seconds=1))
        self.assertIsNone(fila.reservar())
        self.live.refresh_from_db()
        self.assertEqual(self.live.estado, "rascunho")
        self.assertTrue(self.live.texto_original)
        self.preparar()
        Usuario.objects.filter(pk=self.usuario.pk).update(is_active=False, papel="revogado")
        fila.executar_uma()
        self.assertEqual(
            Tarefa.objects.order_by("-criado_em").first().codigo_erro, "ACESSO_REVOGADO"
        )
        self.http.assert_not_called()

    def test_indisponibilidade_tres_tentativas(self):
        self.preparar()
        self.http.side_effect = [Resposta(503, {"erro": "privado"})] * 3
        for _ in range(3):
            Tarefa.objects.update(disponivel_em=timezone.now())
            self.assertTrue(fila.executar_uma())
        self.assertFalse(fila.executar_uma())
        self.assertEqual(self.status()["codigo"], "INDISPONIVEL")
        self.assertEqual(self.http.call_count, 3)
        self.assertEqual(self.status()["estado"], "falhou")
        self.assertFalse(Comentario.objects.exists())
        self.assertNotIn("privado", str(list(Atividade.objects.values())))

    def test_enviada_apos_fim_nao_reimporta(self):
        self.preparar()
        self.http.side_effect = [resposta([{"seq": 1, "tipo": "adicionar", "codigo": "BR123"}])]
        fila.executar_uma()
        Pedido.objects.update(estado="enviado", pedido_bling=55, enviado_em=timezone.now())
        self.preparar(status=409, reimportar=True)
        self.assertEqual(Pedido.objects.get().pedido_bling, 55)
        self.assertEqual(self.http.call_count, 1)
