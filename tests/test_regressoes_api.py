from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import app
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
        hash_normalizado=f"pergunta-{n}-{uuid4()}",
    )


def payload_sala(**overrides):
    payload = {
        "jogadores": [{"nome": "Ana"}, {"nome": "Beto"}],
        "nivel": 1,
        "categorias": [1],
        "pontuacao_alvo": 10,
        "tempo_limite_segundos": 30,
    }
    payload.update(overrides)
    return payload


def criar_sala(**overrides):
    r = client.post("/salas", json=payload_sala(**overrides))
    assert r.status_code == 201, r.text
    return r.json()


def test_timeout_via_rodada_avanca_para_proxima_rodada():
    sala = criar_sala(pontuacao_alvo=20)
    sala_id = sala["id"]

    with patch("app.services.fluxo_jogo.gerar_pergunta", side_effect=fake_gerar_pergunta):
        p1 = client.get(f"/salas/{sala_id}/pergunta").json()
        client.post(
            f"/salas/{sala_id}/responder",
            json={"pergunta_id": p1["pergunta_id"], "alternativa_id": "A"},
        )
        client.get(f"/salas/{sala_id}/pergunta")

        sala_obj = sala_store.obter(UUID(sala_id))
        sala_obj.pergunta_aberta.expira_em = datetime.now(timezone.utc) - timedelta(seconds=1)

        rodada = client.get(f"/salas/{sala_id}/rodada").json()

    assert rodada["estado_sala"] == "AGUARDANDO_PERGUNTA"
    assert rodada["rodada_atual"] == 2
    assert rodada["resultado"]["tipo"] == "PROXIMA_RODADA"


def test_timeout_via_rodada_finaliza_com_vencedor():
    sala = criar_sala(pontuacao_alvo=10)
    sala_id = sala["id"]

    with patch("app.services.fluxo_jogo.gerar_pergunta", side_effect=fake_gerar_pergunta):
        p1 = client.get(f"/salas/{sala_id}/pergunta").json()
        client.post(
            f"/salas/{sala_id}/responder",
            json={"pergunta_id": p1["pergunta_id"], "alternativa_id": "A"},
        )
        client.get(f"/salas/{sala_id}/pergunta")

        sala_obj = sala_store.obter(UUID(sala_id))
        sala_obj.pergunta_aberta.expira_em = datetime.now(timezone.utc) - timedelta(seconds=1)

        rodada = client.get(f"/salas/{sala_id}/rodada").json()

    assert rodada["estado_sala"] == "FINALIZADA"
    assert rodada["resultado"]["tipo"] == "FINALIZADA"
    assert rodada["resultado"]["vencedor_id"] == p1["jogador_id"]
    assert rodada["resultado"]["ranking"][0]["jogador_id"] == p1["jogador_id"]


def test_rodada_nao_mistura_resultado_anterior_com_evento_atual():
    sala = criar_sala(pontuacao_alvo=20)
    sala_id = sala["id"]

    with patch("app.services.fluxo_jogo.gerar_pergunta", side_effect=fake_gerar_pergunta):
        # Rodada 1: os dois acertam; ninguém atinge 20, então vai para a rodada 2.
        p1 = client.get(f"/salas/{sala_id}/pergunta").json()
        client.post(
            f"/salas/{sala_id}/responder",
            json={"pergunta_id": p1["pergunta_id"], "alternativa_id": "A"},
        )
        p2 = client.get(f"/salas/{sala_id}/pergunta").json()
        client.post(
            f"/salas/{sala_id}/responder",
            json={"pergunta_id": p2["pergunta_id"], "alternativa_id": "A"},
        )

        # Rodada 2 começa; o primeiro jogador dá timeout sem fechar a rodada.
        client.get(f"/salas/{sala_id}/pergunta")
        sala_obj = sala_store.obter(UUID(sala_id))
        sala_obj.pergunta_aberta.expira_em = datetime.now(timezone.utc) - timedelta(seconds=1)

        rodada = client.get(f"/salas/{sala_id}/rodada").json()

        # Resultado da rodada 1, evento da rodada 2, cada um identificado.
        assert rodada["rodada_atual"] == 2
        assert rodada["resultado"]["tipo"] == "PROXIMA_RODADA"
        assert rodada["resultado"]["rodada_atual"] == 1
        assert "ultimo_evento" not in rodada["resultado"]
        assert rodada["ultimo_evento"]["tipo"] == "TIMEOUT"
        assert rodada["ultimo_evento"]["rodada_atual"] == 2

        # Ao fechar a rodada 2, o resultado passa a pertencer a ela.
        p4 = client.get(f"/salas/{sala_id}/pergunta").json()
        client.post(
            f"/salas/{sala_id}/responder",
            json={"pergunta_id": p4["pergunta_id"], "alternativa_id": "A"},
        )
        rodada2 = client.get(f"/salas/{sala_id}/rodada").json()

    assert rodada2["resultado"]["tipo"] == "FINALIZADA"
    assert rodada2["resultado"]["rodada_atual"] == 2


