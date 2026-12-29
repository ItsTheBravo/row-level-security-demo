"""A new access list goes in only if nothing is wrong with it. Otherwise the last good one stays."""
import os
import shutil
import sys

import pytest

from rls import update_access
from rls.model import DATA, MODEL, ROOT, csv_path, read_csv, write_csv
from rls.people import BAD_ROWS
from rls.update_access import COLUMNS, mistakes, update

GOOD = ["me@example.com", "Rep", "Rep 01", "", "", "Yes"]


@pytest.fixture
def copy(tmp_path):
    """A copy of the data and the model, and what is in them."""
    data, model = shutil.copytree(DATA, tmp_path / "data"), shutil.copytree(MODEL, tmp_path / "definition")
    return data, model, lambda: (csv_path("Access list", data).read_bytes(), (model / "tables" / "Access list.tmdl").read_bytes())


def check(*rows):
    return mistakes([dict(zip(COLUMNS, row)) for row in rows], read_csv(csv_path("Reps")))


def test_the_list_in_the_repo_is_fine():
    assert mistakes(read_csv(csv_path("Access list")), read_csv(csv_path("Reps"))) == []


@pytest.mark.parametrize("change, message", [
    ({"Access Type": "Cover", "Valid From": "2026-12-24"}, "cover needs both Valid From and Valid To."),
    ({"Access Type": "Cover", "Valid To": "2026-12-24"}, "cover needs both Valid From and Valid To."),
    ({"Access Type": "Cover", "Valid From": "2026-12-25", "Valid To": "2026-12-24"}, "Valid To is before Valid From."),
    ({"Valid From": "today+1", "Valid To": "today"}, "Valid To is before Valid From."),
    ({"Valid From": "24/12/2026"}, 'Valid From "24/12/2026" isn\'t a date. Use 2026-12-24, or a day such as today, today-3 or today+4.'),
    ({"Name": "Rep O1"}, 'there\'s no rep called "Rep O1".'),
    ({"Access Type": "Manager"}, 'there\'s no manager called "Rep 01".'),
    ({"Access Type": "Boss"}, '"Boss" isn\'t an access type. Use Rep, Cover, Manager or Admin.'),
    ({"Access Type": "Admin"}, "an admin sees everything, so leave Name empty."),
    ({"Email": ""}, "Email is empty."),
    ({"Email": " "}, "Email is empty."),
    ({"Email": "me.example.com"}, '"me.example.com" isn\'t an email address.'),
    ({"Email": "me@example..com"}, '"me@example..com" isn\'t an email address.'),
    ({"Email": 'me@example.com"\n\trole Everyone'}, '"me@example.com"\n\trole Everyone" isn\'t an email address.'),
    ({"Active": "yes"}, 'Active must be Yes or No, not "yes".'),
])
def test_a_mistake_is_named_in_plain_words(change, message):
    assert check([{**dict(zip(COLUMNS, GOOD)), **change}[column] for column in COLUMNS]) == [f"Row 2: {message}"]


def test_the_same_row_twice_is_found_even_if_the_address_is_typed_differently():
    assert check(GOOD, [" ME@example.com", *GOOD[1:]]) == ["Row 3: this is the same as row 2."]
    assert check(GOOD, ["me@example.com", "Cover", "Rep 02", "today", "today", "Yes"]) == []


def test_two_rows_that_clash_are_found_but_two_spells_of_cover_are_fine():
    cover = ["me@example.com", "Cover", "Rep 02"]
    assert check(GOOD, [*GOOD[:5], "No"]) == ["Row 3: row 2 already has this for some of the same days."]  # on in one row, off in the other
    assert check([*cover, "today", "today+3", "Yes"], [*cover, "today+3", "today+5", "Yes"]) == ["Row 3: row 2 already has this for some of the same days."]
    assert check([*cover, "today", "today+3", "Yes"], [*cover, "today+4", "today+5", "Yes"]) == []


@pytest.mark.parametrize("content, message", [
    (b"Email;Access Type;Name;Valid From;Valid To;Active\nme@example.com;Rep;Rep 01;;;Yes\n", "The file must have these columns"),
    (b"Email,Access Type,Name,Valid From,Valid To,Active,Active\nme@example.com,Rep,Rep 01,,,No,Yes\n", "The file must have these columns"),
    ("Email,Access Type,Name,Valid From,Valid To,Active\nzo\u00eb@example.com,Rep,Rep 01,,,Yes\n".encode("cp1252"), "The file isn't UTF-8 text."),
    (b'Email,Access Type,Name,Valid From,Valid To,Active\nme@example.com,Rep,Rep 01,,,"Yes', "The file isn't a proper CSV."),
    (b"", "The file has no rows"),
])
def test_a_file_that_isnt_laid_out_right_is_refused(copy, tmp_path, content, message):
    data, model, now = copy
    before = now()
    (tmp_path / "new.csv").write_bytes(content)
    assert update(tmp_path / "new.csv", data, model)[0].startswith(message)
    assert now() == before


