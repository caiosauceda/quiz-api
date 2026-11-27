from datetime import datetime, timezone
from uuid import uuid4

import pytest

from app.constantes import PONTOS_POR_ACERTO, EstadoSala, FaseJogo
from app.models.sala import ConfiguracaoSala, Jogador, Sala
from app.schemas.erros import AppException
from app.services import jogo


def make_sala(nomes=None, pontuacao_alvo=20, categorias=None, tempo=30):
    nomes = nomes or ["Ana", "Beto", "Caio"]
    categorias = categorias or [1, 2]
    jogadores = [Jogador(id=uuid4(), nome=nome) for nome in nomes]
    ordem = [j.id for j in jogadores]
    return Sala(
        id=uuid4(),
        configuracao=ConfiguracaoSala(
            nivel=1,
            categorias=categorias,
            pontuacao_alvo=pontuacao_alvo,
            tempo_limite_segundos=tempo,
        ),
        jogadores=jogadores,
        ordem_jogadores=ordem,
        criada_em=datetime.now(timezone.utc),
        atualizada_em=datetime.now(timezone.utc),
    )


def abrir_resposta_para_vez(sala: Sala):
    sala.estado = EstadoSala.AGUARDANDO_RESPOSTA


def test_sortear_categoria_retorna_categoria_valida():
    categorias = [1, 3, 5]
    for _ in range(20):
        assert jogo.sortear_categoria(categorias) in categorias


def test_iniciar_rodada_define_categoria_jogadores_e_estado():
    sala = make_sala(nomes=["Ana", "Beto"], categorias=[2])
    jogo.iniciar_rodada(sala)
    assert sala.categoria_rodada_atual == 2
    assert sala.jogadores_na_rodada == sala.ordem_jogadores
    assert sala.respostas_rodada == {}
    assert sala.indice_jogador_da_vez == 0
    assert sala.estado == EstadoSala.AGUARDANDO_PERGUNTA


def test_registrar_resposta_soma_pontos_no_normal():
    sala = make_sala(nomes=["Ana", "Beto"], pontuacao_alvo=50)
    jogo.iniciar_rodada(sala)
    abrir_resposta_para_vez(sala)
    jogador = jogo.obter_jogador_da_vez(sala)

    resultado = jogo.registrar_resposta(sala, jogador.id, True)

    assert resultado["acertou"] is True
    assert jogador.pontuacao == PONTOS_POR_ACERTO
    assert sala.estado == EstadoSala.AGUARDANDO_PERGUNTA


def test_registrar_resposta_errada_nao_soma_pontos():
    sala = make_sala(nomes=["Ana", "Beto"], pontuacao_alvo=50)
    jogo.iniciar_rodada(sala)
    abrir_resposta_para_vez(sala)
    jogador = jogo.obter_jogador_da_vez(sala)

    jogo.registrar_resposta(sala, jogador.id, False)

    assert jogador.pontuacao == 0


def test_nao_vence_no_meio_da_rodada():
    sala = make_sala(nomes=["Ana", "Beto"], pontuacao_alvo=10)
    jogo.iniciar_rodada(sala)
    abrir_resposta_para_vez(sala)
    j1 = jogo.obter_jogador_da_vez(sala)
    jogo.registrar_resposta(sala, j1.id, True)  # atinge 10, mas Beto ainda não jogou

    assert j1.pontuacao == 10
    assert sala.estado == EstadoSala.AGUARDANDO_PERGUNTA
    assert sala.vencedor_id is None


def test_fim_rodada_sem_ninguem_atingindo_alvo_vai_para_proxima():
    sala = make_sala(nomes=["Ana", "Beto"], pontuacao_alvo=50)
    jogo.iniciar_rodada(sala)
    for jid in list(sala.jogadores_na_rodada):
        abrir_resposta_para_vez(sala)
        jogo.registrar_resposta(sala, jid, False)

    assert sala.estado == EstadoSala.AGUARDANDO_PERGUNTA
    assert sala.rodada_atual == 2
    assert sala.fase == FaseJogo.NORMAL


