"""Regras e motor do jogo."""

import random
from datetime import datetime, timezone
from uuid import UUID

from app.constantes import PONTOS_POR_ACERTO, CodigoErro, EstadoSala, FaseJogo
from app.models.sala import Jogador, Sala
from app.schemas.erros import AppException


def sortear_categoria(categorias: list[int]) -> int:
    if not categorias:
        raise AppException(400, CodigoErro.VALIDACAO_SALA, "Lista de categorias vazia.")
    return random.choice(categorias)


def jogador_por_id(sala: Sala, jogador_id: UUID) -> Jogador:
    for jogador in sala.jogadores:
        if jogador.id == jogador_id:
            return jogador
    raise AppException(404, CodigoErro.ESTADO_INVALIDO, "Jogador não encontrado na sala.")


def obter_jogador_da_vez(sala: Sala) -> Jogador:
    if not sala.jogadores_na_rodada:
        raise AppException(409, CodigoErro.ESTADO_INVALIDO, "Rodada não iniciada.")
    if sala.indice_jogador_da_vez < 0 or sala.indice_jogador_da_vez >= len(sala.jogadores_na_rodada):
        raise AppException(409, CodigoErro.ESTADO_INVALIDO, "Índice do jogador da vez inválido.")
    jogador_id = sala.jogadores_na_rodada[sala.indice_jogador_da_vez]
    return jogador_por_id(sala, jogador_id)


def iniciar_rodada(sala: Sala, *, forcar_nova_categoria: bool = True) -> None:
    if sala.estado in {EstadoSala.FINALIZADA, EstadoSala.ENCERRADA_ERRO}:
        raise AppException(409, CodigoErro.ESTADO_INVALIDO, "A sala já foi encerrada.")

    if sala.fase == FaseJogo.MATA_MATA:
        if not sala.jogadores_na_rodada:
            raise AppException(409, CodigoErro.ESTADO_INVALIDO, "Mata-mata sem jogadores.")
    else:
        sala.jogadores_na_rodada = [jid for jid in sala.ordem_jogadores if jogador_por_id(sala, jid).ativo]

    if not sala.jogadores_na_rodada:
        raise AppException(409, CodigoErro.ESTADO_INVALIDO, "Não há jogadores ativos para a rodada.")

    if forcar_nova_categoria or sala.categoria_rodada_atual is None:
        sala.categoria_rodada_atual = sortear_categoria(sala.configuracao.categorias)

    sala.respostas_rodada = {}
    sala.indice_jogador_da_vez = 0
    sala.estado = EstadoSala.AGUARDANDO_PERGUNTA
    sala.atualizada_em = datetime.now(timezone.utc)


def registrar_resposta(sala: Sala, jogador_id: UUID, acertou: bool) -> dict:
    if sala.estado != EstadoSala.AGUARDANDO_RESPOSTA:
        raise AppException(409, CodigoErro.ESTADO_INVALIDO, "Não há resposta aguardando nesta sala.")

    jogador_vez = obter_jogador_da_vez(sala)
    if jogador_vez.id != jogador_id:
        raise AppException(409, CodigoErro.JOGADOR_FORA_DA_VEZ, "Não é a vez deste jogador.")

    if jogador_id in sala.respostas_rodada:
        return {
            "jogador_id": str(jogador_id),
            "acertou": sala.respostas_rodada[jogador_id],
            "pontuacao": jogador_vez.pontuacao,
            # Um reenvio não fecha a rodada; o flag real fica na pergunta.
            "rodada_fechada": False,
        }

    sala.respostas_rodada[jogador_id] = bool(acertou)

    if acertou and sala.fase == FaseJogo.NORMAL:
        jogador_vez.pontuacao += PONTOS_POR_ACERTO

    sala.atualizada_em = datetime.now(timezone.utc)

    rodada_fechada = False
    if len(sala.respostas_rodada) >= len(sala.jogadores_na_rodada):
        fechar_rodada(sala)
        rodada_fechada = True
    else:
        sala.indice_jogador_da_vez += 1
        sala.estado = EstadoSala.AGUARDANDO_PERGUNTA

    return {
        "jogador_id": str(jogador_id),
        "acertou": bool(acertou),
        "pontuacao": jogador_vez.pontuacao,
        "rodada_fechada": rodada_fechada,
    }


def fechar_rodada(sala: Sala) -> dict:
    if sala.estado in {EstadoSala.FINALIZADA, EstadoSala.ENCERRADA_ERRO}:
        raise AppException(409, CodigoErro.ESTADO_INVALIDO, "A sala já foi encerrada.")

    if not sala.jogadores_na_rodada:
        raise AppException(409, CodigoErro.ESTADO_INVALIDO, "Rodada sem jogadores.")

    if len(sala.respostas_rodada) < len(sala.jogadores_na_rodada):
        raise AppException(409, CodigoErro.ESTADO_INVALIDO, "A rodada ainda não foi concluída por todos.")

    sala.estado = EstadoSala.RODADA_FECHADA
    sala.atualizada_em = datetime.now(timezone.utc)
    rodada_fechada = sala.rodada_atual

    if sala.fase == FaseJogo.MATA_MATA:
        resultado = _fechar_rodada_mata_mata(sala)
    else:
        resultado = _fechar_rodada_normal(sala)
    # A rodada pode ter avançado durante o fechamento; o resultado pertence
    # à rodada que acabou de ser concluída.
    resultado["rodada_atual"] = rodada_fechada
    sala.ultimo_resultado_rodada = resultado
    return resultado


