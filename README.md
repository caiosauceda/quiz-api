# Quiz API

API em **FastAPI** para um jogo de quiz em turnos, jogado por várias pessoas no mesmo aparelho. A API é a fonte da verdade: controla salas, ordem dos jogadores, perguntas, tempo, pontuação, rodadas, mata-mata e integração com o Gemini para gerar perguntas.

> **Status:** v1.0.0 — funcional, com testes automatizados e cliente web estático.

## Visão geral

- **Estado em memória:** sem banco de dados na v1.
- **API HTTP:** sem WebSocket/SSE; o cliente consulta o estado por requisições.
- **Mesmo aparelho:** o cliente web é usado por todos os jogadores, um turno por vez.
- **IA no servidor:** o Gemini gera perguntas; o servidor valida, embaralha alternativas e nunca expõe a resposta correta antes da hora.
- **Camadas separadas:** rotas, schemas, serviços, store e modelos de domínio.

## Arquitetura

```mermaid
flowchart LR
    C[Cliente web<br/>HTML/CSS/JS] -->|HTTP JSON| R[FastAPI<br/>routes]
    R --> S[Serviços<br/>fluxo_jogo / jogo]
    S --> G[Gemini]
    S --> M[Store em memória<br/>salas + locks]
    M --> T[TTL de salas<br/>finalizadas/erro]
```

Fluxo de uma rodada:

```mermaid
sequenceDiagram
    participant C as Cliente
    participant A as API
    participant I as Gemini
    C->>A: GET /salas/{id}/pergunta
    A->>I: gera pergunta (se necessário)
    I-->>A: JSON validado
    A-->>C: pergunta + expira_em
    C->>A: POST /salas/{id}/responder
    A->>A: valida tempo, alternativa e turno
    A-->>C: acertou, alternativa_correta_id, rodada_fechada
    C->>A: GET /salas/{id}/rodada (quando a rodada fecha)
    A-->>C: resultado, ranking, motivo
```

## Funcionalidades

- Criação de sala com 2 a 10 jogadores, nível, categorias, pontuação-alvo e tempo limite.
- Ordem dos jogadores sorteada no início e mantida até o fim.
- Perguntas com 4 alternativas geradas por IA, com validação de formato, tamanho e repetição.
- Controle de turno e de tempo no servidor (o cliente não decide se a resposta vale).
- Idempotência de pergunta e de resposta; reenvios não pontuam duas vezes.
- Rodadas normais, pontuação-alvo, empate no topo e mata-mata com eliminação.
- Ranking consistente: vencedor primeiro, depois jogadores ativos, depois pontuação.
- Resultado da rodada com `tipo` e `motivo` (`EMPATE_TOPO`, `TODOS_ACERTARAM`, `TODOS_ERRARAM`, `ELIMINACAO`, `PONTUACAO_ALVO`).
- Encerramento controlado (`ENCERRADA_ERRO`) quando a IA falha, com motivo visível no cliente.
- TTL para remover salas finalizadas ou encerradas por erro.
- Logs de criação, geração, resposta, timeout, fechamento de rodada, finalização e limpeza.
- Cliente web responsivo, com timer, feedback, placar, tela de rodada e tela final.

## Stack

- **Python** 3.12+
- **FastAPI** / **Starlette** / **Uvicorn**
- **Pydantic** / **pydantic-settings**
- **Google GenAI** (Gemini)
- **pytest** / **httpx** (testes)

## Estrutura do projeto

```text
.
├── app/
│   ├── main.py              # FastAPI, CORS, handlers, lifespan, /health
│   ├── config.py            # Configurações por ambiente
│   ├── constantes.py        # Constantes, enums e limites
│   ├── models/              # Modelos de domínio internos
│   ├── routes/              # Rotas HTTP
│   ├── schemas/             # Contratos públicos da API
│   ├── services/            # Regras de negócio e integração com Gemini
│   └── store/               # Store em memória e locks por sala
├── client/                  # Cliente web estático
├── tests/                   # Testes automatizados
├── .env.example
├── requirements.txt
└── README.md
```

## Como executar

### 1. Criar e ativar o ambiente virtual

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 2. Instalar dependências

```bash
pip install -r requirements.txt
```

### 3. Configurar variáveis de ambiente

```bash
cp .env.example .env
```

Edite o `.env` e preencha `GEMINI_API_KEY` com uma chave válida. **Nunca commite o `.env`.**

### 4. Iniciar a API

```bash
uvicorn app.main:app --reload
```

A API fica disponível em:

- API: `http://127.0.0.1:8000`
- Health check: `http://127.0.0.1:8000/health`
- Swagger UI: `http://127.0.0.1:8000/docs` (quando `APP_DEBUG=true`)
- ReDoc: `http://127.0.0.1:8000/redoc` (quando `APP_DEBUG=true`)

> **Importante:** o estado e os locks são por processo. Rode com **1 worker**. Com `--workers > 1`, cada worker teria salas diferentes.

## Cliente web

O cliente está em `client/` e consome a API. Para rodar:

```bash
cd client
python3 -m http.server 5500
```

Abra `http://127.0.0.1:5500`.

Para acessar pelo celular na mesma rede Wi‑Fi, veja [`client/README.md`](./client/README.md).

Se a API estiver em outro endereço/porta, use o parâmetro `?api=` na URL do cliente:

```text
http://127.0.0.1:5500/?api=http://192.168.0.102:8000
```

O override também pode ser salvo em `localStorage` na chave `quiz_api_url`.

## Variáveis de ambiente