def test_a_file_saved_by_excel_is_read(copy, tmp_path):
    data, model, _ = copy
    (tmp_path / "new.csv").write_bytes(b"\xef\xbb\xbf" + csv_path("Access list").read_bytes().replace(b"\n", b"\r\n"))
    assert update(tmp_path / "new.csv", data, model) == []


@pytest.mark.parametrize("stuck", ["access_list.csv", "Access list.tmdl"])
def test_if_either_file_cant_be_written_neither_changes(copy, tmp_path, monkeypatch, stuck):
    data, model, now = copy
    before, real = now(), os.replace

    def replace(new, path):
        if path.name == stuck:
            raise PermissionError(13, "locked", str(path))
        real(new, path)

    write_csv(tmp_path / "new.csv", [dict(zip(COLUMNS, GOOD))])
    monkeypatch.setattr("rls.model.os.replace", replace)
    with pytest.raises(PermissionError):
        update(tmp_path / "new.csv", data, model)
    assert now() == before
    assert not [*data.rglob("*.new"), *model.rglob("*.new")]


@pytest.mark.parametrize("last", ["access_list.csv", "Access list.tmdl"])
def test_stopping_just_after_either_file_is_swapped_puts_both_back(copy, tmp_path, monkeypatch, last):
    data, model, now = copy
    before, real, done = now(), os.replace, []

    def replace(new, path):
        real(new, path)
        if path.name == last and not done:
            done.append(path)
            raise KeyboardInterrupt

    write_csv(tmp_path / "new.csv", [dict(zip(COLUMNS, GOOD))])
    monkeypatch.setattr("rls.model.os.replace", replace)
    with pytest.raises(KeyboardInterrupt):
        update(tmp_path / "new.csv", data, model)
    assert done and now() == before


@pytest.mark.skipif(sys.platform != "win32", reason="only Windows locks a file that is open")
def test_a_locked_file_is_named(copy, tmp_path, monkeypatch, capsys):
    data, model, now = copy
    before = now()
    write_csv(tmp_path / "new.csv", [dict(zip(COLUMNS, GOOD))])
    monkeypatch.setattr(sys, "argv", ["update_access", str(tmp_path / "new.csv")])
    monkeypatch.setattr(update_access, "update", lambda new_list: update(new_list, data, model))
    with csv_path("Access list", data).open("rb"):
        assert update_access.main() == 1
    assert "NOT CHANGED. access_list.csv can't be used." in capsys.readouterr().out
    assert now() == before


def test_the_bad_rows_in_the_engine_test_could_never_get_in():
    assert [check(row.values()) for row in BAD_ROWS] == [
        ["Row 2: cover needs both Valid From and Valid To."], ["Row 2: cover needs both Valid From and Valid To."],
        ["Row 2: Valid To is before Valid From."], ["Row 2: Email is empty."]]


def test_an_empty_file_or_the_wrong_columns():
    assert check() == ["The file has no rows, so nobody would see anything."]
    assert check(GOOD[:5])[0].startswith("The file must have these columns")


def test_a_refused_list_changes_nothing(copy):
    data, model, now = copy
    before = now()
    assert len(update(ROOT / "examples" / "access_list_with_mistakes.csv", data, model)) == 6
    assert now() == before


def test_a_good_list_goes_into_the_model(copy, tmp_path):
    data, model, _ = copy
    write_csv(tmp_path / "new.csv", [dict(zip(COLUMNS, ["new@example.com", "Cover", "Rep 02", "2026-12-24", "today+4", "Yes"]))])
    assert update(tmp_path / "new.csv", data, model) == []
    rows = (model / "tables" / "Access list.tmdl").read_text(encoding="utf-8")
    assert '{2, "new@example.com", "Cover", "Rep 02", #date(2026, 12, 24), Day(4), "Yes"}\n' in rows
    assert "rep01@example.com" not in rows
    assert csv_path("Access list", data).read_bytes() == (tmp_path / "new.csv").read_bytes()


def test_the_command_refuses_with_the_message_in_the_readme(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["update_access", str(ROOT / "examples" / "access_list_with_mistakes.csv")])
    assert update_access.main() == 1
    assert f"```text\n{capsys.readouterr().out}```" in (ROOT / "README.md").read_text(encoding="utf-8")
