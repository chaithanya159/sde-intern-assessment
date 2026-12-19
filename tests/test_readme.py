"""The brief asks for a README of one page at most, and the run command must be the real one."""
from pathlib import Path

README = (Path(__file__).resolve().parent.parent / "README.md").read_text(encoding="utf-8")


def test_readme_fits_on_one_page():
    assert len(README.split()) <= 600
    assert len(README.splitlines()) <= 50


def test_readme_documents_the_one_command_start_and_the_tests():
    assert "python -m app" in README and "pytest" in README and "pip install -r requirements.txt" in README
    assert (Path(__file__).resolve().parent.parent / "app" / "__main__.py").exists()


def test_readme_covers_what_the_brief_asks_for():
    for heading in ("## Run", "## What I found in the data", "## Decisions and assumptions"):
        assert heading in README
