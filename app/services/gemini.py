"""Integração com Gemini para geração de perguntas."""

import json
import logging
import random
import re
import threading
import time
import unicodedata
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

from app.config import settings
from app.constantes import (
    GEMINI_MAX_TENTATIVAS,
    MAX_ALTERNATIVA_CARACTERES,
    MAX_ENUNCIADO_CARACTERES,
    MAX_RESPOSTA_IA_CARACTERES,
    CodigoErro,
)
from app.schemas.erros import AppException

logger = logging.getLogger(__name__)


@dataclass
class PerguntaGerada:
    enunciado: str
    alternativas: list[dict[str, str]]  # [{"id": "A", "texto": "..."}]
    correta_id: str
    hash_normalizado: str


_HISTORICO_GLOBAL_MAX = 120
_historico_global_lock = threading.Lock()
_historico_global_ordem: deque[str] = deque()
_historico_global_set: set[str] = set()

_client_lock = threading.Lock()
_client = None


def _registrar_historico_global(pergunta_hash: str) -> None:
    with _historico_global_lock:
        if pergunta_hash in _historico_global_set:
            return
        _historico_global_ordem.append(pergunta_hash)
        _historico_global_set.add(pergunta_hash)
        while len(_historico_global_ordem) > _HISTORICO_GLOBAL_MAX:
            antigo = _historico_global_ordem.popleft()
            _historico_global_set.discard(antigo)


def _pergunta_repetida_global(pergunta_hash: str) -> bool:
    with _historico_global_lock:
        return pergunta_hash in _historico_global_set


def _obter_historico_global_resumo() -> list[str]:
    with _historico_global_lock:
        return list(_historico_global_ordem)[-20:]


def limpar_historico_global() -> None:
    with _historico_global_lock:
        _historico_global_ordem.clear()
        _historico_global_set.clear()


def normalizar_texto(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto)
    texto = "".join(ch for ch in texto if not unicodedata.combining(ch))
    texto = texto.lower().strip()
    texto = re.sub(r"\s+", " ", texto)
    texto = re.sub(r"[^a-z0-9 ]", "", texto)
    return texto.strip()


def hash_pergunta(enunciado: str) -> str:
    return normalizar_texto(enunciado)


def _extrair_json(texto: str) -> dict:
    texto = texto.strip()
    if len(texto) > MAX_RESPOSTA_IA_CARACTERES:
        raise ValueError("Resposta da IA excedeu o tamanho máximo permitido.")
    if texto.startswith("```"):
        texto = re.sub(r"^```(?:json)?\s*", "", texto, flags=re.IGNORECASE)
        texto = re.sub(r"\s*```$", "", texto)
    return json.loads(texto)


def _validar_alternativas(alternativas: object) -> list[dict[str, str]]:
    if not isinstance(alternativas, list) or len(alternativas) != 4:
        raise ValueError("A pergunta deve conter exatamente 4 alternativas.")

    ids_vistos: set[str] = set()
    textos_vistos: set[str] = set()
    validadas: list[dict[str, str]] = []

    for item in alternativas:
        if not isinstance(item, dict):
            raise ValueError("Cada alternativa deve ser um objeto.")

        alt_id = item.get("id")
        texto = item.get("texto")
        if not isinstance(alt_id, str) or not alt_id.strip():
            raise ValueError("Alternativa com id inválido.")
        if not isinstance(texto, str) or not texto.strip():
            raise ValueError("Alternativa com texto inválido.")

        alt_id = alt_id.strip().upper()
        texto = " ".join(texto.strip().split())
        if len(texto) > MAX_ALTERNATIVA_CARACTERES:
            raise ValueError("Alternativa excedeu o tamanho máximo permitido.")
        texto_norm = normalizar_texto(texto)

        if alt_id in ids_vistos:
            raise ValueError("IDs de alternativas duplicados.")
        if texto_norm in textos_vistos:
            raise ValueError("Textos de alternativas duplicados.")

        ids_vistos.add(alt_id)
        textos_vistos.add(texto_norm)
        validadas.append({"id": alt_id, "texto": texto})

    return validadas


def validar_payload_pergunta(payload: object) -> dict:
    if not isinstance(payload, dict):
        raise ValueError("Resposta da IA deve ser um objeto JSON.")

    enunciado = payload.get("enunciado")
    correta = payload.get("correta")
    alternativas_raw = payload.get("alternativas")

    if not isinstance(enunciado, str) or not enunciado.strip():
        raise ValueError("Enunciado inválido.")
    if not isinstance(correta, str) or not correta.strip():
        raise ValueError("Campo 'correta' inválido.")

    enunciado = " ".join(enunciado.strip().split())
    if len(enunciado) > MAX_ENUNCIADO_CARACTERES:
        raise ValueError("Enunciado excedeu o tamanho máximo permitido.")
    correta = correta.strip().upper()
    alternativas = _validar_alternativas(alternativas_raw)

    ids = {alt["id"] for alt in alternativas}
    if correta not in ids:
        raise ValueError("A alternativa correta não existe na lista de alternativas.")

    return {
        "enunciado": enunciado,
        "alternativas": alternativas,
        "correta": correta,
    }


