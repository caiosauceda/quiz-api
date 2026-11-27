import { api } from "./api.js";
import { resetState, state } from "./state.js";
import { iniciarTimer, pararTimer } from "./timer.js";
import {
  getFormValues,
  getJogadoresInputsValues,
  marcarAlternativasEstado,
  mostrarFeedback,
  renderCategorias,
  renderFinal,
  renderJogadoresInputs,
  renderNiveis,
  renderPergunta,
  renderRodada,
  setLoading,
  setStatus,
  showView,
  atualizarTimer,
} from "./ui.js";

const formCriarSala = document.getElementById("form-criar-sala");
const btnAddJogador = document.getElementById("btn-add-jogador");
const jogadoresLista = document.getElementById("jogadores-lista");
const btnContinuarJogo = document.getElementById("btn-continuar-jogo");
const btnContinuarRodada = document.getElementById("btn-continuar-rodada");
const btnNovaPartida = document.getElementById("btn-nova-partida");
const btnFecharSala = document.getElementById("btn-fechar-sala");
const alternativasEl = document.getElementById("alternativas");

function erroAmigavel(err) {
  return err?.message || "Ocorreu um erro inesperado.";
}

async function carregarOpcoes() {
  try {
    setLoading(true, "Carregando opções...");
    const [categorias, niveis] = await Promise.all([api.getCategorias(), api.getNiveis()]);
    renderCategorias(categorias);
    renderNiveis(niveis);
    renderJogadoresInputs(["", ""]);
    setStatus("");
  } catch (err) {
    setStatus(erroAmigavel(err), "error");
  } finally {
    setLoading(false);
  }
}

async function atualizarSala() {
  if (!state.salaId) return null;
  const sala = await api.getSala(state.salaId);
  state.sala = sala;
  return sala;
}

async function irParaPergunta() {
  try {
    setLoading(true, "Carregando pergunta...");
    state.resposta = null;
    state.enviandoResposta = false;

    const pergunta = await api.getPergunta(state.salaId);
    const sala = await api.getSala(state.salaId);
    state.pergunta = pergunta;
    state.sala = sala;

    showView("jogo");
    renderPergunta(sala, pergunta);
    setStatus("");

    iniciarTimer(
      pergunta.expira_em,
      (segundos) => atualizarTimer(segundos),
      () => enviarTimeoutAutomatico(),
    );
  } catch (err) {
    setStatus(erroAmigavel(err), "error");
    // Se sala encerrou/finalizou, tenta mostrar estado final
    try {
      const sala = await atualizarSala();
      if (sala && ["FINALIZADA", "ENCERRADA_ERRO"].includes(sala.estado)) {
        showView("final");
        renderFinal(sala);
      }
    } catch (_) {}
  } finally {
    setLoading(false);
  }
}

async function enviarResposta(alternativaId) {
  if (state.enviandoResposta || state.resposta || !state.pergunta) return;
  state.enviandoResposta = true;
  pararTimer();
  marcarAlternativasEstado({ selecionadaId: alternativaId, desabilitar: true });
  setStatus("Enviando resposta...");

  try {
    const resp = await api.responder(state.salaId, {
      pergunta_id: state.pergunta.pergunta_id,
      alternativa_id: alternativaId,
    });
    state.resposta = resp;
    marcarAlternativasEstado({
      selecionadaId: alternativaId,
      corretaId: resp.alternativa_correta_id,
      desabilitar: true,
    });
    mostrarFeedback({ acertou: resp.acertou, timeout: resp.timeout });
    setStatus("");

    // A resposta já foi registrada; uma falha ao atualizar a sala não pode
    // esconder o feedback nem travar o botão "Continuar".
    try {
      state.sala = await api.getSala(state.salaId);
    } catch (_) {
      // continuarAposFeedback tenta atualizar novamente.
    }
  } catch (err) {
    if (err.code === "TEMPO_ESGOTADO") {
      // A API registrou o timeout; usa os dados do erro para saber se a rodada fechou.
      state.resposta = {
        timeout: true,
        acertou: false,
        rodada_fechada: Boolean(err.data?.rodada_fechada),
      };
      try {
        state.sala = await api.getSala(state.salaId);
      } catch (_) {}
      marcarAlternativasEstado({
        selecionadaId: alternativaId,
        corretaId: err.data?.alternativa_correta_id || null,
        desabilitar: true,
      });
      mostrarFeedback({ acertou: false, timeout: true });
      setStatus("Tempo esgotado. A resposta não foi aceita.", "error");
    } else {
      setStatus(erroAmigavel(err), "error");
      // Sala mudou por outra aba/erro de estado: ressincroniza com o servidor.
      if (["ESTADO_INVALIDO", "SALA_NAO_ENCONTRADA"].includes(err.code)) {
        state.enviandoResposta = false;
        await irParaPergunta();
        return;
      }
      // Permite tentar novamente e retoma o timer se a pergunta ainda estiver aberta.
      state.enviandoResposta = false;
      marcarAlternativasEstado({ desabilitar: false });
      if (state.pergunta) {
        iniciarTimer(
          state.pergunta.expira_em,
          (segundos) => atualizarTimer(segundos),
          () => enviarTimeoutAutomatico(),
        );
      }
      return;
    }
  } finally {
    state.enviandoResposta = false;
  }
}

