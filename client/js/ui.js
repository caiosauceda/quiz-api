import { state } from "./state.js";

const views = {
  config: document.getElementById("view-config"),
  jogo: document.getElementById("view-jogo"),
  rodada: document.getElementById("view-rodada"),
  final: document.getElementById("view-final"),
};

const modalLoading = document.getElementById("modal-loading");
const modalLoadingTitle = document.getElementById("modal-loading-title");
const modalLoadingText = document.getElementById("modal-loading-text");

const els = {
  statusGlobal: document.getElementById("status-global"),
  categoriasLista: document.getElementById("categorias-lista"),
  nivel: document.getElementById("nivel"),
  jogadoresLista: document.getElementById("jogadores-lista"),
  jogoRodada: document.getElementById("jogo-rodada"),
  jogoTitulo: document.getElementById("jogo-titulo"),
  jogoMeta: document.getElementById("jogo-meta"),
  timerValor: document.getElementById("timer-valor"),
  timerBox: document.querySelector(".timer-box"),
  jogadorDaVez: document.getElementById("jogador-da-vez"),
  jogoFase: document.getElementById("jogo-fase"),
  placarResumido: document.getElementById("placar-resumido"),
  perguntaEnunciado: document.getElementById("pergunta-enunciado"),
  alternativas: document.getElementById("alternativas"),
  feedbackResposta: document.getElementById("feedback-resposta"),
  btnContinuarJogo: document.getElementById("btn-continuar-jogo"),
  rodadaEyebrow: document.getElementById("rodada-eyebrow"),
  rodadaTitulo: document.getElementById("rodada-titulo"),
  rodadaDescricao: document.getElementById("rodada-descricao"),
  rodadaPlacar: document.getElementById("rodada-placar"),
  finalEyebrow: document.getElementById("final-eyebrow"),
  finalTitulo: document.getElementById("final-titulo"),
  finalDescricao: document.getElementById("final-descricao"),
  finalPlacar: document.getElementById("final-placar"),
  btnFecharSala: document.getElementById("btn-fechar-sala"),
};