def test_fechar_sala_finalizada_remove_e_retorna_404():
    sala = criar_sala()
    sala_id = sala["id"]

    with patch("app.services.fluxo_jogo.gerar_pergunta", side_effect=fake_gerar_pergunta):
        p1 = client.get(f"/salas/{sala_id}/pergunta").json()
        client.post(
            f"/salas/{sala_id}/responder",
            json={"pergunta_id": p1["pergunta_id"], "alternativa_id": "A"},
        )
        p2 = client.get(f"/salas/{sala_id}/pergunta").json()
        client.post(
            f"/salas/{sala_id}/responder",
            json={"pergunta_id": p2["pergunta_id"], "alternativa_id": "B"},
        )

    assert client.get(f"/salas/{sala_id}").json()["estado"] == "FINALIZADA"
    assert client.post(f"/salas/{sala_id}/fechar").status_code == 204
    assert client.get(f"/salas/{sala_id}").status_code == 404
    assert client.post(f"/salas/{sala_id}/fechar").status_code == 404


def test_fechar_sala_ativa_retorna_409():
    sala = criar_sala()
    r = client.post(f"/salas/{sala['id']}/fechar")
    assert r.status_code == 409
    assert r.json()["code"] == "ESTADO_INVALIDO"


def test_fechar_sala_inexistente_retorna_404():
    r = client.post(f"/salas/{uuid4()}/fechar")
    assert r.status_code == 404
    assert r.json()["code"] == "SALA_NAO_ENCONTRADA"


@pytest.mark.parametrize(
    ("overrides", "trecho"),
    [
        ({"jogadores": [{"nome": "Ana"}]}, "Quantidade de jogadores"),
        ({"jogadores": [{"nome": f"J{i}"} for i in range(11)]}, "Quantidade de jogadores"),
        ({"jogadores": [{"nome": "A"}, {"nome": "Beto"}]}, "Nome do jogador"),
        ({"jogadores": [{"nome": "A" * 16}, {"nome": "Beto"}]}, "Nome do jogador"),
        ({"tempo_limite_segundos": 9}, "Tempo limite"),
        ({"tempo_limite_segundos": 121}, "Tempo limite"),
        ({"pontuacao_alvo": 9}, "Pontuação alvo"),
        ({"pontuacao_alvo": 301}, "Pontuação alvo"),
        ({"jogadores": [{"nome": "Ana"}, {"nome": "ana"}]}, "duplicados"),
    ],
)
def test_limites_de_validacao_retornam_400(overrides, trecho):
    r = client.post("/salas", json=payload_sala(**overrides))
    assert r.status_code == 400
    assert r.json()["code"] == "VALIDACAO_SALA"
    assert trecho in r.json()["message"]


def test_responder_alternativa_invalida_retorna_400():
    sala = criar_sala()
    sala_id = sala["id"]
    with patch("app.services.fluxo_jogo.gerar_pergunta", side_effect=fake_gerar_pergunta):
        pergunta = client.get(f"/salas/{sala_id}/pergunta").json()
        r = client.post(
            f"/salas/{sala_id}/responder",
            json={"pergunta_id": pergunta["pergunta_id"], "alternativa_id": "Z"},
        )
    assert r.status_code == 400
    assert r.json()["code"] == "ALTERNATIVA_INVALIDA"


def test_responder_pergunta_id_errado_retorna_409():
    sala = criar_sala()
    sala_id = sala["id"]
    with patch("app.services.fluxo_jogo.gerar_pergunta", side_effect=fake_gerar_pergunta):
        client.get(f"/salas/{sala_id}/pergunta")
        r = client.post(
            f"/salas/{sala_id}/responder",
            json={"pergunta_id": str(uuid4()), "alternativa_id": "A"},
        )
    assert r.status_code == 409
    assert r.json()["code"] == "ESTADO_INVALIDO"


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_categorias_e_niveis_tem_schema_tipado():
    for rota, total in (("/categorias", 8), ("/niveis", 3)):
        r = client.get(rota)
        assert r.status_code == 200
        itens = r.json()
        assert len(itens) == total
        assert all(set(item) == {"id", "nome"} for item in itens)
