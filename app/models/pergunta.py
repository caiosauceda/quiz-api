"""Modelos de domínio de pergunta/jogada."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass
class Alternativa:
    id: str
    texto: str


@dataclass
class Pergunta:
    id: UUID
    jogador_id: UUID
    categoria_id: int
    nivel_id: int
    enunciado: str
    alternativas: list[Alternativa]
    correta_id: str
    expira_em: datetime
    respondida: bool = False
    timeout: bool = False
    acertou: bool | None = None
    rodada_fechada: bool = False