def test_fim_rodada_vencedor_unico():
    sala = make_sala(nomes=["Ana", "Beto"], pontuacao_alvo=10)
    jogo.iniciar_rodada(sala)

    abrir_resposta_para_vez(sala)
    j1 = jogo.obter_jogador_da_vez(sala)
    jogo.registrar_resposta(sala, j1.id, True)

    abrir_resposta_para_vez(sala)
    j2 = jogo.obter_jogador_da_vez(sala)
    resultado = jogo.registrar_resposta(sala, j2.id, False)

    assert sala.estado == EstadoSala.FINALIZADA
    assert sala.vencedor_id == j1.id
    assert resultado["rodada_fechada"] is True


def test_empate_no_topo_com_alvo_atingido_vai_para_mata_mata():
    sala = make_sala(nomes=["Ana", "Beto", "Caio"], pontuacao_alvo=10)
    jogo.iniciar_rodada(sala)
    ids = list(sala.jogadores_na_rodada)

    abrir_resposta_para_vez(sala)
    jogo.registrar_resposta(sala, ids[0], True)   # Ana 10
    abrir_resposta_para_vez(sala)
    jogo.registrar_resposta(sala, ids[1], True)   # Beto 10
    abrir_resposta_para_vez(sala)
    jogo.registrar_resposta(sala, ids[2], False)  # Caio 0

    assert sala.fase == FaseJogo.MATA_MATA
    assert sala.estado == EstadoSala.AGUARDANDO_PERGUNTA
    assert set(sala.jogadores_na_rodada) == {ids[0], ids[1]}
    caio = jogo.jogador_por_id(sala, ids[2])
    assert caio.ativo is False
    assert sala.ultimo_resultado_rodada["tipo"] == "MATA_MATA"
    assert sala.ultimo_resultado_rodada["motivo"] == "EMPATE_TOPO"


def test_mata_mata_nao_soma_pontos():
    sala = make_sala(nomes=["Ana", "Beto"], pontuacao_alvo=10)
    # prepara mata-mata direto
    sala.fase = FaseJogo.MATA_MATA
    sala.jogadores_na_rodada = [sala.jogadores[0].id, sala.jogadores[1].id]
    sala.estado = EstadoSala.AGUARDANDO_PERGUNTA
    sala.categoria_rodada_atual = 1
    sala.jogadores[0].pontuacao = 10
    sala.jogadores[1].pontuacao = 10

    abrir_resposta_para_vez(sala)
    j1 = jogo.obter_jogador_da_vez(sala)
    jogo.registrar_resposta(sala, j1.id, True)

    assert j1.pontuacao == 10


def test_mata_mata_erro_elimina_e_acerto_vence():
    sala = make_sala(nomes=["Ana", "Beto"], pontuacao_alvo=10)
    sala.fase = FaseJogo.MATA_MATA
    sala.jogadores_na_rodada = [sala.jogadores[0].id, sala.jogadores[1].id]
    sala.estado = EstadoSala.AGUARDANDO_PERGUNTA
    sala.categoria_rodada_atual = 1
    sala.jogadores[0].pontuacao = 10
    sala.jogadores[1].pontuacao = 10

    abrir_resposta_para_vez(sala)
    jogo.registrar_resposta(sala, sala.jogadores[0].id, True)
    abrir_resposta_para_vez(sala)
    jogo.registrar_resposta(sala, sala.jogadores[1].id, False)

    assert sala.estado == EstadoSala.FINALIZADA
    assert sala.vencedor_id == sala.jogadores[0].id
    assert sala.jogadores[1].ativo is False
    assert sala.ultimo_resultado_rodada["tipo"] == "FINALIZADA"
    assert sala.ultimo_resultado_rodada["motivo"] == "ELIMINACAO"


