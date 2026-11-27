from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from uuid import UUID

from fastapi.testclient import TestClient

from app.main import app
from app.schemas.erros import AppException
from app.services.gemini import PerguntaGerada
from app.store.sala_store import sala_store

client = TestClient(app)


def fake_gerar_pergunta(*, categoria_nome, nivel_nome, historico_perguntas, historico_enunciados=None, chamar_modelo=None):
    n = len(historico_perguntas) + 1
    return PerguntaGerada(
        enunciado=f"Pergunta {n}?",
        alternativas=[
            {"id": "A", "texto": "Certa"},
            {"id": "B", "texto": "Errada1"},
            {"id": "C", "texto": "Errada2"},
            {"id": "D", "texto": "Errada3"},
        ],
        correta_id="A",
        hash_normalizado=f"pergunta-{n}-{categoria_nome}-{nivel_nome}-{len(historico_perguntas)}",
    )


def criar_sala(pontuacao_alvo=10, jogadores=None):
    payload = {
        "jogadores": jogadores or [{"nome": "Ana"}, {"nome": "Beto"}],
        "nivel": 1,
        "categorias": [1],
        "pontuacao_alvo": pontuacao_alvo,
        "tempo_limite_segundos": 30,
    }
    r = client.post("/salas", json=payload)
    assert r.status_code == 201
    return r.json()


def test_fluxo_completo_vitoria_simples():
    sala = criar_sala(pontuacao_alvo=10)
    sala_id = sala["id"]

    with patch("app.services.fluxo_jogo.gerar_pergunta", side_effect=fake_gerar_pergunta):
        p1 = client.get(f"/salas/{sala_id}/pergunta").json()
        r1 = client.post(f"/salas/{sala_id}/responder", json={"pergunta_id": p1["pergunta_id"], "alternativa_id": "A"})
        assert r1.status_code == 200
        assert r1.json()["acertou"] is True
        assert r1.json()["rodada_fechada"] is False

        p2 = client.get(f"/salas/{sala_id}/pergunta").json()
        r2 = client.post(f"/salas/{sala_id}/responder", json={"pergunta_id": p2["pergunta_id"], "alternativa_id": "B"})
        assert r2.status_code == 200
        assert r2.json()["rodada_fechada"] is True
        assert r2.json()["estado_sala"] == "FINALIZADA"

        rodada = client.get(f"/salas/{sala_id}/rodada").json()
        assert rodada["estado_sala"] == "FINALIZADA"
        assert rodada["resultado"]["tipo"] == "FINALIZADA"


def test_get_pergunta_idempotente():
    sala = criar_sala(pontuacao_alvo=20)
    sala_id = sala["id"]
    with patch("app.services.fluxo_jogo.gerar_pergunta", side_effect=fake_gerar_pergunta):
        p1 = client.get(f"/salas/{sala_id}/pergunta").json()
        p2 = client.get(f"/salas/{sala_id}/pergunta").json()
        assert p1["pergunta_id"] == p2["pergunta_id"]
        assert p1["enunciado"] == p2["enunciado"]


def test_responder_idempotente():
    sala = criar_sala(pontuacao_alvo=20)
    sala_id = sala["id"]
    with patch("app.services.fluxo_jogo.gerar_pergunta", side_effect=fake_gerar_pergunta):
        p1 = client.get(f"/salas/{sala_id}/pergunta").json()
        body = {"pergunta_id": p1["pergunta_id"], "alternativa_id": "A"}
        r1 = client.post(f"/salas/{sala_id}/responder", json=body).json()
        r2 = client.post(f"/salas/{sala_id}/responder", json=body).json()
        assert r1["acertou"] == r2["acertou"]
        assert r1["pontuacao_jogador"] == r2["pontuacao_jogador"]
        assert r2["pontuacao_jogador"] == 10
        assert r1["rodada_fechada"] is False
        assert r2["rodada_fechada"] is False
        assert r1["estado_sala"] == r2["estado_sala"]


def test_responder_idempotente_apos_finalizar():
    sala = criar_sala(pontuacao_alvo=10)
    sala_id = sala["id"]
    with patch("app.services.fluxo_jogo.gerar_pergunta", side_effect=fake_gerar_pergunta):
        p1 = client.get(f"/salas/{sala_id}/pergunta").json()
        client.post(
            f"/salas/{sala_id}/responder",
            json={"pergunta_id": p1["pergunta_id"], "alternativa_id": "A"},
        )

        p2 = client.get(f"/salas/{sala_id}/pergunta").json()
        body = {"pergunta_id": p2["pergunta_id"], "alternativa_id": "B"}
        r1 = client.post(f"/salas/{sala_id}/responder", json=body)
        r2 = client.post(f"/salas/{sala_id}/responder", json=body)

        assert r1.status_code == 200
        assert r2.status_code == 200
        assert r1.json()["rodada_fechada"] is True
        assert r2.json()["rodada_fechada"] is True
        assert r2.json()["estado_sala"] == "FINALIZADA"
        assert r1.json()["vencedor_id"] == r2.json()["vencedor_id"]


