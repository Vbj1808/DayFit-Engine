from pathlib import Path


def test_harness_files_exist():
    root = Path(__file__).resolve().parents[1]
    for filename in ("AGENTS.md", "feature_list.json", "codex-progress.md", "init.sh"):
        assert (root / filename).is_file()
