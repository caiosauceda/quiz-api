"""Store em memória das salas."""

import logging
import random
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from app.config import settings
from app.constantes import EstadoSala
from app.models.sala import ConfiguracaoSala, Jogador, Sala

logger = logging.getLogger(__name__)


class SalaStore:
    def __init__(self):
        self._salas: dict[UUID, Sala] = {}
        self._locks: dict[UUID, threading.RLock] = {}
        self._global_lock = threading.RLock()

    @contextmanager
    def lock_sala(self, sala_id: UUID) -> Iterator[bool]:
        """Adquire o lock da sala sem criar locks para IDs inexistentes.

        Retorna ``True`` quando a sala existe e o lock foi adquirido; ``False``
        caso contrário. Isso evita vazamento de locks causado por requisições
        com UUIDs aleatórios.
        """
        with self._global_lock:
            lock = self._locks.get(sala_id) if sala_id in self._salas else None
            if sala_id in self._salas and lock is None:
                lock = threading.RLock()
                self._locks[sala_id] = lock

        if lock is None:
            yield False
            return

        with lock:
            yield True

    def criar(self, configuracao: ConfiguracaoSala, nomes_jogadores: list[str]) -> Sala:
        agora = datetime.now(timezone.utc)
        jogadores = [Jogador(id=uuid4(), nome=nome.strip()) for nome in nomes_jogadores]
        ordem_jogadores = [jogador.id for jogador in jogadores]
        random.shuffle(ordem_jogadores)

        sala = Sala(
            id=uuid4(),
            configuracao=configuracao,
            jogadores=jogadores,
            ordem_jogadores=ordem_jogadores,
            criada_em=agora,
            atualizada_em=agora,
        )
        with self._global_lock:
            self._salas[sala.id] = sala
            self._locks[sala.id] = threading.RLock()
        logger.info("sala_criada sala_id=%s jogadores=%s", sala.id, len(sala.jogadores))
        return sala

    def obter(self, sala_id: UUID) -> Sala | None:
        with self._global_lock:
            return self._salas.get(sala_id)

    def fechar(self, sala_id: UUID) -> tuple[Sala | None, str | None]:
        with self._global_lock:
            sala = self._salas.get(sala_id)
            if sala is None:
                return None, "NAO_ENCONTRADA"
            if sala.estado not in {EstadoSala.FINALIZADA, EstadoSala.ENCERRADA_ERRO}:
                return sala, "ESTADO_INVALIDO"
            self._salas.pop(sala_id, None)
            self._locks.pop(sala_id, None)
            return sala, None

    def limpar_expiradas(self) -> int:
        agora = datetime.now(timezone.utc)
        ttl = timedelta(minutes=settings.sala_ttl_minutos)
        removidas = 0

        with self._global_lock:
            ids_para_remover: list[UUID] = []
            for sala_id, sala in self._salas.items():
                if sala.estado not in {EstadoSala.FINALIZADA, EstadoSala.ENCERRADA_ERRO}:
                    continue
                referencia = sala.finalizada_em or sala.atualizada_em
                if agora - referencia >= ttl:
                    ids_para_remover.append(sala_id)

            for sala_id in ids_para_remover:
                self._salas.pop(sala_id, None)
                self._locks.pop(sala_id, None)
                removidas += 1
                logger.info("sala_removida_ttl sala_id=%s", sala_id)

        return removidas


sala_store = SalaStore()
