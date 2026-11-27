"""Orquestração do fluxo de jogo (HTTP + regras + IA)."""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from app.constantes import CATEGORIAS, NIVEIS, CodigoErro, EstadoSala
from app.models.pergunta import Alternativa, Pergunta
from app.models.sala import Sala
from app.schemas.erros import AppException
from app.schemas.jogo import AlternativaResponse, PerguntaResponse, ResponderRequest, ResponderResponse, RodadaResponse
from app.services import jogo
from app.services.gemini import gerar_pergunta
from app.store.sala_store import sala_store

logger = logging.getLogger(__name__)


def _agora() -> datetime:
    return datetime.now(timezone.utc)


@contextmanager
def _sala_com_lock(sala_id: UUID) -> Iterator[Sala]:
    """Adquire o lock da sala ou levanta 404 sem criar locks órfãos."""
    with sala_store.lock_sala(sala_id) as adquirido:
        if not adquirido:
            raise AppException(404, CodigoErro.SALA_NAO_ENCONTRADA, "Sala não encontrada.")
        sala = sala_store.obter(sala_id)
        if sala is None:
            raise AppException(404, CodigoErro.SALA_NAO_ENCONTRADA, "Sala não encontrada.")
        yield sala


def obter_sala_ou_404(sala_id: UUID) -> Sala:
    sala = sala_store.obter(sala_id)
    if sala is None:
        raise AppException(404, CodigoErro.SALA_NAO_ENCONTRADA, "Sala não encontrada.")
    return sala


def _garantir_sala_ativa(sala: Sala) -> None:
    if sala.estado == EstadoSala.ENCERRADA_ERRO:
        raise AppException(409, CodigoErro.ESTADO_INVALIDO, "A sala foi encerrada por erro.")
    if sala.estado == EstadoSala.FINALIZADA:
        raise AppException(409, CodigoErro.ESTADO_INVALIDO, "A sala já foi finalizada.")


def _marcar_encerrada_erro(sala: Sala, mensagem: str) -> None:
    sala.estado = EstadoSala.ENCERRADA_ERRO
    sala.motivo_encerramento = mensagem
    sala.finalizada_em = _agora()
    sala.atualizada_em = sala.finalizada_em
    sala.pergunta_aberta = None
    sala.ultimo_evento = None
    sala.ultimo_resultado_rodada = {
        "tipo": "ENCERRADA_ERRO",
        "mensagem": mensagem,
        "rodada_atual": sala.rodada_atual,
        "ranking": jogo.obter_ranking(sala),
        "vencedor_id": None,
    }
    logger.warning("sala_encerrada_erro sala_id=%s motivo=%s", sala.id, mensagem)


def _resolver_timeout_se_expirado(sala: Sala) -> bool:
    pergunta = sala.pergunta_aberta
    if not pergunta or pergunta.respondida:
        return False
    if sala.estado != EstadoSala.AGUARDANDO_RESPOSTA:
        return False
    if _agora() <= pergunta.expira_em:
        return False

    # Captura antes de registrar: o timeout pode fechar a rodada e incrementá-la.
    rodada_evento = sala.rodada_atual
    resultado = jogo.registrar_resposta(sala, pergunta.jogador_id, False)
    pergunta.respondida = True
    pergunta.timeout = True
    pergunta.acertou = False
    pergunta.rodada_fechada = bool(resultado.get("rodada_fechada"))

    # Evento separado do resultado: não contamina a rodada anterior.
    sala.ultimo_evento = {
        "tipo": "TIMEOUT",
        "rodada_atual": rodada_evento,
        "jogador_id": str(pergunta.jogador_id),
        "pergunta_id": str(pergunta.id),
    }

    logger.info(
        "timeout_resolvido sala_id=%s pergunta_id=%s jogador_id=%s rodada_fechada=%s",
        sala.id,
        pergunta.id,
        pergunta.jogador_id,
        pergunta.rodada_fechada,
    )
    if sala.estado == EstadoSala.FINALIZADA:
        logger.info("sala_finalizada sala_id=%s vencedor_id=%s", sala.id, sala.vencedor_id)
    return True


