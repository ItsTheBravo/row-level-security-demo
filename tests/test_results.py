"""The saved engine results: still about this model, right for every person, and shown as they are."""
import datetime as dt
import re

import pytest

from rls import publish
from rls.engine_test import BREAKS
from rls.model import fingerprint
from rls.people import ATTEMPTS, MOMENTS, PEOPLE, clock_faults, questions, wrong

RESULTS = publish.load()
README = publish.README.read_text(encoding="utf-8")
needs_results = pytest.mark.skipif(RESULTS is None, reason="the engine test hasn't been run yet")


@needs_results
def test_the_model_has_not_changed_since():
    assert RESULTS["model_fingerprint"] == fingerprint(), "The model has changed. Run python -m rls.engine_test again."


@needs_results
def test_everyone_saw_exactly_the_rows_they_should():
    asks, wanted = questions(dt.date.fromisoformat(RESULTS["run_on"]))
    assert {person: list(answers) for person, answers in RESULTS["people"].items()} == {person: list(texts) for person, texts in asks.items()}
    assert wrong(RESULTS["people"], wanted) == {}


@needs_results
def test_today_was_right_at_every_moment():
    assert [moment for moment, *_ in RESULTS["clock"]] == MOMENTS
    assert clock_faults(RESULTS["clock"]) == []


@needs_results
def test_a_blank_sign_in_matched_nobody():
    assert RESULTS["blank_sign_in"] == 0


@needs_results
def test_every_broken_rule_that_showed_was_noticed():
    assert [broken["broke"] for broken in RESULTS["breaks"]] == [what for what, _, _ in BREAKS]
    assert all(broken["people_check"] for broken in RESULTS["breaks"] if broken["who"])
    assert [broken["broke"] for broken in RESULTS["breaks"] if broken["blank_check"]] == ["A blank sign-in matches a blank address"]


@needs_results
def test_the_saved_results_name_nobody_real():
    text = publish.RESULTS.read_text(encoding="utf-8")
    assert {address.rpartition("@")[2].lower() for address in re.findall(r"[\w.+-]+@[\w.-]+", text)} == {"example.com"}
    assert "\\\\" not in text  # no Windows user names or folders


def test_a_wrong_row_would_be_found():
    wanted = {"a": {"Stores": ["S1"], "ALL on Stores": ["S1"]}}
    assert wrong({"a": {"Stores": ["S1"], "ALL on Stores": ["refused"]}}, wanted) == {}
    assert wrong({"a": {"Stores": ["S1", "S2"], "ALL on Stores": ["S1"]}}, wanted) == {"a": ["Stores"]}
    assert wrong({"a": {"Stores": [], "ALL on Stores": ["S1", "S2"]}}, wanted) == {"a": ["Stores", "ALL on Stores"]}


def test_a_wrong_time_would_be_found():
    right = ["2026-07-01T23:00:00", "2026-07-02 00:00:00", "2026-07-02", "2026-07-02"]
    assert clock_faults([right]) == []
    assert clock_faults([[*right[:3], "2026-07-01"]]) == ["2026-07-01T23:00:00"]


def test_the_readme_shows_the_saved_results():
    assert publish.with_results(README, RESULTS) == README
    assert not re.search(r"\d", publish.readme_results(None))
    for picture in re.findall(r"!\[.*?\]\((docs/.+?)\)", README):
        assert (publish.ROOT / picture).is_file()


@needs_results
def test_the_page_is_made_from_the_saved_results_and_asks_for_nothing_outside():
    page = publish.PAGE.read_text(encoding="utf-8")
    assert page == publish.page(RESULTS)
    assert not re.search(r"https?:|//\w|@import|url\(|\bsrc=", page)
    assert all(person in page for person in PEOPLE) and all(what in page for what in ATTEMPTS)


def test_the_readme_ends_with_who_did_what():
    assert README.splitlines()[-1] == "MIT licence. I designed this and set the rules; AI coding agents wrote the code."