def embaralhar_alternativas(alternativas: list[dict[str, str]], correta_id: str) -> tuple[list[dict[str, str]], str]:
    copia = [dict(alt) for alt in alternativas]
    random.shuffle(copia)

    # Reatribui IDs estáveis A-D para o cliente, mantendo qual é a correta.
    novas = []
    nova_correta = correta_id
    letras = ["A", "B", "C", "D"]
    for letra, alt in zip(letras, copia, strict=True):
        if alt["id"] == correta_id:
            nova_correta = letra
        novas.append({"id": letra, "texto": alt["texto"]})
    return novas, nova_correta


def _montar_prompt(categoria_nome: str, nivel_nome: str, historico_resumo: list[str]) -> str:
    historico_txt = ""
    if historico_resumo:
        ultimas = historico_resumo[-20:]
        historico_txt = (
            "\nNão repita perguntas iguais ou muito semelhantes a estas já feitas:\n- "
            + "\n- ".join(ultimas)
            + "\n"
        )

    variacao = random.randint(1000, 9999)
    return f"""
Gere 1 pergunta de quiz para o jogo.

Categoria: {categoria_nome}
Nível: {nivel_nome}
Variação: {variacao}

Regras obrigatórias:
- Responda SOMENTE com JSON válido, sem markdown e sem texto extra.
- Idioma: português do Brasil.
- Crie uma pergunta original, variada e não genérica dentro da categoria.
- A pergunta deve ter exatamente 4 alternativas.
- Apenas 1 alternativa correta.
- As alternativas devem ser curtas, claras e não duplicadas.
- O enunciado deve ter no máximo {MAX_ENUNCIADO_CARACTERES} caracteres.
- Cada alternativa deve ter no máximo {MAX_ALTERNATIVA_CARACTERES} caracteres.
- Não use texto livre fora do JSON.
{historico_txt}
Formato JSON obrigatório:
{{
  "enunciado": "texto da pergunta",
  "alternativas": [
    {{"id": "A", "texto": "..."}},
    {{"id": "B", "texto": "..."}},
    {{"id": "C", "texto": "..."}},
    {{"id": "D", "texto": "..."}}
  ],
  "correta": "A"
}}
""".strip()


def _obter_client():
    global _client
    with _client_lock:
        if _client is None:
            from google import genai
            from google.genai import types

            _client = genai.Client(
                api_key=settings.gemini_api_key,
                http_options=types.HttpOptions(timeout=settings.gemini_timeout_segundos * 1000),
            )
        return _client


def _chamar_gemini_real(prompt: str) -> str:
    if not settings.gemini_api_key:
        raise AppException(
            status_code=503,
            code=CodigoErro.IA_INDISPONIVEL,
            message="GEMINI_API_KEY não configurada.",
        )

    client = _obter_client()
    resposta = client.models.generate_content(
        model=settings.gemini_model,
        contents=prompt,
        config={
            "temperature": 0.9,
            "response_mime_type": "application/json",
        },
    )
    texto = getattr(resposta, "text", None)
    if not isinstance(texto, str) or not texto.strip():
        raise ValueError("Resposta vazia da IA.")
    return texto


def _erro_transitorio(exc: Exception) -> bool:
    status = getattr(exc, "status_code", None)
    if isinstance(status, int) and (status == 429 or status >= 500):
        return True
    texto = str(exc).lower()
    return any(
        marcador in texto
        for marcador in ("429", "500", "502", "503", "504", "timeout", "temporari", "unavailable")
    )


def gerar_pergunta(
    *,
    categoria_nome: str,
    nivel_nome: str,
    historico_perguntas: set[str],
    historico_enunciados: list[str] | None = None,
    chamar_modelo: Callable[[str], str] | None = None,
) -> PerguntaGerada:
    historico_enunciados = historico_enunciados or []
    chamar = chamar_modelo or _chamar_gemini_real
    resumo_global = _obter_historico_global_resumo()
    historico_prompt = list(dict.fromkeys([*historico_enunciados, *resumo_global]))

    for tentativa in range(GEMINI_MAX_TENTATIVAS):
        try:
            # O prompt é reconstruído a cada tentativa para variar a geração.
            prompt = _montar_prompt(categoria_nome, nivel_nome, historico_prompt)
            texto = chamar(prompt)
            payload = _extrair_json(texto)
            validada = validar_payload_pergunta(payload)
            pergunta_hash = hash_pergunta(validada["enunciado"])

            if pergunta_hash in historico_perguntas or _pergunta_repetida_global(pergunta_hash):
                raise ValueError("Pergunta repetida.")

            alternativas, correta = embaralhar_alternativas(validada["alternativas"], validada["correta"])
            _registrar_historico_global(pergunta_hash)
            return PerguntaGerada(
                enunciado=validada["enunciado"],
                alternativas=alternativas,
                correta_id=correta,
                hash_normalizado=pergunta_hash,
            )
        except AppException:
            raise
        except Exception as exc:
            logger.warning(
                "gemini_tentativa_falhou tentativa=%s/%s erro=%s",
                tentativa + 1,
                GEMINI_MAX_TENTATIVAS,
                exc,
            )
            if _erro_transitorio(exc):
                time.sleep(min(2**tentativa, 8))
            continue

    raise AppException(
        status_code=503,
        code=CodigoErro.IA_INDISPONIVEL,
        message=f"Não foi possível gerar uma pergunta válida após {GEMINI_MAX_TENTATIVAS} tentativas.",
    )