def _gerar_pergunta_aberta(sala: Sala) -> Pergunta:
    if not sala.jogadores_na_rodada:
        jogo.iniciar_rodada(sala, forcar_nova_categoria=sala.categoria_rodada_atual is None)

    jogador_vez = jogo.obter_jogador_da_vez(sala)
    categoria_id = sala.categoria_rodada_atual
    nivel_id = sala.configuracao.nivel
    categoria_nome = CATEGORIAS.get(categoria_id, str(categoria_id))
    nivel_nome = NIVEIS.get(nivel_id, str(nivel_id))

    try:
        gerada = gerar_pergunta(
            categoria_nome=categoria_nome,
            nivel_nome=nivel_nome,
            historico_perguntas=sala.historico_perguntas,
            historico_enunciados=list(sala.historico_perguntas),
        )
    except AppException as exc:
        if exc.code == CodigoErro.IA_INDISPONIVEL:
            _marcar_encerrada_erro(sala, exc.message)
        raise

    sala.historico_perguntas.add(gerada.hash_normalizado)
    agora = _agora()
    pergunta = Pergunta(
        id=uuid4(),
        jogador_id=jogador_vez.id,
        categoria_id=categoria_id,
        nivel_id=nivel_id,
        enunciado=gerada.enunciado,
        alternativas=[Alternativa(id=a["id"], texto=a["texto"]) for a in gerada.alternativas],
        correta_id=gerada.correta_id,
        expira_em=agora + timedelta(seconds=sala.configuracao.tempo_limite_segundos),
    )
    sala.pergunta_aberta = pergunta
    sala.estado = EstadoSala.AGUARDANDO_RESPOSTA
    sala.atualizada_em = agora
    logger.info(
        "pergunta_gerada sala_id=%s pergunta_id=%s jogador_id=%s rodada=%s",
        sala.id,
        pergunta.id,
        pergunta.jogador_id,
        sala.rodada_atual,
    )
    return pergunta


def obter_pergunta(sala_id: UUID) -> PerguntaResponse:
    with _sala_com_lock(sala_id) as sala:
        _garantir_sala_ativa(sala)
        _resolver_timeout_se_expirado(sala)
        _garantir_sala_ativa(sala)

        pergunta = sala.pergunta_aberta
        if pergunta and not pergunta.respondida:
            return _pergunta_response(sala, pergunta)

        if sala.estado in {EstadoSala.AGUARDANDO_PERGUNTA, EstadoSala.RODADA_FECHADA}:
            if not sala.jogadores_na_rodada or sala.categoria_rodada_atual is None:
                jogo.iniciar_rodada(sala, forcar_nova_categoria=sala.categoria_rodada_atual is None)
            pergunta = _gerar_pergunta_aberta(sala)
            return _pergunta_response(sala, pergunta)

        raise AppException(409, CodigoErro.ESTADO_INVALIDO, "Não é possível gerar pergunta no estado atual da sala.")


def _pergunta_response(sala: Sala, pergunta: Pergunta) -> PerguntaResponse:
    return PerguntaResponse(
        pergunta_id=pergunta.id,
        sala_id=sala.id,
        jogador_id=pergunta.jogador_id,
        rodada_atual=sala.rodada_atual,
        fase=sala.fase,
        categoria_id=pergunta.categoria_id,
        nivel_id=pergunta.nivel_id,
        enunciado=pergunta.enunciado,
        alternativas=[AlternativaResponse(id=a.id, texto=a.texto) for a in pergunta.alternativas],
        expira_em=pergunta.expira_em,
    )


def _responder_response(sala: Sala, pergunta: Pergunta) -> ResponderResponse:
    jogador = jogo.jogador_por_id(sala, pergunta.jogador_id)
    return ResponderResponse(
        sala_id=sala.id,
        pergunta_id=pergunta.id,
        jogador_id=pergunta.jogador_id,
        acertou=bool(pergunta.acertou),
        timeout=bool(pergunta.timeout),
        pontuacao_jogador=jogador.pontuacao,
        rodada_fechada=bool(pergunta.rodada_fechada),
        estado_sala=sala.estado,
        fase=sala.fase,
        alternativa_correta_id=pergunta.correta_id,
        vencedor_id=sala.vencedor_id,
    )


