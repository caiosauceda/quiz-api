export const state = {
  view: "config", // config | jogo | rodada | final
  salaId: null,
  sala: null,
  pergunta: null,
  resposta: null, // { acertou, timeout, alternativa_escolhida, alternativa_correta_id, pontuacao_jogador }
  resultadoRodada: null,
  loading: false,
  enviandoResposta: false,
  timerInterval: null,
  tempoRestante: null,
};

export function resetState() {
  state.view = "config";
  state.salaId = null;
  state.sala = null;
  state.pergunta = null;
  state.resposta = null;
  state.resultadoRodada = null;
  state.loading = false;
  state.enviandoResposta = false;
  state.tempoRestante = null;
  if (state.timerInterval) {
    clearInterval(state.timerInterval);
    state.timerInterval = null;
  }
}
