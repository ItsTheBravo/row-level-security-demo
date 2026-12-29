"""The role is made from one template, every copy is the same, and no table is missed."""
import re
import shutil

import pytest

from rls.model import MODEL
from rls.role import OPEN_TABLES, ROLE_FILE, SHARED, role_text, rules_in, unsecured_tables


@pytest.fixture
def model(tmp_path):
    return shutil.copytree(MODEL, tmp_path / "definition")


def test_the_role_file_is_what_the_template_gives():
    assert (MODEL / ROLE_FILE).read_text(encoding="utf-8") == role_text()


def test_every_rule_starts_with_the_same_shared_part():
    rules = rules_in()
    assert list(rules) == ["Reps", "Weekly results", "Comments", "Access list"]
    assert {rule[:len(SHARED)] for rule in rules.values()} == {SHARED}


def test_a_blank_sign_in_is_stopped_where_every_rule_looks_people_up():
    assert re.search(r"VAR MyRows =\s+FILTER \(\s+'Access list',\s+LEN \( Me \) > 0\s+&& ", SHARED)


def test_every_table_is_secured_or_on_the_open_list():
    assert OPEN_TABLES == ["Calendar"]
    assert unsecured_tables() == []


def test_a_new_table_with_no_rule_is_caught(model):
    comments = (model / "tables" / "Comments.tmdl").read_text(encoding="utf-8")
    (model / "tables" / "Targets.tmdl").write_text(comments.replace("\ntable Comments\n", "\ntable Targets\n"), encoding="utf-8")
    assert unsecured_tables(model) == ["Targets"]


@pytest.mark.parametrize("table, missed", [
    ("Weekly results", ["Weekly results"]),  # its link to the calendar is no protection
    ("Comments", ["Comments"]),
    ("Access list", ["Access list"]),
    ("Reps", ["Reps", "Stores", "Visits"]),
])
def test_a_table_that_loses_its_rule_is_caught(model, table, missed):
    text = role_text()
    rule = re.search(rf"\n\ttablePermission '{table}' =\n(\t\t\t.*\n)+", text)[0]
    (model / ROLE_FILE).write_text(text.replace(rule, ""), encoding="utf-8")
    assert unsecured_tables(model) == missed


@pytest.mark.parametrize("old, new", [
    ("relationship 'Stores to Reps'\n\tfromColumn: Stores.Rep\n\ttoColumn: Reps.Rep\n", ""),
    ("\ttoColumn: Reps.Rep\n", "\ttoColumn: Reps.Rep\n\tisActive: false\n"),
])
def test_a_missing_or_inactive_link_is_caught(model, old, new):
    path = model / "relationships.tmdl"
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")
    assert unsecured_tables(model) == ["Stores", "Visits"]
