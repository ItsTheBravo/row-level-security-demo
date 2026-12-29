"""expected.py against small cases worked out by hand. It is what the role is judged by, so it needs its own check."""
import datetime as dt

import pytest

from rls.expected import irish_time, should_see, to_date
from rls.model import read_tables

TODAY = dt.date(2026, 12, 24)
TABLES = {  # Bob moved from North to South, so his two weekly rows name different managers
    "Reps": [{"Rep": "Ann", "Manager": "North"}, {"Rep": "Bob", "Manager": "South"}],
    "Stores": [{"Store Code": "S1", "Rep": "Ann"}, {"Store Code": "S2", "Rep": "Bob"}],
    "Visits": [{"Visit ID": "V1", "Store Code": "S1"}, {"Visit ID": "V2", "Store Code": "S2"}],
    "Weekly results": [{"Result ID": "R1", "Rep": "Ann", "Manager": "North"}, {"Result ID": "R2", "Rep": "Bob", "Manager": "North"},
                       {"Result ID": "R3", "Rep": "Bob", "Manager": "South"}],
    "Comments": [{"Comment ID": "C1", "Store Code": "S1"}, {"Comment ID": "C2", "Store Code": "S2"}, {"Comment ID": "C3", "Store Code": "S9"}],
    "Calendar": [{"Date": "2026-09-07"}],
}
ANN = "Ann S1 V1 R1 C1"
BOB = "Bob S2 V2 R2 R3 C2"


def seen(kind, name, start="", end="", active="Yes", email="me@example.com", me="me@example.com"):
    """Everything someone with this one row sees, apart from the row itself and the calendar."""
    row = {"Row": "2", "Email": email, "Access Type": kind, "Name": name, "Valid From": start, "Valid To": end, "Active": active}
    found = should_see(me, {**TABLES, "Access list": [row]}, TODAY)
    assert found.pop("Calendar") == ["2026-09-07"]
    assert found.pop("Access list") == (["2"] if any(found.values()) else [])
    return " ".join(value for rows in found.values() for value in rows)


@pytest.mark.parametrize("row, expected", [
    (("Rep", "Ann"), ANN),
    (("Rep", "Bob"), BOB),
    (("Manager", "North"), "Ann S1 V1 R1 R2 C1"),  # keeps Bob's old week, but not his store
    (("Manager", "South"), "Bob S2 V2 R3 C2"),  # Bob's store, but only the week since he moved
    (("Admin", ""), "Ann Bob S1 S2 V1 V2 R1 R2 R3 C1 C2 C3"),  # C3 names a store that doesn't exist, so only an admin sees it
    (("Cover", "Bob", "2026-12-20", "2026-12-28"), BOB),
    (("Cover", "Bob", "2026-12-24", "2026-12-28"), BOB),  # the first day counts
    (("Cover", "Bob", "2026-12-20", "2026-12-24"), BOB),  # and so does the last
    (("Cover", "Bob", "2026-12-25", "2026-12-28"), ""),
    (("Cover", "Bob", "2026-12-20", "2026-12-23"), ""),
    (("Cover", "Bob", "2026-12-20", ""), ""),
    (("Cover", "Bob", "", "2026-12-28"), ""),
    (("Cover", "Bob", "2026-12-28", "2026-12-20"), ""),  # ends before it starts, with today in between
    (("Cover", "Bob", "2026-12-24", "2026-12-23"), ""),
    (("Rep", "Ann", "", "", "No"), ""),
    (("Admin", "", "", "", "No"), ""),
    (("Admin", "", "2026-12-10", "2026-12-23"), ""),  # dates count on every kind of row
    (("Manager", "South", "2026-12-25", ""), ""),
])
def test_who_sees_what(row, expected):
    assert seen(*row) == expected


def test_capitals_and_spaces_in_an_address_do_not_matter_but_the_address_does():
    assert seen("Rep", "Ann", email=" ME@Example.com ") == ANN
    assert seen("Rep", "Ann", me="you@example.com") == ""


def test_a_blank_sign_in_sees_nothing_even_if_an_address_is_blank_too():
    for blank in ("", " "):
        assert seen("Admin", "", email="", me=blank) == seen("Admin", "", email=" ", me=blank) == ""


def test_the_two_managers_never_see_the_same_week():
    tables = read_tables()
    north, south = (set(should_see(f"manager.{name}@example.com", tables, TODAY)["Weekly results"]) for name in ("north", "south"))
    assert not north & south
    assert len(north | south) == len(tables["Weekly results"])
    assert len(north) > len(south)  # North kept the weeks before the move


def test_dates():
    assert [to_date(text, TODAY) for text in ("", "today", "today-3", "2026-12-24")] == [None, TODAY, dt.date(2026, 12, 21), TODAY]
    for text in ("24/12/2026", "20261224", "tomorrow", "today 3", "2026-02-30"):
        with pytest.raises(ValueError):
            to_date(text, TODAY)


@pytest.mark.parametrize("utc, irish", [
    ("2026-01-15 23:59", "2026-01-15 23:59"),
    ("2026-03-29 00:59", "2026-03-29 00:59"),
    ("2026-03-29 01:00", "2026-03-29 02:00"),  # the clocks go forward
    ("2026-07-01 23:00", "2026-07-02 00:00"),
    ("2026-10-25 01:00", "2026-10-25 01:00"),  # and back
])
def test_irish_time(utc, irish):
    assert irish_time(dt.datetime.fromisoformat(utc)) == dt.datetime.fromisoformat(irish)
