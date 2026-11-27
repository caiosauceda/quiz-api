import { state } from "./state.js";

export function pararTimer() {
  if (state.timerInterval) {
    clearInterval(state.timerInterval);
    state.timerInterval = null;
  }
}

export function iniciarTimer(expiraEmIso, onTick, onExpire) {
  pararTimer();

  const expiraEm = new Date(expiraEmIso).getTime();

  function tick() {
    const agora = Date.now();
    const restanteMs = expiraEm - agora;
    const restanteSeg = Math.max(0, Math.ceil(restanteMs / 1000));
    state.tempoRestante = restanteSeg;
    onTick(restanteSeg);
    if (restanteMs <= 0) {
      pararTimer();
      onExpire();
    }
  }

  tick();
  state.timerInterval = setInterval(tick, 250);
}