| Variável | Descrição | Obrigatória | Padrão |
|---|---|---:|---|
| `GEMINI_API_KEY` | Chave da API do Gemini | Sim (para gerar perguntas) | vazio |
| `GEMINI_MODEL` | Modelo Gemini usado | Não | `gemini-3.1-flash-lite` |
| `GEMINI_TIMEOUT_SEGUNDOS` | Timeout de cada chamada ao Gemini (5–120) | Não | `20` |
| `APP_ENV` | Ambiente da aplicação | Não | `development` |
| `APP_DEBUG` | Habilita `/docs`, `/redoc` e `/openapi.json` | Não | `true` |
| `LOG_LEVEL` | Nível de log (`DEBUG`, `INFO`, `WARNING`...) | Não | `INFO` |
| `SALA_TTL_MINUTOS` | TTL de salas finalizadas/erro (1–1440) | Não | `10` |
| `CORS_ORIGINS` | Origens permitidas, separadas por vírgula; `*` em dev | Não | `*` |

## Endpoints

| Método | Rota | Descrição |
|---|---|---|
| `GET` | `/health` | Health check |
| `GET` | `/categorias` | Lista fixa de categorias |
| `GET` | `/niveis` | Lista fixa de níveis |
| `POST` | `/salas` | Cria sala (201) |
| `GET` | `/salas/{id}` | Consulta estado completo da sala |
| `POST` | `/salas/{id}/fechar` | Remove sala finalizada/erro (204) |
| `GET` | `/salas/{id}/pergunta` | Retorna/gera a pergunta do jogador da vez |
| `POST` | `/salas/{id}/responder` | Registra alternativa ou timeout |
| `GET` | `/salas/{id}/rodada` | Consulta o resultado da rodada |

### Formato de erro

```json
{
  "code": "VALIDACAO_SALA",
  "message": "Quantidade de jogadores deve ser entre 2 e 10."
}
```

Em `409 TEMPO_ESGOTADO`, o corpo inclui dados extras para o cliente decidir o próximo passo:

```json
{
  "code": "TEMPO_ESGOTADO",
  "message": "Tempo esgotado. A alternativa não foi aceita.",
  "rodada_fechada": true,
  "estado_sala": "AGUARDANDO_PERGUNTA",
  "alternativa_correta_id": "A"
}
```

### Observação sobre `GET /rodada`

`GET /rodada` é predominantemente de leitura, mas tem um **fallback de timeout**: se a pergunta aberta já expirou e ninguém a resolveu, essa chamada registra o timeout e fecha a rodada. O cliente usa esse endpoint justamente para não ficar preso quando o navegador perde o timer.

### Idempotência

- `GET /pergunta` devolve a mesma pergunta enquanto ela estiver aberta.
- `POST /responder` reenvia o mesmo resultado sem pontuar de novo.
- O reenvio da última pergunta continua retornando o resultado original mesmo depois de a sala ser finalizada.

## Exemplos com curl

Criar sala:

```bash
curl -X POST http://127.0.0.1:8000/salas \
  -H "Content-Type: application/json" \
  -d '{
    "jogadores": [{"nome": "Ana"}, {"nome": "Beto"}],
    "nivel": 1,
    "categorias": [1, 3],
    "pontuacao_alvo": 20,
    "tempo_limite_segundos": 30
  }'
```

Buscar pergunta:

```bash
curl http://127.0.0.1:8000/salas/SEU_ID/pergunta
```

Responder:

```bash
curl -X POST http://127.0.0.1:8000/salas/SEU_ID/responder \
  -H "Content-Type: application/json" \
  -d '{"pergunta_id": "ID_DA_PERGUNTA", "alternativa_id": "A"}'
```

Registrar timeout:

```bash
curl -X POST http://127.0.0.1:8000/salas/SEU_ID/responder \
  -H "Content-Type: application/json" \
  -d '{"pergunta_id": "ID_DA_PERGUNTA", "timeout": true}'
```

Consultar rodada:

```bash
curl http://127.0.0.1:8000/salas/SEU_ID/rodada
```

## Regras principais

- **Jogadores:** 2 a 10; nome com 2 a 15 caracteres, sem duplicados na mesma sala.
- **Tempo por resposta:** 10 a 120 segundos.
- **Pontuação-alvo:** 10 a 300, múltiplo de 10.
- **Categorias/níveis:** listas fixas, sem texto livre.
- **Acerto no modo normal:** +10 pontos.
- **Mata-mata:** acerto não soma pontos; quem erra é eliminado. Se todos acertarem ou todos errarem, ninguém é eliminado e a rodada continua.
- **Empate no topo:** jogadores com a maior pontuação vão para o mata-mata.
- **Vitória:** maior pontuação que atinge o alvo ou último sobrevivente do mata-mata.

## Testes

```bash
pytest -q
```

A suíte cobre regras do jogo, fluxo HTTP, idempotência, timeout, mata-mata, ranking, TTL, locks, validações, health e integração com o Gemini (mockada).

## Segurança

- O `.env` é ignorado pelo Git; use `.env.example` como modelo.
- **Nunca** commite chaves. Se uma chave vazar, revogue/rotacione no provedor.
- O CORS padrão é `*` apenas para desenvolvimento. Em produção, defina `CORS_ORIGINS` com as origens reais.
- A API não tem autenticação nem rate limit na v1. Não a exponha publicamente sem proteção (proxy, API key, limite de requisições e limite de salas).
- O `GET /pergunta` chama a IA e consome cota do Gemini; proteja esse endpoint em qualquer deploy público.

## Limitações da v1

- Estado em memória: reiniciar o processo perde as salas.
- Um único worker: locks e store não são compartilhados entre processos.
- Sem retomada de partida após recarregar a página.
- Sem autenticação, rate limit ou cotas por usuário.
- TTL remove apenas salas `FINALIZADA`/`ENCERRADA_ERRO`; salas ativas ficam em memória.
- `GET /rodada` pode resolver timeout (fallback documentado acima).

