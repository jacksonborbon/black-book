from pathlib import Path

import pytest
from make_sample_vault import write_vault

from blackbook.notes import load_vault

SAMPLE = Path(__file__).parent.parent / "sample_vault"


def test_sample_vault_is_clean():
    vault = load_vault(SAMPLE)
    assert len(vault.contacts) == 300
    assert vault.problems == []


def test_script_still_creates_the_same_notes(tmp_path):
    write_vault(tmp_path / "copy")
    fresh = {path.name: path.read_text("utf-8") for path in (tmp_path / "copy").iterdir()}
    saved = {path.name: path.read_text("utf-8") for path in SAMPLE.iterdir()}
    assert fresh == saved


def test_script_never_overwrites_a_folder_with_files_in_it(tmp_path):
    (tmp_path / "My Contact.md").write_text("keep me", encoding="utf-8")
    with pytest.raises(SystemExit, match="not empty"):
        write_vault(tmp_path)
