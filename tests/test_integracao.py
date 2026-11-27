from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app
from app.services.gemini import PerguntaGerada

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


def payload_sala_valido(**overrides):
    payload = {
        "jogadores": [{"nome": "Ana"}, {"nome": "Beto"}],
        "nivel": 1,
        "categorias": [1],
        "pontuacao_alvo": 20,
        "tempo_limite_segundos": 30,
    }
    payload.update(overrides)
    return payload


def test_criar_sala_invalida_retorna_erro_claro():
    r = client.post("/salas", json=payload_sala_valido(pontuacao_alvo=15))
    assert r.status_code == 400
    body = r.json()
    assert body["code"] == "VALIDACAO_SALA"
    assert "múltiplo de 10" in body["message"]


def test_criar_sala_categoria_invalida():
    r = client.post("/salas", json=payload_sala_valido(categorias=[999]))
    assert r.status_code == 400
    assert r.json()["code"] == "VALIDACAO_SALA"


def test_get_sala_inexistente_retorna_404():
    r = client.get("/salas/00000000-0000-0000-0000-000000000000")
    assert r.status_code == 404
    assert r.json()["code"] == "SALA_NAO_ENCONTRADA"


def test_responder_sem_pergunta_aberta_retorna_409():
    sala = client.post("/salas", json=payload_sala_valido()).json()
    sala_id = sala["id"]
    r = client.post(
        f"/salas/{sala_id}/responder",
        json={"pergunta_id": "00000000-0000-0000-0000-000000000001", "alternativa_id": "A"},
    )
    assert r.status_code == 409
    assert r.json()["code"] == "ESTADO_INVALIDO"


def test_rodada_resultado_estavel_sem_timeout():
    sala = client.post("/salas", json=payload_sala_valido(pontuacao_alvo=10)).json()
    sala_id = sala["id"]

    with patch("app.services.fluxo_jogo.gerar_pergunta", side_effect=fake_gerar_pergunta):
        p1 = client.get(f"/salas/{sala_id}/pergunta").json()
        client.post(f"/salas/{sala_id}/responder", json={"pergunta_id": p1["pergunta_id"], "alternativa_id": "A"})
        p2 = client.get(f"/salas/{sala_id}/pergunta").json()
        client.post(f"/salas/{sala_id}/responder", json={"pergunta_id": p2["pergunta_id"], "alternativa_id": "B"})

        r1 = client.get(f"/salas/{sala_id}/rodada")
        r2 = client.get(f"/salas/{sala_id}/rodada")
        assert r1.status_code == 200
        assert r2.status_code == 200
        assert r1.json()["resultado"] == r2.json()["resultado"]
        assert r1.json()["estado_sala"] == "FINALIZADA"


def test_categorias_e_niveis():
    cats = client.get("/categorias")
    nivs = client.get("/niveis")
    assert cats.status_code == 200
    assert nivs.status_code == 200
    assert len(cats.json()) == 8
    assert len(nivs.json()) == 3
