from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]


def load_vectors() -> list[dict]:
    return yaml.safe_load((REPO_ROOT / "test-vectors.yml").read_text(encoding="utf-8"))
