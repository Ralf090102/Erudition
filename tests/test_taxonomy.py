"""Unit tests for erudition/taxonomy.py — pure functions, no server/config needed."""

import pytest

from erudition.taxonomy import DEFAULT_TAXONOMY, MemoryType, load_taxonomy


def test_load_taxonomy_falls_back_to_default_when_none_given():
    assert load_taxonomy(None) is DEFAULT_TAXONOMY


def test_load_taxonomy_falls_back_to_default_when_empty_dict():
    assert load_taxonomy({}) is DEFAULT_TAXONOMY


def test_default_taxonomy_has_the_four_standard_types():
    assert set(DEFAULT_TAXONOMY) == {"user", "feedback", "project", "reference"}
    for name, memory_type in DEFAULT_TAXONOMY.items():
        assert isinstance(memory_type, MemoryType)
        assert memory_type.name == name
        assert memory_type.description  # non-empty


def test_load_taxonomy_builds_a_custom_schema():
    raw = {"decision": {"description": "A one-off architectural decision."}}
    taxonomy = load_taxonomy(raw)
    assert set(taxonomy) == {"decision"}
    assert taxonomy["decision"].description == "A one-off architectural decision."


def test_load_taxonomy_custom_schema_fully_replaces_default():
    # A vault that defines its own taxonomy loses the default types entirely —
    # this is documented behavior (list every type you want), not a bug.
    raw = {"custom": {"description": "..."}}
    taxonomy = load_taxonomy(raw)
    assert "user" not in taxonomy
    assert "feedback" not in taxonomy


def test_load_taxonomy_rejects_entry_missing_description():
    with pytest.raises(ValueError, match="description"):
        load_taxonomy({"broken": {}})


def test_load_taxonomy_rejects_non_table_entry():
    with pytest.raises(ValueError, match="description"):
        load_taxonomy({"broken": "not a table"})