def _log_pos_resposta(sala: Sala, pergunta: Pergunta) -> None:
    if pergunta.rodada_fechada:
        logger.info(
            "rodada_fechada sala_id=%s rodada=%s estado=%s fase=%s",
            sala.id,
            sala.rodada_atual,
            sala.estado.value,
            sala.fase.value,
        )
    if sala.estado == EstadoSala.FINALIZADA:
        logger.info("sala_finalizada sala_id=%s vencedor_id=%s", sala.id, sala.vencedor_id)


def responder(sala_id: UUID, payload: ResponderRequest) -> ResponderResponse:
    with _sala_com_lock(sala_id) as sala:
        pergunta = sala.pergunta_aberta

        # Idempotência: o mesmo reenvio devolve exatamente o resultado original,
        # inclusive depois de a sala ter sido finalizada.
        if pergunta and payload.pergunta_id == pergunta.id and pergunta.respondida:
            return _responder_response(sala, pergunta)

        _garantir_sala_ativa(sala)

        if not pergunta:
            raise AppException(409, CodigoErro.ESTADO_INVALIDO, "Não há pergunta aberta para responder.")

        if payload.pergunta_id != pergunta.id:
            raise AppException(409, CodigoErro.ESTADO_INVALIDO, "A pergunta informada não está aberta.")

        if sala.estado != EstadoSala.AGUARDANDO_RESPOSTA:
            raise AppException(409, CodigoErro.ESTADO_INVALIDO, "A sala não está aguardando resposta.")

        agora = _agora()
        expirou = agora > pergunta.expira_em

        # Timeout explícito ou alternativa atrasada.
        if payload.timeout or expirou:
            resultado = jogo.registrar_resposta(sala, pergunta.jogador_id, False)
            pergunta.respondida = True
            pergunta.timeout = True
            pergunta.acertou = False
            pergunta.rodada_fechada = bool(resultado.get("rodada_fechada"))
            _log_pos_resposta(sala, pergunta)

            if expirou and not payload.timeout and payload.alternativa_id:
                raise AppException(
                    409,
                    CodigoErro.TEMPO_ESGOTADO,
                    "Tempo esgotado. A alternativa não foi aceita.",
                    data={
                        "rodada_fechada": pergunta.rodada_fechada,
                        "estado_sala": sala.estado.value,
                        "alternativa_correta_id": pergunta.correta_id,
                    },
                )

            return _responder_response(sala, pergunta)

        # Resposta normal.
        alternativa_id = (payload.alternativa_id or "").strip().upper()
        ids_validos = {a.id.upper() for a in pergunta.alternativas}
        if not alternativa_id or alternativa_id not in ids_validos:
            raise AppException(400, CodigoErro.ALTERNATIVA_INVALIDA, "Alternativa inválida.")

        acertou = alternativa_id == pergunta.correta_id.upper()
        resultado = jogo.registrar_resposta(sala, pergunta.jogador_id, acertou)
        pergunta.respondida = True
        pergunta.timeout = False
        pergunta.acertou = acertou
        pergunta.rodada_fechada = bool(resultado.get("rodada_fechada"))
        _log_pos_resposta(sala, pergunta)

        logger.info(
            "resposta_registrada sala_id=%s pergunta_id=%s jogador_id=%s acertou=%s rodada_fechada=%s",
            sala.id,
            pergunta.id,
            pergunta.jogador_id,
            acertou,
            pergunta.rodada_fechada,
        )
        return _responder_response(sala, pergunta)


def obter_rodada(sala_id: UUID) -> RodadaResponse:
    with _sala_com_lock(sala_id) as sala:
        # Fallback documentado: se a pergunta expirou e ninguém consultou, resolve aqui.
        if sala.estado == EstadoSala.AGUARDANDO_RESPOSTA:
            _resolver_timeout_se_expirado(sala)

        return RodadaResponse(
            sala_id=sala.id,
            rodada_atual=sala.rodada_atual,
            estado_sala=sala.estado,
            fase=sala.fase,
            resultado=sala.ultimo_resultado_rodada,
            ultimo_evento=sala.ultimo_evento,
        )
