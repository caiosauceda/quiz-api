import threading
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from app.config import settings
from app.constantes import EstadoSala
from app.models.sala import ConfiguracaoSala, Jogador, Sala
from app.store.sala_store import SalaStore


def configuracao() -> ConfiguracaoSala:
    return ConfiguracaoSala(
        nivel=1,
        categorias=[1],
        pontuacao_alvo=10,
        tempo_limite_segundos=30,
    )


def test_lock_nao_cria_lock_para_sala_inexistente():
    store = SalaStore()

    with store.lock_sala(uuid4()) as adquirido:
        assert adquirido is False

    assert store._locks == {}


def test_lock_retorna_true_para_sala_existente():
    store = SalaStore()
    sala = store.criar(configuracao(), ["Ana", "Beto"])

    with store.lock_sala(sala.id) as adquirido:
        assert adquirido is True

    assert sala.id in store._locks


def test_ttl_remove_sala_finalizada_criada_direto_no_model():
    store = SalaStore()
    jogador = Jogador(id=uuid4(), nome="Ana")
    sala = Sala(
        id=uuid4(),
        configuracao=configuracao(),
        jogadores=[jogador],
        ordem_jogadores=[jogador.id],
    )
    sala.estado = EstadoSala.FINALIZADA
    sala.finalizada_em = datetime.now(timezone.utc) - timedelta(minutes=settings.sala_ttl_minutos + 1)
    store._salas[sala.id] = sala
    store._locks[sala.id] = threading.RLock()

    assert store.limpar_expiradas() == 1
    assert store.obter(sala.id) is None
    assert sala.id not in store._locks


def test_ttl_nao_remove_sala_ativa():
    store = SalaStore()
    sala = store.criar(configuracao(), ["Ana", "Beto"])
    sala.atualizada_em = datetime.now(timezone.utc) - timedelta(days=1)

    assert store.limpar_expiradas() == 0
    assert store.obter(sala.id) is sala


def test_fechar_remove_sala_e_lock():
    store = SalaStore()
    sala = store.criar(configuracao(), ["Ana", "Beto"])
    sala.estado = EstadoSala.FINALIZADA
    sala.finalizada_em = datetime.now(timezone.utc)

    sala_fechada, erro = store.fechar(sala.id)

    assert sala_fechada is sala
    assert erro is None
    assert store.obter(sala.id) is None
    assert sala.id not in store._locks


def test_fechar_sala_ativa_retorna_estado_invalido():
    store = SalaStore()
    sala = store.criar(configuracao(), ["Ana", "Beto"])

    sala_fechada, erro = store.fechar(sala.id)

    assert sala_fechada is sala
    assert erro == "ESTADO_INVALIDO"
    assert store.obter(sala.id) is sala