def _jogadores_por_ids(sala: Sala, ids: list[UUID]) -> list[Jogador]:
    return [jogador_por_id(sala, jid) for jid in ids]


def _finalizar_com_vencedor(sala: Sala, vencedor: Jogador, *, motivo: str) -> dict:
    sala.estado = EstadoSala.FINALIZADA
    sala.vencedor_id = vencedor.id
    sala.finalizada_em = datetime.now(timezone.utc)
    sala.atualizada_em = sala.finalizada_em
    return {
        "tipo": "FINALIZADA",
        "motivo": motivo,
        "vencedor_id": str(vencedor.id),
        "ranking": _ranking(sala),
    }


def _ranking(sala: Sala) -> list[dict]:
    # Vencedor primeiro, depois jogadores ativos, depois pontuação e ordem inicial.
    jogadores_ordenados = sorted(
        sala.jogadores,
        key=lambda j: (
            0 if j.id == sala.vencedor_id else 1,
            0 if j.ativo else 1,
            -j.pontuacao,
            sala.ordem_jogadores.index(j.id) if j.id in sala.ordem_jogadores else 9999,
        ),
    )
    return [
        {
            "jogador_id": str(j.id),
            "nome": j.nome,
            "pontuacao": j.pontuacao,
            "ativo": j.ativo,
        }
        for j in jogadores_ordenados
    ]


def obter_ranking(sala: Sala) -> list[dict]:
    return _ranking(sala)


def _fechar_rodada_normal(sala: Sala) -> dict:
    jogadores = _jogadores_por_ids(sala, sala.jogadores_na_rodada)
    alvo = sala.configuracao.pontuacao_alvo
    atingiram_alvo = [j for j in jogadores if j.pontuacao >= alvo]

    if not atingiram_alvo:
        sala.rodada_atual += 1
        iniciar_rodada(sala, forcar_nova_categoria=True)
        return {
            "tipo": "PROXIMA_RODADA",
            "motivo": None,
            "fase": FaseJogo.NORMAL.value,
            "ranking": _ranking(sala),
        }

    maior_pontuacao = max(j.pontuacao for j in atingiram_alvo)
    topo = [j for j in jogadores if j.pontuacao == maior_pontuacao]

    if len(topo) == 1:
        return _finalizar_com_vencedor(sala, topo[0], motivo="PONTUACAO_ALVO")

    # Empate na maior pontuação; se >= alvo, vai para mata-mata entre os do topo.
    for j in jogadores:
        if j.id not in {t.id for t in topo}:
            j.ativo = False

    sala.fase = FaseJogo.MATA_MATA
    sala.estado = EstadoSala.AGUARDANDO_PERGUNTA
    sala.jogadores_na_rodada = [j.id for j in topo]
    sala.respostas_rodada = {}
    sala.indice_jogador_da_vez = 0
    sala.categoria_rodada_atual = sortear_categoria(sala.configuracao.categorias)
    sala.rodada_atual += 1
    sala.atualizada_em = datetime.now(timezone.utc)
    return {
        "tipo": "MATA_MATA",
        "motivo": "EMPATE_TOPO",
        "fase": FaseJogo.MATA_MATA.value,
        "jogadores": [str(j.id) for j in topo],
        "ranking": _ranking(sala),
    }


def _fechar_rodada_mata_mata(sala: Sala) -> dict:
    jogadores = _jogadores_por_ids(sala, sala.jogadores_na_rodada)
    corretos = [j for j in jogadores if sala.respostas_rodada.get(j.id) is True]
    errados = [j for j in jogadores if sala.respostas_rodada.get(j.id) is False]

    # Todos acertaram ou todos erraram: ninguém eliminado, nova rodada de mata-mata.
    if len(corretos) == 0 or len(errados) == 0:
        motivo = "TODOS_ACERTARAM" if len(errados) == 0 else "TODOS_ERRARAM"
        sala.jogadores_na_rodada = [j.id for j in jogadores]
        sala.respostas_rodada = {}
        sala.indice_jogador_da_vez = 0
        sala.categoria_rodada_atual = sortear_categoria(sala.configuracao.categorias)
        sala.estado = EstadoSala.AGUARDANDO_PERGUNTA
        sala.rodada_atual += 1
        sala.atualizada_em = datetime.now(timezone.utc)
        return {
            "tipo": "MATA_MATA_CONTINUA",
            "motivo": motivo,
            "fase": FaseJogo.MATA_MATA.value,
            "jogadores": [str(j.id) for j in jogadores],
            "ranking": _ranking(sala),
        }

    # Quem errou é eliminado; quem acertou segue.
    for j in errados:
        j.ativo = False

    sobreviventes = corretos
    if len(sobreviventes) == 1:
        return _finalizar_com_vencedor(sala, sobreviventes[0], motivo="ELIMINACAO")

    sala.jogadores_na_rodada = [j.id for j in sobreviventes]
    sala.respostas_rodada = {}
    sala.indice_jogador_da_vez = 0
    sala.categoria_rodada_atual = sortear_categoria(sala.configuracao.categorias)
    sala.estado = EstadoSala.AGUARDANDO_PERGUNTA
    sala.rodada_atual += 1
    sala.atualizada_em = datetime.now(timezone.utc)
    return {
        "tipo": "MATA_MATA_CONTINUA",
        "motivo": "ELIMINACAO",
        "fase": FaseJogo.MATA_MATA.value,
        "jogadores": [str(j.id) for j in sobreviventes],
        "ranking": _ranking(sala),
    }
