"""Schemas públicos relacionados ao fluxo de jogo."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.constantes import EstadoSala, FaseJogo


class AlternativaResponse(BaseModel):
    id: str
    texto: str


class PerguntaResponse(BaseModel):
    pergunta_id: UUID
    sala_id: UUID
    jogador_id: UUID
    rodada_atual: int
    fase: FaseJogo
    categoria_id: int
    nivel_id: int
    enunciado: str
    alternativas: list[AlternativaResponse]
    expira_em: datetime


class ResponderRequest(BaseModel):
    pergunta_id: UUID
    alternativa_id: str | None = Field(default=None, description="ID da alternativa escolhida")
    timeout: bool = Field(default=False, description="Indica timeout automático do cliente")


class ResponderResponse(BaseModel):
    sala_id: UUID
    pergunta_id: UUID
    jogador_id: UUID
    acertou: bool
    timeout: bool
    pontuacao_jogador: int
    rodada_fechada: bool
    estado_sala: EstadoSala
    fase: FaseJogo
    alternativa_correta_id: str
    vencedor_id: UUID | None = None


class RankingItemResponse(BaseModel):
    jogador_id: str
    nome: str
    pontuacao: int
    ativo: bool


class ResultadoRodadaResponse(BaseModel):
    tipo: str
    motivo: str | None = None
    mensagem: str | None = None
    fase: FaseJogo | None = None
    vencedor_id: UUID | None = None
    jogadores: list[UUID] = Field(default_factory=list)
    jogadores_na_rodada: list[UUID] = Field(default_factory=list)
    rodada_atual: int | None = None
    ranking: list[RankingItemResponse] = Field(default_factory=list)
    ultimo_evento: dict | None = None


class RodadaResponse(BaseModel):
    sala_id: UUID
    rodada_atual: int
    estado_sala: EstadoSala
    fase: FaseJogo
    resultado: ResultadoRodadaResponse | None = None
