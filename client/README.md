# Quiz Client (v1)

Cliente web estático (HTML/CSS/JS) para jogar o Quiz API no mesmo aparelho.

## Pré-requisitos

- API rodando localmente (por padrão em `http://127.0.0.1:8000`)
- Navegador moderno

## Como executar (no computador)

1. Em um terminal, suba a API na raiz do projeto:

```bash
source .venv/bin/activate
uvicorn app.main:app --reload
```

> Rode com **1 worker**. O estado das salas é em memória e não é compartilhado entre processos.

2. Em outro terminal, suba o cliente estático:

```bash
cd client
python3 -m http.server 5500
```

3. Abra no navegador:

[http://127.0.0.1:5500](http://127.0.0.1:5500)

## Acessar pelo celular (mesma rede Wi‑Fi)

1. Descubra o IP local do computador:

```bash
hostname -I
```

Exemplo: `192.168.0.102`.

2. Suba a API aceitando conexões da rede:

```bash
source .venv/bin/activate
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

3. Suba o cliente aceitando conexões da rede:

```bash
cd client
python3 -m http.server 5500 --bind 0.0.0.0
```

4. No celular, abra:

```text
http://SEU_IP:5500
```

Exemplo: `http://192.168.0.102:5500`.

> Se não abrir, verifique se o firewall do computador está bloqueando as portas `8000` e `5500`.

## Configuração da API no cliente

Por padrão, o cliente usa o host da página e a porta `8000`:

```js
`${window.location.protocol}//${window.location.hostname || "127.0.0.1"}:8000`
```

Se a API estiver em outro endereço/porta, use o parâmetro `?api=`:

```text
http://127.0.0.1:5500/?api=http://192.168.0.102:8000
```

O override também pode ser salvo no navegador:

```js
localStorage.setItem("quiz_api_url", "http://192.168.0.102:8000");
```

Para remover o override:

```js
localStorage.removeItem("quiz_api_url");
```

Se o cliente e a API estiverem em origens diferentes, configure `CORS_ORIGINS` na API. Exemplo:

```env
CORS_ORIGINS=http://127.0.0.1:5500,http://192.168.0.102:5500
```

## Comportamento do cliente

- Busca categorias e níveis na API.
- Valida os dados da sala antes de enviar (a API também valida).
- Mostra o timer com base em `expira_em` retornado pelo servidor.
- Exibe feedback de acerto/erro/timeout e destaca a alternativa correta.
- Ao final da rodada, mostra placar, motivo e ranking.
- Em caso de falha de rede, permite tentar novamente e retoma o timer quando a pergunta ainda está aberta.
- O `fetch` tem timeout para não deixar a interface presa em “Carregando”.

## Fluxo

1. Configurar sala (jogadores, categorias, nível, alvo, tempo).
2. Responder perguntas no turno de cada jogador.
3. Ver resultado da rodada.
4. Ver resultado final/ranking e fechar a sala.
