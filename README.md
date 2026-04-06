# TSLA News Agent

This folder now contains a standalone Python agent you can edit locally and optionally run in Docker.

## Project layout

- `.github/agents/tsla-news.agent.md`: VS Code custom agent definition
- `mind/`: editable personality, heartbeat, short-term memory, and long-term memory files
- `src/tsla_agent/`: Python source code for the standalone agent
- `docker-compose.yml`: Docker deployment for Ollama plus the Python agent
- `Dockerfile`: Image for the Python agent service
- `.env.example`: Environment variables for local and container runs

## What the Python agent does

- Fetches recent TSLA and Tesla headlines from Google News RSS searches
- Deduplicates stories and tracks what was already sent
- Uses a local LLM backend (Ollama or LM Studio) to summarize the news
- Sends Telegram updates when bot credentials are configured
- Can answer ad hoc questions using the same Ollama model
- Stores personality, heartbeat, short-term memory, and long-term memory in Markdown files
- Appends conversations to Markdown logs and reuses recent context in future answers

## Markdown mind

The agent has an editable local mind in `mind/`:

- `mind/personality.md`: persona, tone, behavior, and identity
- `mind/short-term-memory.md`: rolling recent exchanges and active context
- `mind/long-term-memory.md`: durable remembered facts about goals and preferences
- `mind/heartbeat.md`: current state, last action, and focus

Conversation logs are written to `data/conversations/YYYY-MM-DD.md`.

You can edit any of the `mind/*.md` files manually. Future agent responses will read them.

## Local setup

Install dependencies:

```sh
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Create a `.env` file from `.env.example` and fill in your Telegram bot values when you are ready to send messages.

For Telegram delivery:
- `TELEGRAM_BOT_TOKEN` is the bot's secret token from BotFather.
- `TELEGRAM_CHAT_ID` can be left blank if you first open the bot in Telegram and send `/start`; the agent will try to auto-discover the most recent chat.

If you want to use **LM Studio** instead of Ollama, point the agent at LM Studio's OpenAI-compatible local server:

```sh
LLM_PROVIDER=lmstudio
LLM_BASE_URL=http://127.0.0.1:1234/v1
LLM_MODEL=openai/gpt-oss-20b

# Optional fallback to native Ollama if LM Studio fails
BACKUP_LLM_PROVIDER=ollama
BACKUP_LLM_BASE_URL=http://localhost:11434
BACKUP_LLM_MODEL=gpt-oss:20b
```

Use the exact model ID reported by `http://127.0.0.1:1234/v1/models`.

## Local usage

Recommended: use the wrapper script so the project always runs with the correct `.venv` interpreter even if your shell is still on conda `base`.

```sh
./agent.sh init-mind
./agent.sh memory-status
./agent.sh ask "Why is TSLA volatile today?"
./agent.sh run-once
./agent.sh watch
./agent.sh send-telegram
```

Direct Python usage also works, but only if you use the project interpreter explicitly.

```sh
PYTHONPATH=src ./.venv/bin/python -m tsla_agent.cli ask "Why is TSLA volatile today?"
```

Initialize or refresh the mind files:

```sh
./agent.sh init-mind
```

Inspect the current memory snapshot:

```sh
./agent.sh memory-status
```

Run one TSLA news check:

```sh
./agent.sh run-once
```

Run the hourly watcher:

```sh
./agent.sh watch
```

Force-send today's TSLA update to Telegram right now:

```sh
./agent.sh send-telegram
```

Ask the local Ollama model a question:

```sh
./agent.sh ask "Why is TSLA volatile today?"
```

Each `ask` call appends the exchange to the conversation log and updates the Markdown memory files.

## LLM telemetry for MacBook vs Jetson

The agent can log one JSON record per LLM call to help you decide whether an 8 GB Jetson Orin Nano can handle your chosen model.

Telemetry is enabled by default through:

```sh
LLM_TELEMETRY_ENABLED=1
LLM_TELEMETRY_PATH=data/telemetry/llm_requests.jsonl
LLM_TELEMETRY_LOG_PROMPTS=0
```

Useful commands:

```sh
./agent.sh ask "Why is TSLA moving today?"
./agent.sh run-once
./agent.sh telemetry-report
```

The telemetry log captures:
- request type (`ask` vs `summarize_news`)
- provider and model actually used
- whether fallback was triggered
- latency per request
- approximate prompt and response token sizes
- process RSS and system available memory
- Ollama token counts and token/sec when available
- recent errors such as timeouts or context overflows

For an 8 GB Jetson Orin Nano, start with a smaller local Ollama model such as `qwen3.5:2b-q8_0` or a compact 4B model, then compare `Max process RSS`, `Minimum system available memory`, and `Average latency` in `./agent.sh telemetry-report`.

## Docker usage

Start both services:

```sh
docker compose up -d --build
```

The services are:

- `ollama`: local Ollama API on port `11434`
- `tsla-agent`: the Python watcher that polls hourly and sends Telegram messages when configured

If you want the containerized Python agent to use **LM Studio running on your Mac**, set:

```sh
LLM_PROVIDER=lmstudio
LLM_BASE_URL=http://host.docker.internal:1234/v1
LLM_MODEL=openai/gpt-oss-20b
```

On macOS, `host.docker.internal` lets the container reach services running on the host.

If you want the Dockerized Ollama service to run `gpt-oss:20b`, Docker Desktop needs enough memory assigned to its Linux VM. On this machine, the model load failed with roughly 8.6 GB available to Docker, while the model needed about 13.1 GB.

Practical options:

- Increase Docker Desktop memory to at least 16 GB and keep `OLLAMA_BASE_URL=http://ollama:11434`
- Run the Python agent locally against native Ollama for better macOS performance
- Run only the Python app in Docker and point it at a host Ollama instance with `OLLAMA_BASE_URL=http://host.docker.internal:11434`

View logs:

```sh
docker compose logs -f tsla-agent
```

Run a one-off command inside the agent container:

```sh
docker compose run --rm tsla-agent python -m tsla_agent.cli run-once
```

## Important macOS note

Native Ollama is usually faster on macOS than Dockerized Ollama. Keep the Docker setup if you want a clean service boundary and container deployment option.

## State storage

The agent stores sent story IDs in `data/state.json` so hourly runs do not keep repeating the same headlines.
Conversation memory lives in `data/conversations/` and the editable agent mind lives in `mind/`.
