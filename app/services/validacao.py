"""Validações de regras de entrada."""

from app.constantes import (
    CATEGORIAS,
    MAX_JOGADORES,
    MAX_NOME_JOGADOR,
    MAX_PONTUACAO_ALVO,
    MAX_TEMPO_RESPOSTA_SEGUNDOS,
    MIN_JOGADORES,
    MIN_NOME_JOGADOR,
    MIN_PONTUACAO_ALVO,
    MIN_TEMPO_RESPOSTA_SEGUNDOS,
    NIVEIS,
    CodigoErro,
)
from app.schemas.erros import AppException
from app.schemas.sala import CriarSalaRequest


def validar_criacao_sala(payload: CriarSalaRequest) -> None:
    validar_jogadores(payload.jogadores)
    validar_nivel(payload.nivel)
    validar_categorias(payload.categorias)
    validar_pontuacao_alvo(payload.pontuacao_alvo)
    validar_tempo_limite(payload.tempo_limite_segundos)


def validar_jogadores(jogadores: list) -> None:
    total = len(jogadores)
    if total < MIN_JOGADORES or total > MAX_JOGADORES:
        raise AppException(
            status_code=400,
            code=CodigoErro.VALIDACAO_SALA,
            message=f"Quantidade de jogadores deve ser entre {MIN_JOGADORES} e {MAX_JOGADORES}.",
        )

    nomes_normalizados: set[str] = set()
    for jogador in jogadores:
        nome = jogador.nome.strip()
        if len(nome) < MIN_NOME_JOGADOR or len(nome) > MAX_NOME_JOGADOR:
            raise AppException(
                status_code=400,
                code=CodigoErro.VALIDACAO_SALA,
                message=(
                    f"Nome do jogador deve ter entre {MIN_NOME_JOGADOR} e {MAX_NOME_JOGADOR} caracteres."
                ),
            )
        chave = nome.casefold()
        if chave in nomes_normalizados:
            raise AppException(
                status_code=400,
                code=CodigoErro.VALIDACAO_SALA,
                message="Nomes de jogadores não podem ser duplicados na mesma sala.",
            )
        nomes_normalizados.add(chave)


def validar_nivel(nivel: int) -> None:
    if nivel not in NIVEIS:
        raise AppException(
            status_code=400,
            code=CodigoErro.VALIDACAO_SALA,
            message="Nível inválido. Use um nível existente na lista fixa.",
        )


def validar_categorias(categorias: list[int]) -> None:
    if not categorias:
        raise AppException(
            status_code=400,
            code=CodigoErro.VALIDACAO_SALA,
            message="Selecione pelo menos uma categoria.",
        )

    if len(set(categorias)) != len(categorias):
        raise AppException(
            status_code=400,
            code=CodigoErro.VALIDACAO_SALA,
            message="Categorias duplicadas não são permitidas.",
        )

    invalidas = [categoria for categoria in categorias if categoria not in CATEGORIAS]
    if invalidas:
        raise AppException(
            status_code=400,
            code=CodigoErro.VALIDACAO_SALA,
            message="Uma ou mais categorias são inválidas.",
        )


def validar_pontuacao_alvo(pontuacao_alvo: int) -> None:
    if pontuacao_alvo < MIN_PONTUACAO_ALVO or pontuacao_alvo > MAX_PONTUACAO_ALVO:
        raise AppException(
            status_code=400,
            code=CodigoErro.VALIDACAO_SALA,
            message=f"Pontuação alvo deve estar entre {MIN_PONTUACAO_ALVO} e {MAX_PONTUACAO_ALVO}.",
        )
    if pontuacao_alvo % 10 != 0:
        raise AppException(
            status_code=400,
            code=CodigoErro.VALIDACAO_SALA,
            message="Pontuação alvo deve ser múltiplo de 10.",
        )


def validar_tempo_limite(tempo_limite_segundos: int) -> None:
    if (
        tempo_limite_segundos < MIN_TEMPO_RESPOSTA_SEGUNDOS
        or tempo_limite_segundos > MAX_TEMPO_RESPOSTA_SEGUNDOS
    ):
        raise AppException(
            status_code=400,
            code=CodigoErro.VALIDACAO_SALA,
            message=(
                f"Tempo limite deve estar entre {MIN_TEMPO_RESPOSTA_SEGUNDOS} e "
                f"{MAX_TEMPO_RESPOSTA_SEGUNDOS} segundos."
            ),
        )
