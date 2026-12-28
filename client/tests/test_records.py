"""The per-character JSON records: read, written, removed."""

import pytest

from client.game import records


def test_a_record_is_read_back_and_its_directory_made(tmp_path):
    path = tmp_path / "training" / "lanival.task.json"
    records.write(path, {"kind": "delivery"}, indent=1)
    assert records.read(path) == {"kind": "delivery"}


def test_a_missing_record_reads_as_none(tmp_path):
    assert records.read(tmp_path / "none.json") is None


@pytest.mark.parametrize("text", ["", "{torn", "[1, 2]", "3"])
def test_a_torn_record_or_one_that_is_no_dict_reads_as_none(tmp_path, text):
    path = tmp_path / "lanival.json"
    path.write_text(text, encoding="utf-8")
    assert records.read(path) is None


def test_removing_a_record_twice_is_fine(tmp_path):
    path = tmp_path / "lanival.json"
    records.write(path, {})
    records.remove(path)
    records.remove(path)
    assert not path.exists()