def test_mata_mata_todos_acertam_continua():
    sala = make_sala(nomes=["Ana", "Beto"], pontuacao_alvo=10)
    sala.fase = FaseJogo.MATA_MATA
    sala.jogadores_na_rodada = [sala.jogadores[0].id, sala.jogadores[1].id]
    sala.estado = EstadoSala.AGUARDANDO_PERGUNTA
    sala.categoria_rodada_atual = 1

    abrir_resposta_para_vez(sala)
    jogo.registrar_resposta(sala, sala.jogadores[0].id, True)
    abrir_resposta_para_vez(sala)
    jogo.registrar_resposta(sala, sala.jogadores[1].id, True)

    assert sala.estado == EstadoSala.AGUARDANDO_PERGUNTA
    assert sala.fase == FaseJogo.MATA_MATA
    assert len(sala.jogadores_na_rodada) == 2
    assert sala.jogadores[0].ativo is True
    assert sala.jogadores[1].ativo is True
    assert sala.ultimo_resultado_rodada["tipo"] == "MATA_MATA_CONTINUA"
    assert sala.ultimo_resultado_rodada["motivo"] == "TODOS_ACERTARAM"


def test_mata_mata_todos_erram_continua():
    sala = make_sala(nomes=["Ana", "Beto"], pontuacao_alvo=10)
    sala.fase = FaseJogo.MATA_MATA
    sala.jogadores_na_rodada = [sala.jogadores[0].id, sala.jogadores[1].id]
    sala.estado = EstadoSala.AGUARDANDO_PERGUNTA
    sala.categoria_rodada_atual = 1

    abrir_resposta_para_vez(sala)
    jogo.registrar_resposta(sala, sala.jogadores[0].id, False)
    abrir_resposta_para_vez(sala)
    jogo.registrar_resposta(sala, sala.jogadores[1].id, False)

    assert sala.estado == EstadoSala.AGUARDANDO_PERGUNTA
    assert sala.fase == FaseJogo.MATA_MATA
    assert len(sala.jogadores_na_rodada) == 2
    assert sala.ultimo_resultado_rodada["tipo"] == "MATA_MATA_CONTINUA"
    assert sala.ultimo_resultado_rodada["motivo"] == "TODOS_ERRARAM"


def test_resposta_duplicada_e_idempotente():
    sala = make_sala(nomes=["Ana", "Beto"], pontuacao_alvo=50)
    jogo.iniciar_rodada(sala)
    abrir_resposta_para_vez(sala)
    j1 = jogo.obter_jogador_da_vez(sala)

    r1 = jogo.registrar_resposta(sala, j1.id, True)
    # simula reenvio indevido no mesmo estado - resposta já registrada
    sala.estado = EstadoSala.AGUARDANDO_RESPOSTA
    sala.indice_jogador_da_vez = 0
    r2 = jogo.registrar_resposta(sala, j1.id, True)

    assert j1.pontuacao == PONTOS_POR_ACERTO
    assert r1["acertou"] is True
    assert r2["acertou"] is True
    assert r2["rodada_fechada"] is False


def test_ranking_coloca_vencedor_primeiro_mesmo_empatado():
    sala = make_sala(nomes=["Beto", "Caio", "Ana"])
    for jogador in sala.jogadores:
        jogador.pontuacao = 10
    sala.jogadores[0].ativo = False
    sala.jogadores[1].ativo = False
    sala.vencedor_id = sala.jogadores[2].id

    ranking = jogo.obter_ranking(sala)

    assert ranking[0]["jogador_id"] == str(sala.jogadores[2].id)
    assert ranking[0]["ativo"] is True
    assert ranking[0]["nome"] == "Ana"


def test_ranking_coloca_ativos_antes_de_eliminados_com_mais_pontos():
    sala = make_sala(nomes=["Ana", "Beto"])
    sala.jogadores[0].pontuacao = 30
    sala.jogadores[0].ativo = False
    sala.jogadores[1].pontuacao = 10
    sala.jogadores[1].ativo = True

    ranking = jogo.obter_ranking(sala)

    assert ranking[0]["jogador_id"] == str(sala.jogadores[1].id)
    assert ranking[1]["jogador_id"] == str(sala.jogadores[0].id)


def test_jogador_fora_da_vez_gera_erro():
    sala = make_sala(nomes=["Ana", "Beto"], pontuacao_alvo=50)
    jogo.iniciar_rodada(sala)
    abrir_resposta_para_vez(sala)
    vez = jogo.obter_jogador_da_vez(sala)
    outro = [j for j in sala.jogadores if j.id != vez.id][0]

    with pytest.raises(AppException) as exc:
        jogo.registrar_resposta(sala, outro.id, True)
    assert exc.value.code == "JOGADOR_FORA_DA_VEZ"
