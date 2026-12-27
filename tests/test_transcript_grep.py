"""scripts/transcript_grep.py, through its command line, on the vault of
`access_world`, whose notes give an account two terms: Fitness and Orion.
What it finds in a transcript is in tests/test_access_cli.py."""

import importlib.util
from pathlib import Path

import pytest

from access_world import build

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "transcript_grep.py"


@pytest.fixture
def terms(tmp_path, capsys):
    """Runs the script on the world's vault and gives the terms it looks for."""
    spec = importlib.util.spec_from_file_location("transcript_grep", SCRIPT)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    vault = build(tmp_path).vault

    def told(*args: str) -> list[str]:
        assert script.main(["--terms-only", *args, "--vault", str(vault), "--account", "tundra"]) == 0
        return capsys.readouterr().out.splitlines()

    return told


def test_the_phrases_are_the_vaults_deny_terms_and_those_given(terms, tmp_path):
    assert terms() == ["Exampleco", "Fitness", "Orion"]
    assert terms("--phrase", "wood glue", "--phrase", "ORION", "--phrase", " ") == ["Exampleco", "Fitness", "Orion", "wood glue"]
    manifest = tmp_path / "vault/System/machines.toml"
    manifest.write_text(manifest.read_text(encoding="utf-8").replace('deny_terms = ["Exampleco"]', ""), encoding="utf-8")
    assert terms() == ["Fitness", "Orion"]
