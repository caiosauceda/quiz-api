"""Rotas de criação e consulta de salas."""

from uuid import UUID

from fastapi import APIRouter, Response

from app.constantes import CodigoErro
from app.models.sala import ConfiguracaoSala, Sala
from app.schemas.erros import AppException
from app.schemas.sala import (
    ConfiguracaoSalaResponse,
    CriarSalaRequest,
    JogadorResponse,
    PerguntaAbertaResponse,
    SalaResponse,
)
from app.services.validacao import validar_criacao_sala
from app.store.sala_store import sala_store

router = APIRouter(prefix="/salas", tags=["Salas"])


def _to_response(sala: Sala) -> SalaResponse:
    jogador_da_vez_id = None
    if sala.jogadores_na_rodada and 0 <= sala.indice_jogador_da_vez < len(sala.jogadores_na_rodada):
        jogador_da_vez_id = sala.jogadores_na_rodada[sala.indice_jogador_da_vez]

    pergunta_aberta = None
    if sala.pergunta_aberta and not sala.pergunta_aberta.respondida:
        pergunta_aberta = PerguntaAbertaResponse(
            pergunta_id=sala.pergunta_aberta.id,
            jogador_id=sala.pergunta_aberta.jogador_id,
            expira_em=sala.pergunta_aberta.expira_em,
        )

    return SalaResponse(
        id=sala.id,
        configuracao=ConfiguracaoSalaResponse(
            nivel=sala.configuracao.nivel,
            categorias=sala.configuracao.categorias,
            pontuacao_alvo=sala.configuracao.pontuacao_alvo,
            tempo_limite_segundos=sala.configuracao.tempo_limite_segundos,
        ),
        jogadores=[
            JogadorResponse(
                id=jogador.id,
                nome=jogador.nome,
                pontuacao=jogador.pontuacao,
                ativo=jogador.ativo,
            )
            for jogador in sala.jogadores
        ],
        ordem_jogadores=sala.ordem_jogadores,
        estado=sala.estado,
        fase=sala.fase,
        rodada_atual=sala.rodada_atual,
        indice_jogador_da_vez=sala.indice_jogador_da_vez,
        jogador_da_vez_id=jogador_da_vez_id,
        pergunta_aberta=pergunta_aberta,
        vencedor_id=sala.vencedor_id,
        motivo_encerramento=sala.motivo_encerramento,
        ultimo_resultado_rodada=sala.ultimo_resultado_rodada,
        criada_em=sala.criada_em,
        atualizada_em=sala.atualizada_em,
        finalizada_em=sala.finalizada_em,
    )


@router.post("", response_model=SalaResponse, status_code=201)
def criar_sala(payload: CriarSalaRequest) -> SalaResponse:
    validar_criacao_sala(payload)

    configuracao = ConfiguracaoSala(
        nivel=payload.nivel,
        categorias=payload.categorias,
        pontuacao_alvo=payload.pontuacao_alvo,
        tempo_limite_segundos=payload.tempo_limite_segundos,
    )
    nomes_jogadores = [jogador.nome.strip() for jogador in payload.jogadores]
    sala = sala_store.criar(configuracao=configuracao, nomes_jogadores=nomes_jogadores)

    return _to_response(sala)


@router.get("/{sala_id}", response_model=SalaResponse)
def obter_sala(sala_id: UUID) -> SalaResponse:
    with sala_store.lock_sala(sala_id) as adquirido:
        if not adquirido:
            raise AppException(
                status_code=404,
                code=CodigoErro.SALA_NAO_ENCONTRADA,
                message="Sala não encontrada.",
            )
        sala = sala_store.obter(sala_id)
        if sala is None:
            raise AppException(
                status_code=404,
                code=CodigoErro.SALA_NAO_ENCONTRADA,
                message="Sala não encontrada.",
            )
        return _to_response(sala)


@router.post("/{sala_id}/fechar", status_code=204)
def fechar_sala(sala_id: UUID) -> Response:
    with sala_store.lock_sala(sala_id) as adquirido:
        if not adquirido:
            raise AppException(
                status_code=404,
                code=CodigoErro.SALA_NAO_ENCONTRADA,
                message="Sala não encontrada.",
            )
        _, erro = sala_store.fechar(sala_id)

    if erro == "NAO_ENCONTRADA":
        raise AppException(
            status_code=404,
            code=CodigoErro.SALA_NAO_ENCONTRADA,
            message="Sala não encontrada.",
        )
    if erro == "ESTADO_INVALIDO":
        raise AppException(
            status_code=409,
            code=CodigoErro.ESTADO_INVALIDO,
            message="A sala só pode ser fechada quando estiver FINALIZADA ou ENCERRADA_ERRO.",
        )
    return Response(status_code=204)