function escapeHtml(str) {
  return String(str)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

const categoriasPorId = new Map();
const niveisPorId = new Map();

function nomeCategoria(id) {
  return categoriasPorId.get(id) || `Categoria ${id}`;
}

function nomeNivel(id) {
  return niveisPorId.get(id) || `Nível ${id}`;
}

export function showView(name) {
  state.view = name;
  Object.entries(views).forEach(([key, el]) => {
    el.classList.toggle("hidden", key !== name);
  });
}

export function setStatus(message = "", type = "") {
  els.statusGlobal.textContent = message;
  els.statusGlobal.className = `status-global ${type}`.trim();
}

export function renderCategorias(categorias) {
  categoriasPorId.clear();
  categorias.forEach((c) => categoriasPorId.set(c.id, c.nome));
  els.categoriasLista.innerHTML = categorias.map((c) => `
    <label class="checkbox-item">
      <input type="checkbox" name="categorias" value="${c.id}">
      <span>${escapeHtml(c.nome)}</span>
    </label>
  `).join("");
}

export function renderNiveis(niveis) {
  niveisPorId.clear();
  niveis.forEach((n) => niveisPorId.set(n.id, n.nome));
  els.nivel.innerHTML = niveis.map((n) => `<option value="${n.id}">${escapeHtml(n.nome)}</option>`).join("");
}

export function renderJogadoresInputs(valores = ["", ""]) {
  els.jogadoresLista.innerHTML = valores.map((valor, idx) => `
    <div class="player-row">
      <input type="text" name="jogador" minlength="2" maxlength="15" placeholder="Jogador ${idx + 1}" value="${escapeHtml(valor)}" required>
      <button type="button" class="btn btn-secondary btn-small btn-remove-jogador" data-index="${idx}">Remover</button>
    </div>
  `).join("");
}

export function getFormValues() {
  const categorias = Array.from(document.querySelectorAll('input[name="categorias"]:checked'))
    .map((i) => Number(i.value));

  return {
    nivel: Number(els.nivel.value),
    pontuacao_alvo: Number(document.getElementById("pontuacao-alvo").value),
    tempo_limite_segundos: Number(document.getElementById("tempo-limite").value),
    categorias,
    jogadores: Array.from(document.querySelectorAll('input[name="jogador"]')).map((i) => ({ nome: i.value.trim() })),
  };
}

export function getJogadoresInputsValues() {
  return Array.from(document.querySelectorAll('input[name="jogador"]')).map((i) => i.value);
}

function nomeJogadorPorId(sala, jogadorId) {
  return sala?.jogadores?.find((j) => j.id === jogadorId)?.nome || "Jogador";
}

export function renderPlacarResumido(sala) {
  const vez = sala?.jogador_da_vez_id;
  els.placarResumido.innerHTML = (sala?.jogadores || []).map((j) => `
    <div class="placar-item ${j.id === vez ? "active" : ""} ${!j.ativo ? "eliminado" : ""}">
      <span class="placar-label">${escapeHtml(j.nome)} ${!j.ativo ? "(eliminado)" : ""}</span>
      <strong>${j.pontuacao} pts</strong>
    </div>
  `).join("");
}

export function renderPergunta(sala, pergunta) {
  els.jogoRodada.textContent = `Rodada ${pergunta.rodada_atual}`;
  els.jogoTitulo.textContent = "Pergunta";
  els.jogoMeta.textContent = `${nomeCategoria(pergunta.categoria_id)} • ${nomeNivel(pergunta.nivel_id)}`;
  els.jogadorDaVez.textContent = nomeJogadorPorId(sala, pergunta.jogador_id);
  els.jogoFase.textContent = pergunta.fase === "MATA_MATA" ? "Mata-mata" : "Normal";
  els.perguntaEnunciado.textContent = pergunta.enunciado;
  els.feedbackResposta.className = "feedback hidden";
  els.feedbackResposta.textContent = "";
  els.btnContinuarJogo.classList.add("hidden");

  els.alternativas.innerHTML = pergunta.alternativas.map((alt) => `
    <button type="button" class="alt-btn" data-alt-id="${escapeHtml(alt.id)}">
      <strong>${escapeHtml(alt.id)}.</strong> ${escapeHtml(alt.texto)}
    </button>
  `).join("");

  renderPlacarResumido(sala);
}

export function atualizarTimer(segundos) {
  els.timerValor.textContent = `${segundos}s`;
  els.timerBox.classList.toggle("timer-danger", segundos <= 5);
}

export function marcarAlternativasEstado({ selecionadaId = null, corretaId = null, desabilitar = false } = {}) {
  els.alternativas.querySelectorAll(".alt-btn").forEach((btn) => {
    const altId = btn.dataset.altId;
    btn.disabled = desabilitar;
    btn.classList.toggle("selected", selecionadaId && altId === selecionadaId);
    btn.classList.toggle("correct", corretaId && altId === corretaId);
    btn.classList.toggle("wrong", selecionadaId && altId === selecionadaId && corretaId && selecionadaId !== corretaId);
  });
}

export function mostrarFeedback({ acertou, timeout }) {
  let texto = "Resposta registrada.";
  let classe = "info";
  if (timeout) {
    texto = "Tempo esgotado!";
    classe = "error";
  } else if (acertou) {
    texto = "Acertou!";
    classe = "success";
  } else {
    texto = "Errou!";
    classe = "error";
  }
  els.feedbackResposta.textContent = texto;
  els.feedbackResposta.className = `feedback ${classe}`;
  els.btnContinuarJogo.classList.remove("hidden");
}

export function renderRodada(sala, rodada) {
  const resultado = rodada?.resultado || {};
  const emMataMata = ["MATA_MATA", "MATA_MATA_CONTINUA"].includes(resultado.tipo);
  // O resultado carrega a rodada a que pertence; a sala pode já estar na seguinte.
  const rodadaDoResultado = resultado.rodada_atual ?? rodada?.rodada_atual ?? sala?.rodada_atual ?? "-";
  els.rodadaEyebrow.textContent = `Rodada ${rodadaDoResultado}`;
  els.rodadaTitulo.textContent = emMataMata ? "Mata-mata" : "Resultado da rodada";

  if (resultado.tipo === "PROXIMA_RODADA") {
    els.rodadaDescricao.textContent = "Ninguém atingiu a pontuação alvo. A partida segue para a próxima rodada.";
  } else if (resultado.tipo === "MATA_MATA" && resultado.motivo === "EMPATE_TOPO") {
    els.rodadaDescricao.textContent = "Houve empate no topo. Os jogadores empatados seguem para o mata-mata.";
  } else if (resultado.tipo === "MATA_MATA_CONTINUA" && resultado.motivo === "TODOS_ACERTARAM") {
    els.rodadaDescricao.textContent = "Todos acertaram. Ninguém foi eliminado e o mata-mata continua.";
  } else if (resultado.tipo === "MATA_MATA_CONTINUA" && resultado.motivo === "TODOS_ERRARAM") {
    els.rodadaDescricao.textContent = "Todos erraram. Ninguém foi eliminado e o mata-mata continua.";
  } else if (resultado.tipo === "MATA_MATA_CONTINUA" && resultado.motivo === "ELIMINACAO") {
    els.rodadaDescricao.textContent = "Quem errou foi eliminado. O mata-mata continua com os jogadores que acertaram.";
  } else if (resultado.tipo === "FINALIZADA") {
    els.rodadaDescricao.textContent = resultado.motivo === "ELIMINACAO"
      ? "A partida foi decidida no mata-mata."
      : "A partida foi finalizada.";
  } else if (resultado.tipo === "ENCERRADA_ERRO") {
    els.rodadaDescricao.textContent = resultado.mensagem || "A sala foi encerrada por erro.";
  } else {
    els.rodadaDescricao.textContent = "Confira o placar da rodada.";
  }

  renderRanking(els.rodadaPlacar, sala, resultado.vencedor_id || sala?.vencedor_id, resultado.ranking);
}

export function renderFinal(sala) {
  const resultado = sala?.ultimo_resultado_rodada || {};
  const encerradaErro = sala?.estado === "ENCERRADA_ERRO";
  els.finalEyebrow.textContent = encerradaErro ? "Encerrada por erro" : "Fim de jogo";
  els.finalTitulo.textContent = encerradaErro ? "Partida encerrada" : "Resultado final";

  if (encerradaErro) {
    els.finalDescricao.textContent = sala?.motivo_encerramento || resultado.mensagem || "A sala foi encerrada por erro.";
  } else {
    const vencedor = sala?.jogadores?.find((j) => j.id === sala?.vencedor_id);
    els.finalDescricao.textContent = vencedor ? `Vencedor: ${vencedor.nome}` : "Partida finalizada.";
  }

  renderRanking(els.finalPlacar, sala, sala?.vencedor_id, resultado.ranking);
  els.btnFecharSala.classList.toggle("hidden", !["FINALIZADA", "ENCERRADA_ERRO"].includes(sala?.estado));
}

function jogadoresOrdenados(sala, vencedorId = null) {
  const ordem = new Map((sala?.ordem_jogadores || []).map((id, idx) => [id, idx]));
  return [...(sala?.jogadores || [])].sort((a, b) => {
    const aVencedor = a.id === vencedorId ? 0 : 1;
    const bVencedor = b.id === vencedorId ? 0 : 1;
    if (aVencedor !== bVencedor) return aVencedor - bVencedor;
    if (a.ativo !== b.ativo) return a.ativo ? -1 : 1;
    if (b.pontuacao !== a.pontuacao) return b.pontuacao - a.pontuacao;
    return (ordem.get(a.id) ?? 9999) - (ordem.get(b.id) ?? 9999);
  });
}

function renderRanking(container, sala, vencedorId = null, ranking = null) {
  const jogadores = ranking?.length
    ? ranking.map((item) => ({
      id: item.jogador_id,
      nome: item.nome,
      pontuacao: item.pontuacao,
      ativo: item.ativo,
    }))
    : jogadoresOrdenados(sala, vencedorId);

  container.innerHTML = jogadores.map((j, idx) => `
    <div class="ranking-item ${j.id === vencedorId ? "winner" : ""}">
      <div style="display:flex; gap:12px; align-items:center;">
        <span class="ranking-pos">${idx + 1}º</span>
        <div>
          <div class="ranking-name">${escapeHtml(j.nome)} ${j.id === vencedorId ? "🏆" : ""}</div>
          <div class="ranking-meta">${j.ativo ? "Ativo" : "Eliminado"}</div>
        </div>
      </div>
      <div class="ranking-points">${j.pontuacao} pts</div>
    </div>
  `).join("");
}

export function setLoading(isLoading, message = "") {
  state.loading = isLoading;
  if (isLoading) {
    modalLoadingTitle.textContent = message || "Carregando...";
    modalLoadingText.textContent = "Aguarde um instante, por favor.";
    modalLoading.classList.remove("hidden");
  } else {
    modalLoading.classList.add("hidden");
  }
}
