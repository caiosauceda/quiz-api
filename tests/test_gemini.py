import pytest

from app.config import settings
from app.constantes import MAX_ALTERNATIVA_CARACTERES, MAX_ENUNCIADO_CARACTERES, MAX_RESPOSTA_IA_CARACTERES
from app.schemas.erros import AppException
from app.services import gemini


@pytest.fixture(autouse=True)
def _limpar_cache_global():
    gemini.limpar_historico_global()


def payload_valido(correta="A", enunciado="Qual é a capital da França?"):
    return {
        "enunciado": enunciado,
        "alternativas": [
            {"id": "A", "texto": "Paris"},
            {"id": "B", "texto": "Londres"},
            {"id": "C", "texto": "Roma"},
            {"id": "D", "texto": "Madri"},
        ],
        "correta": correta,
    }


def test_validar_payload_pergunta_valido():
    validada = gemini.validar_payload_pergunta(payload_valido())
    assert validada["enunciado"] == "Qual é a capital da França?"
    assert validada["correta"] == "A"
    assert len(validada["alternativas"]) == 4


def test_validar_payload_rejeita_correta_inexistente():
    with pytest.raises(ValueError):
        gemini.validar_payload_pergunta(payload_valido(correta="Z"))


def test_validar_payload_rejeita_alternativas_duplicadas():
    payload = payload_valido()
    payload["alternativas"][1]["texto"] = "Paris"
    with pytest.raises(ValueError):
        gemini.validar_payload_pergunta(payload)


def test_embaralhar_alternativas_preserva_correta():
    alternativas = payload_valido()["alternativas"]
    embaralhadas, correta = gemini.embaralhar_alternativas(alternativas, "A")
    textos = {a["texto"] for a in embaralhadas}
    assert textos == {"Paris", "Londres", "Roma", "Madri"}
    assert [a["id"] for a in embaralhadas] == ["A", "B", "C", "D"]
    correta_texto = next(a["texto"] for a in embaralhadas if a["id"] == correta)
    assert correta_texto == "Paris"


def test_gerar_pergunta_aceita_valida_e_mockavel():
    chamada = {"n": 0}

    def fake(_prompt):
        chamada["n"] += 1
        return '{"enunciado":"Qual é 2+2?","alternativas":[{"id":"A","texto":"4"},{"id":"B","texto":"3"},{"id":"C","texto":"5"},{"id":"D","texto":"6"}],"correta":"A"}'

    pergunta = gemini.gerar_pergunta(
        categoria_nome="Matemática",
        nivel_nome="Fundamental",
        historico_perguntas=set(),
        chamar_modelo=fake,
    )

    assert pergunta.enunciado == "Qual é 2+2?"
    assert len(pergunta.alternativas) == 4
    assert pergunta.correta_id in {"A", "B", "C", "D"}
    correta = next(a for a in pergunta.alternativas if a["id"] == pergunta.correta_id)
    assert correta["texto"] == "4"
    assert chamada["n"] == 1


def test_gerar_pergunta_rejeita_invalida_e_tenta_novamente():
    respostas = iter([
        "nao é json",
        '{"enunciado":"Qual é 2+2?","alternativas":[{"id":"A","texto":"4"},{"id":"B","texto":"3"},{"id":"C","texto":"5"}],"correta":"A"}',
        '{"enunciado":"Qual é 2+2?","alternativas":[{"id":"A","texto":"4"},{"id":"B","texto":"3"},{"id":"C","texto":"5"},{"id":"D","texto":"6"}],"correta":"A"}',
    ])

    pergunta = gemini.gerar_pergunta(
        categoria_nome="Matemática",
        nivel_nome="Fundamental",
        historico_perguntas=set(),
        chamar_modelo=lambda _: next(respostas),
    )
    assert pergunta.enunciado == "Qual é 2+2?"


def test_gerar_pergunta_rejeita_repetida():
    historico = {gemini.hash_pergunta("Qual é 2+2?")}
    respostas = iter([
        '{"enunciado":"Qual é 2+2?","alternativas":[{"id":"A","texto":"4"},{"id":"B","texto":"3"},{"id":"C","texto":"5"},{"id":"D","texto":"6"}],"correta":"A"}',
        '{"enunciado":"Quanto é 3+3?","alternativas":[{"id":"A","texto":"6"},{"id":"B","texto":"5"},{"id":"C","texto":"7"},{"id":"D","texto":"8"}],"correta":"A"}',
    ])

    pergunta = gemini.gerar_pergunta(
        categoria_nome="Matemática",
        nivel_nome="Fundamental",
        historico_perguntas=historico,
        chamar_modelo=lambda _: next(respostas),
    )
    assert pergunta.enunciado == "Quanto é 3+3?"


