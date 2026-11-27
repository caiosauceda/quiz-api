const DEFAULT_TIMEOUT_MS = 30000;

function obterBaseUrl() {
  try {
    const params = new URLSearchParams(window.location.search);
    const override = params.get("api") || window.localStorage.getItem("quiz_api_url");
    if (override) return override.replace(/\/+$/, "");
  } catch (_) {
    // localStorage pode estar indisponível; segue com a detecção automática.
  }

  if (window.location.protocol === "file:") return "http://127.0.0.1:8000";
  return `${window.location.protocol}//${window.location.hostname || "127.0.0.1"}:8000`;
}

const API_BASE_URL = obterBaseUrl();

async function request(path, options = {}) {
  const { timeoutMs = DEFAULT_TIMEOUT_MS, headers, ...fetchOptions } = options;
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), timeoutMs);
  const requestHeaders = {
    ...(fetchOptions.body ? { "Content-Type": "application/json" } : {}),
    ...(headers || {}),
  };

  try {
    const response = await fetch(`${API_BASE_URL}${path}`, {
      ...fetchOptions,
      headers: requestHeaders,
      signal: controller.signal,
    });

    if (response.status === 204) return null;

    const data = await response.json().catch(() => null);
    if (!response.ok) {
      const message = data?.message || "Erro inesperado na API.";
      const code = data?.code || "ERRO_HTTP";
      const error = new Error(message);
      error.code = code;
      error.status = response.status;
      error.data = data;
      throw error;
    }
    return data;
  } catch (err) {
    if (err?.name === "AbortError") {
      const error = new Error("A API demorou demais para responder. Tente novamente.");
      error.code = "TIMEOUT_API";
      throw error;
    }
    if (err instanceof TypeError) {
      const error = new Error("Não foi possível conectar à API. Verifique se ela está rodando.");
      error.code = "ERRO_REDE";
      throw error;
    }
    throw err;
  } finally {
    clearTimeout(timeoutId);
  }
}

export const api = {
  getCategorias: () => request("/categorias"),
  getNiveis: () => request("/niveis"),
  criarSala: (payload) => request("/salas", { method: "POST", body: JSON.stringify(payload) }),
  getSala: (id) => request(`/salas/${id}`),
  // A geração da pergunta pode envolver até 5 tentativas na IA.
  getPergunta: (id) => request(`/salas/${id}/pergunta`, { timeoutMs: 120000 }),
  responder: (id, payload) => request(`/salas/${id}/responder`, { method: "POST", body: JSON.stringify(payload) }),
  getRodada: (id) => request(`/salas/${id}/rodada`),
  fecharSala: (id) => request(`/salas/${id}/fechar`, { method: "POST" }),
};
