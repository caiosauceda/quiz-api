"""Rotas de opções do jogo (categorias e níveis)."""

from fastapi import APIRouter

from app.constantes import CATEGORIAS, NIVEIS
from app.schemas.opcoes import OpcaoResponse

router = APIRouter(tags=["Opções"])


@router.get("/categorias", response_model=list[OpcaoResponse])
def listar_categorias() -> list[OpcaoResponse]:
    return [OpcaoResponse(id=id_, nome=nome) for id_, nome in CATEGORIAS.items()]


@router.get("/niveis", response_model=list[OpcaoResponse])
def listar_niveis() -> list[OpcaoResponse]:
    return [OpcaoResponse(id=id_, nome=nome) for id_, nome in NIVEIS.items()]
