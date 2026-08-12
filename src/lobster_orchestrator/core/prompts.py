from __future__ import annotations

from pathlib import Path


class PromptLibrary:
    def __init__(self, base_dir: Path | None = None) -> None:
        self.base_dir = base_dir or Path(__file__).resolve().parents[1] / "prompts"

    def load(self, prompt_id: str) -> str:
        prompt_path = self.base_dir / f"{prompt_id}.md"
        if not prompt_path.exists():
            raise FileNotFoundError(f"Prompt not found: {prompt_id}")
        return prompt_path.read_text(encoding="utf-8").strip()
