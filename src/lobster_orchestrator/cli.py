import argparse
import json
import sys

from lobster_orchestrator.bootstrap import build_runtime
from lobster_orchestrator.core.logging import get_logger
from lobster_orchestrator.core.models import UserCommand


logger = get_logger(__name__)


def _read_text_interactive() -> str:
    print("请输入龙虾指令: ", end="", flush=True)
    return sys.stdin.readline().strip()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run lobster orchestration from CLI.")
    parser.add_argument("text", nargs="?", help="User command text.")
    parser.add_argument("--requested-by", default="cli-user")
    parser.add_argument("--user-id", default=None)
    parser.add_argument("--channels", nargs="*", default=[])
    parser.add_argument("--no-approval", action="store_true")
    parser.add_argument("--interactive", action="store_true", help="Prompt for the command text.")
    parser.add_argument("--stdin", action="store_true", help="Read command text from stdin.")
    args = parser.parse_args()

    text = args.text
    if args.stdin:
        text = sys.stdin.read().strip()
    elif args.interactive or not text:
        text = _read_text_interactive()
    if not text:
        raise SystemExit("未输入指令，已退出。")

    runtime = build_runtime()
    logger.info(
        "CLI命令开始 user_id=%s requested_by=%s channels=%s interactive=%s stdin=%s no_approval=%s",
        args.user_id or args.requested_by,
        args.requested_by,
        args.channels,
        args.interactive,
        args.stdin,
        args.no_approval,
    )
    result = runtime.handle_command(
        UserCommand(
            text=text,
            user_id=args.user_id or args.requested_by,
            requested_by=args.requested_by,
            channels=args.channels,
            require_approval=not args.no_approval,
        )
    )
    logger.info("CLI命令结束 user_id=%s", args.user_id or args.requested_by)
    print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
