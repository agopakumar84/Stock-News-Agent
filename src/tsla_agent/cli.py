from __future__ import annotations

import argparse

from .agent import TSLANewsAgent
from .config import get_settings
from .telemetry import TelemetryLogger


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="TSLA news agent")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("init-mind", help="Create or refresh the markdown personality and memory files")
    subparsers.add_parser("memory-status", help="Print the current markdown-backed memory snapshot")
    subparsers.add_parser("run-once", help="Fetch current news and optionally send Telegram")
    subparsers.add_parser("watch", help="Run the hourly watcher")
    subparsers.add_parser("send-telegram", help="Send today's TSLA news to Telegram now")

    ask_parser = subparsers.add_parser("ask", help="Ask the local Ollama model a question")
    ask_parser.add_argument("question", help="Question to send to the model")

    telemetry_parser = subparsers.add_parser("telemetry-report", help="Show a summary of recent LLM telemetry")
    telemetry_parser.add_argument("--limit", type=int, default=200, help="Maximum number of recent events to include")

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    settings = get_settings()
    agent = TSLANewsAgent(settings)

    if args.command == "init-mind":
        print(agent.init_mind())
        return

    if args.command == "memory-status":
        print(agent.memory_status())
        return

    if args.command == "run-once":
        print(agent.run_once(send_telegram=True))
        return

    if args.command == "watch":
        agent.watch_forever()
        return

    if args.command == "send-telegram":
        print(agent.send_current_telegram_update())
        return

    if args.command == "ask":
        print(agent.ask(args.question))
        return

    if args.command == "telemetry-report":
        logger = TelemetryLogger(
            settings.llm_telemetry_path,
            enabled=True,
            log_prompts=settings.llm_telemetry_log_prompts,
        )
        print(logger.summarize(max_events=max(args.limit, 1)))
        return

    parser.error("Unknown command")


if __name__ == "__main__":
    main()