def test_gerar_pergunta_falha_apos_5_tentativas():
    with pytest.raises(AppException) as exc:
        gemini.gerar_pergunta(
            categoria_nome="Matemática",
            nivel_nome="Fundamental",
            historico_perguntas=set(),
            chamar_modelo=lambda _: "invalido",
        )
    assert exc.value.status_code == 503
    assert exc.value.code == "IA_INDISPONIVEL"


def test_prompt_e_reconstruido_a_cada_tentativa():
    prompts = []
    respostas = iter([
        "invalido",
        '{"enunciado":"Quanto é 4+4?","alternativas":[{"id":"A","texto":"8"},{"id":"B","texto":"7"},{"id":"C","texto":"9"},{"id":"D","texto":"6"}],"correta":"A"}',
    ])

    def fake(prompt):
        prompts.append(prompt)
        return next(respostas)

    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setattr(gemini.random, "randint", lambda *_: 1001 + len(prompts))
        pergunta = gemini.gerar_pergunta(
            categoria_nome="Matemática",
            nivel_nome="Fundamental",
            historico_perguntas=set(),
            chamar_modelo=fake,
        )

    assert pergunta.enunciado == "Quanto é 4+4?"
    assert len(prompts) == 2
    assert "Variação: 1001" in prompts[0]
    assert "Variação: 1002" in prompts[1]


def test_gerar_pergunta_faz_backoff_em_erro_transitorio():
    respostas = iter([
        RuntimeError("429 rate limit"),
        RuntimeError("503 unavailable"),
        '{"enunciado":"Quanto é 5+5?","alternativas":[{"id":"A","texto":"10"},{"id":"B","texto":"9"},{"id":"C","texto":"11"},{"id":"D","texto":"8"}],"correta":"A"}',
    ])

    def fake(_):
        item = next(respostas)
        if isinstance(item, Exception):
            raise item
        return item

    with pytest.MonkeyPatch.context() as monkeypatch:
        esperas = []
        monkeypatch.setattr(gemini.time, "sleep", lambda segundos: esperas.append(segundos))
        pergunta = gemini.gerar_pergunta(
            categoria_nome="Matemática",
            nivel_nome="Fundamental",
            historico_perguntas=set(),
            chamar_modelo=fake,
        )

    assert pergunta.enunciado == "Quanto é 5+5?"
    assert esperas == [1, 2]


def test_validar_payload_rejeita_enunciado_grande():
    payload = payload_valido(enunciado="x" * (MAX_ENUNCIADO_CARACTERES + 1))
    with pytest.raises(ValueError):
        gemini.validar_payload_pergunta(payload)


def test_validar_payload_rejeita_alternativa_grande():
    payload = payload_valido()
    payload["alternativas"][0]["texto"] = "x" * (MAX_ALTERNATIVA_CARACTERES + 1)
    with pytest.raises(ValueError):
        gemini.validar_payload_pergunta(payload)


def test_extrair_json_rejeita_resposta_gigante():
    with pytest.raises(ValueError):
        gemini._extrair_json("x" * (MAX_RESPOSTA_IA_CARACTERES + 1))


def test_client_gemini_e_reutilizado_com_timeout(monkeypatch):
    from unittest.mock import patch

    monkeypatch.setattr(gemini, "_client", None)
    with patch("google.genai.Client") as client_cls:
        fake_client = object()
        client_cls.return_value = fake_client

        assert gemini._obter_client() is fake_client
        assert gemini._obter_client() is fake_client

    client_cls.assert_called_once()
    http_options = client_cls.call_args.kwargs["http_options"]
    assert http_options.timeout == settings.gemini_timeout_segundos * 1000
    monkeypatch.setattr(gemini, "_client", None)


def test_chamar_gemini_sem_chave_retorna_erro_controlado(monkeypatch):
    monkeypatch.setattr(settings, "gemini_api_key", "")
    with pytest.raises(AppException) as exc:
        gemini._chamar_gemini_real("prompt")
    assert exc.value.status_code == 503
    assert exc.value.code == "IA_INDISPONIVEL"