def test_timeout_explicito():
    sala = criar_sala(pontuacao_alvo=20)
    sala_id = sala["id"]
    with patch("app.services.fluxo_jogo.gerar_pergunta", side_effect=fake_gerar_pergunta):
        p1 = client.get(f"/salas/{sala_id}/pergunta").json()
        r = client.post(f"/salas/{sala_id}/responder", json={"pergunta_id": p1["pergunta_id"], "timeout": True})
        assert r.status_code == 200
        assert r.json()["timeout"] is True
        assert r.json()["acertou"] is False
        assert r.json()["pontuacao_jogador"] == 0


def test_alternativa_atrasada_retorna_tempo_esgotado():
    sala = criar_sala(pontuacao_alvo=20)
    sala_id = sala["id"]
    with patch("app.services.fluxo_jogo.gerar_pergunta", side_effect=fake_gerar_pergunta):
        p1 = client.get(f"/salas/{sala_id}/pergunta").json()
        sala_obj = sala_store.obter(UUID(sala_id))
        sala_obj.pergunta_aberta.expira_em = datetime.now(timezone.utc) - timedelta(seconds=1)

        r = client.post(
            f"/salas/{sala_id}/responder",
            json={"pergunta_id": p1["pergunta_id"], "alternativa_id": "A"},
        )
        assert r.status_code == 409
        assert r.json()["code"] == "TEMPO_ESGOTADO"
        assert "rodada_fechada" in r.json()
        assert r.json()["alternativa_correta_id"] == "A"

        # jogada ficou registrada como timeout
        sala_atual = client.get(f"/salas/{sala_id}").json()
        jogador = next(j for j in sala_atual["jogadores"] if j["id"] == p1["jogador_id"])
        assert jogador["pontuacao"] == 0


def test_mata_mata_fluxo_basico():
    sala = criar_sala(pontuacao_alvo=10, jogadores=[{"nome": "Ana"}, {"nome": "Beto"}, {"nome": "Caio"}])
    sala_id = sala["id"]
    with patch("app.services.fluxo_jogo.gerar_pergunta", side_effect=fake_gerar_pergunta):
        # rodada 1: Ana acerta, Beto acerta, Caio erra -> mata-mata Ana/Beto
        p1 = client.get(f"/salas/{sala_id}/pergunta").json()
        client.post(f"/salas/{sala_id}/responder", json={"pergunta_id": p1["pergunta_id"], "alternativa_id": "A"})
        p2 = client.get(f"/salas/{sala_id}/pergunta").json()
        client.post(f"/salas/{sala_id}/responder", json={"pergunta_id": p2["pergunta_id"], "alternativa_id": "A"})
        p3 = client.get(f"/salas/{sala_id}/pergunta").json()
        r3 = client.post(f"/salas/{sala_id}/responder", json={"pergunta_id": p3["pergunta_id"], "alternativa_id": "B"})

        assert r3.json()["estado_sala"] == "AGUARDANDO_PERGUNTA"
        sala_atual = client.get(f"/salas/{sala_id}").json()
        assert sala_atual["fase"] == "MATA_MATA"

        # mata-mata: primeiro acerta, segundo erra
        m1 = client.get(f"/salas/{sala_id}/pergunta").json()
        client.post(f"/salas/{sala_id}/responder", json={"pergunta_id": m1["pergunta_id"], "alternativa_id": "A"})
        m2 = client.get(f"/salas/{sala_id}/pergunta").json()
        r_final = client.post(f"/salas/{sala_id}/responder", json={"pergunta_id": m2["pergunta_id"], "alternativa_id": "B"})
        assert r_final.json()["estado_sala"] == "FINALIZADA"


def test_falha_gemini_encerra_sala_com_erro():
    sala = criar_sala(pontuacao_alvo=20)
    sala_id = sala["id"]

    def falhar(*args, **kwargs):
        raise AppException(status_code=503, code="IA_INDISPONIVEL", message="IA indisponível")

    with patch("app.services.fluxo_jogo.gerar_pergunta", side_effect=falhar):
        r = client.get(f"/salas/{sala_id}/pergunta")
        assert r.status_code == 503
        assert r.json()["code"] == "IA_INDISPONIVEL"

    sala_atual = client.get(f"/salas/{sala_id}").json()
    assert sala_atual["estado"] == "ENCERRADA_ERRO"
    assert sala_atual["vencedor_id"] is None
    assert sala_atual["motivo_encerramento"] == "IA indisponível"
    assert sala_atual["ultimo_resultado_rodada"]["tipo"] == "ENCERRADA_ERRO"
    assert sala_atual["ultimo_resultado_rodada"]["mensagem"] == "IA indisponível"