async function enviarTimeoutAutomatico() {
  if (state.enviandoResposta || state.resposta || !state.pergunta) return;
  state.enviandoResposta = true;
  marcarAlternativasEstado({ desabilitar: true });
  setStatus("Tempo esgotado. Registrando...");

  let ultimoErro = null;
  // O timeout é idempotente no servidor; uma retentativa cobre falhas de rede.
  for (let tentativa = 0; tentativa < 2; tentativa += 1) {
    try {
      const resp = await api.responder(state.salaId, {
        pergunta_id: state.pergunta.pergunta_id,
        timeout: true,
      });
      state.resposta = resp;
      marcarAlternativasEstado({
        selecionadaId: null,
        corretaId: resp.alternativa_correta_id,
        desabilitar: true,
      });
      mostrarFeedback({ acertou: false, timeout: true });
      setStatus("");
      try {
        state.sala = await api.getSala(state.salaId);
      } catch (_) {}
      state.enviandoResposta = false;
      return;
    } catch (err) {
      ultimoErro = err;
    }
  }

  setStatus(erroAmigavel(ultimoErro), "error");
  state.enviandoResposta = false;
  if (["ESTADO_INVALIDO", "SALA_NAO_ENCONTRADA"].includes(ultimoErro?.code)) {
    await irParaPergunta();
    return;
  }
  // Se a rede falhou, reabilita as alternativas: um clique fará o servidor
  // registrar o timeout e devolver o feedback adequado.
  marcarAlternativasEstado({ desabilitar: false });
}

async function continuarAposFeedback() {
  if (state.loading || !state.resposta) return;
  try {
    setLoading(true, "Atualizando partida...");
    const sala = await atualizarSala();

    if (["FINALIZADA", "ENCERRADA_ERRO"].includes(sala.estado)) {
      showView("final");
      renderFinal(sala);
      setStatus("");
      return;
    }

    if (state.resposta.rodada_fechada) {
      const rodada = await api.getRodada(state.salaId);
      state.resultadoRodada = rodada;
      showView("rodada");
      renderRodada(sala, rodada);
      setStatus("");
      return;
    }

    await irParaPergunta();
  } catch (err) {
    setStatus(erroAmigavel(err), "error");
  } finally {
    setLoading(false);
  }
}

async function continuarAposRodada() {
  if (state.loading) return;
  try {
    setLoading(true, "Carregando...");
    const sala = await atualizarSala();
    if (["FINALIZADA", "ENCERRADA_ERRO"].includes(sala.estado)) {
      showView("final");
      renderFinal(sala);
      setStatus("");
      return;
    }
    await irParaPergunta();
  } catch (err) {
    setStatus(erroAmigavel(err), "error");
  } finally {
    setLoading(false);
  }
}

function novaPartida() {
  pararTimer();
  resetState();
  renderJogadoresInputs(["", ""]);
  showView("config");
  setStatus("");
}

async function fecharSala() {
  if (!state.salaId) return novaPartida();
  try {
    setLoading(true, "Fechando sala...");
    await api.fecharSala(state.salaId);
  } catch (err) {
    // se já foi removida por TTL, apenas volta
    if (err.code !== "SALA_NAO_ENCONTRADA") {
      setStatus(erroAmigavel(err), "error");
      setLoading(false);
      return;
    }
  } finally {
    setLoading(false);
  }
  novaPartida();
}

formCriarSala.addEventListener("submit", async (e) => {
  e.preventDefault();
  if (state.loading) return;

  const payload = getFormValues();

  // validação básica no cliente (API também valida)
  if (payload.jogadores.length < 2) return setStatus("Informe pelo menos 2 jogadores.", "error");
  if (payload.jogadores.length > 10) return setStatus("Máximo de 10 jogadores.", "error");
  if (payload.categorias.length < 1) return setStatus("Selecione pelo menos uma categoria.", "error");
  const nomes = payload.jogadores.map((j) => j.nome);
  if (nomes.some((n) => n.length < 2)) return setStatus("Cada nome deve ter pelo menos 2 caracteres.", "error");
  if (nomes.some((n) => n.length > 15)) return setStatus("Cada nome deve ter no máximo 15 caracteres.", "error");
  const nomesNormalizados = nomes.map((n) => n.toLowerCase());
  if (new Set(nomesNormalizados).size !== nomesNormalizados.length) {
    return setStatus("Nomes de jogadores não podem ser duplicados.", "error");
  }

  try {
    setLoading(true, "Criando sala...");
    const sala = await api.criarSala(payload);
    state.salaId = sala.id;
    state.sala = sala;
    setStatus("");
    await irParaPergunta();
  } catch (err) {
    setStatus(erroAmigavel(err), "error");
  } finally {
    setLoading(false);
  }
});

btnAddJogador.addEventListener("click", () => {
  const valores = getJogadoresInputsValues();
  if (valores.length >= 10) return setStatus("Máximo de 10 jogadores.", "error");
  valores.push("");
  renderJogadoresInputs(valores);
});

jogadoresLista.addEventListener("click", (e) => {
  const btn = e.target.closest(".btn-remove-jogador");
  if (!btn) return;
  const valores = getJogadoresInputsValues();
  if (valores.length <= 2) return setStatus("A sala precisa de pelo menos 2 jogadores.", "error");
  const idx = Number(btn.dataset.index);
  valores.splice(idx, 1);
  renderJogadoresInputs(valores);
});

alternativasEl.addEventListener("click", (e) => {
  const btn = e.target.closest(".alt-btn");
  if (!btn || btn.disabled || state.enviandoResposta || state.resposta) return;
  enviarResposta(btn.dataset.altId);
});

btnContinuarJogo.addEventListener("click", continuarAposFeedback);
btnContinuarRodada.addEventListener("click", continuarAposRodada);
btnNovaPartida.addEventListener("click", novaPartida);
btnFecharSala.addEventListener("click", fecharSala);

carregarOpcoes();
