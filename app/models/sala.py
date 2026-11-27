"""Modelos de domínio da sala."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from uuid import UUID

from app.constantes import EstadoSala, FaseJogo
from app.models.pergunta import Pergunta


@dataclass
class Jogador:
    id: UUID
    nome: str
    pontuacao: int = 0
    ativo: bool = True


@dataclass
class ConfiguracaoSala:
    nivel: int
    categorias: list[int]
    pontuacao_alvo: int
    tempo_limite_segundos: int


@dataclass
class Sala:
    id: UUID
    configuracao: ConfiguracaoSala
    jogadores: list[Jogador]
    ordem_jogadores: list[UUID]
    estado: EstadoSala = EstadoSala.AGUARDANDO_PERGUNTA
    fase: FaseJogo = FaseJogo.NORMAL
    rodada_atual: int = 1
    indice_jogador_da_vez: int = 0
    categoria_rodada_atual: int | None = None
    jogadores_na_rodada: list[UUID] = field(default_factory=list)
    respostas_rodada: dict[UUID, bool] = field(default_factory=dict)
    historico_perguntas: set[str] = field(default_factory=set)
    pergunta_aberta: Pergunta | None = None
    ultimo_resultado_rodada: dict | None = None
    ultimo_evento: dict | None = None
    vencedor_id: UUID | None = None
    motivo_encerramento: str | None = None
    criada_em: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    atualizada_em: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    finalizada_em: datetime | None = None
