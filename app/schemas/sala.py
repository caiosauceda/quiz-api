"""Schemas públicos relacionados a sala."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.constantes import EstadoSala, FaseJogo
from app.schemas.jogo import ResultadoRodadaResponse


class JogadorCriacao(BaseModel):
    nome: str = Field(..., description="Nome do jogador")


class CriarSalaRequest(BaseModel):
    jogadores: list[JogadorCriacao] = Field(...)
    nivel: int = Field(..., description="ID do nível")
    categorias: list[int] = Field(..., description="IDs das categorias")
    pontuacao_alvo: int = Field(..., description="Pontuação para vencer")
    tempo_limite_segundos: int = Field(..., description="Tempo limite por resposta em segundos")


class JogadorResponse(BaseModel):
    id: UUID
    nome: str
    pontuacao: int
    ativo: bool


class ConfiguracaoSalaResponse(BaseModel):
    nivel: int
    categorias: list[int]
    pontuacao_alvo: int
    tempo_limite_segundos: int


class PerguntaAbertaResponse(BaseModel):
    pergunta_id: UUID
    jogador_id: UUID
    expira_em: datetime


class SalaResponse(BaseModel):
    id: UUID
    configuracao: ConfiguracaoSalaResponse
    jogadores: list[JogadorResponse]
    ordem_jogadores: list[UUID]
    estado: EstadoSala
    fase: FaseJogo
    rodada_atual: int
    indice_jogador_da_vez: int
    jogador_da_vez_id: UUID | None = None
    pergunta_aberta: PerguntaAbertaResponse | None = None
    vencedor_id: UUID | None = None
    motivo_encerramento: str | None = None
    ultimo_resultado_rodada: ResultadoRodadaResponse | None = None
    criada_em: datetime
    atualizada_em: datetime
    finalizada_em: datetime | None = None
