"""Rotas do fluxo de jogo (pergunta, resposta, rodada)."""

from uuid import UUID

from fastapi import APIRouter

from app.schemas.jogo import PerguntaResponse, ResponderRequest, ResponderResponse, RodadaResponse
from app.services.fluxo_jogo import obter_pergunta, obter_rodada, responder

router = APIRouter(prefix="/salas", tags=["Jogo"])


@router.get("/{sala_id}/pergunta", response_model=PerguntaResponse)
def get_pergunta(sala_id: UUID) -> PerguntaResponse:
    return obter_pergunta(sala_id)


@router.post("/{sala_id}/responder", response_model=ResponderResponse)
def post_responder(sala_id: UUID, payload: ResponderRequest) -> ResponderResponse:
    return responder(sala_id, payload)


@router.get("/{sala_id}/rodada", response_model=RodadaResponse)
def get_rodada(sala_id: UUID) -> RodadaResponse:
    return obter_rodada(sala_id)
