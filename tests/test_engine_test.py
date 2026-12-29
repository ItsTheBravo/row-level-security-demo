"""The engine test itself, without Power BI Desktop: it leaves everything as it found it, and keeps away from other reports."""
import datetime as dt
import json
import os
import subprocess
import sys

import pytest

from rls import engine_test, publish
from rls.engine_test import BREAKS, COPY, Engine, access_list_query, check_attempts, run
from rls.expected import irish_time, irish_today
from rls.model import MODEL, ROOT, TABLES, fingerprint, read_tables
from rls.people import ATTEMPTS, MOMENTS, ONE_STORE, PEOPLE, questions, tables_tested
from rls.role import ROLE, ROLE_FILE, rules_in

REAL_LIST = access_list_query(read_tables()["Access list"])
RIGHT_ANSWERS = questions(irish_today())[1]


class Pretend(Engine):
    """An engine that gives the right answers and remembers what it is told to change. It can be stopped while it asks everyone."""

    def __init__(self, stop_at=0):
        self.database, self.errors, self.stop_at, self.rounds = "demo", set(), stop_at, 0
        self.roles, self.changed, self.access_list = {ROLE: rules_in()}, set(), REAL_LIST

    def ask(self, asks, role=ROLE):
        return [{"rows": self.answer(text), "error": ""} for _, text in asks]

    def answer(self, text):
        if text.startswith("{"):
            (verb, command), = json.loads(text).items()
            if "role" in command.get("object", {}):
                self.roles.pop(command["object"]["role"], None)
                self.changed.add(command["object"]["role"])
            if verb == "createOrReplace" and "role" in command:
                self.roles[command["role"]["name"]] = {rule["name"]: rule["filterExpression"] for rule in command["role"]["tablePermissions"]}
            if verb == "createOrReplace" and "partition" in command:
                self.access_list = command["partition"]["source"]["expression"]
            return []
        if "INFO.TABLES" in text:
            return [f"{number}\t{table}" for number, table in enumerate(TABLES)]
        if "INFO.TABLEPERMISSIONS" in text:
            return [f"{TABLES.index(table)}\t{rule}" for rules in self.roles.values() for table, rule in rules.items()]
        times = [irish_time(dt.datetime.fromisoformat(moment)) for moment in MOMENTS]
        if "ORDER BY [UTC]" in text:
            return [f"\t{time:%Y-%m-%d %H:%M:%S}\t{time:%Y-%m-%d}" for time in times]
        return [f"\t{time:%Y-%m-%d}" for time in times] if "ORDER BY [Row]" in text else ["0"]

    def see(self, asks, role=ROLE):
        self.rounds += 1
        if self.rounds == self.stop_at:
            raise KeyboardInterrupt
        return RIGHT_ANSWERS


@pytest.fixture(autouse=True)
def no_tables(monkeypatch):
    """The pretend engine holds no rows, so there is nothing to compare with the CSVs."""
    monkeypatch.setattr(engine_test, "check_tables", lambda engine: None)
    monkeypatch.setattr(engine_test, "check_attempts", lambda engine, asks: None)


@pytest.mark.parametrize("stop_at", range(1, len(BREAKS) + 3))  # the role, a copy of it with nothing broken, then each break
def test_everything_is_put_back_wherever_it_is_stopped(stop_at):
    engine, files = Pretend(stop_at), fingerprint()
    with pytest.raises(KeyboardInterrupt):
        run(engine)
    assert engine.roles == {ROLE: rules_in()}
    assert engine.access_list == REAL_LIST
    assert fingerprint() == files


def test_a_full_run_only_ever_changes_the_copy_and_its_results_can_be_published(monkeypatch, tmp_path):
    engine = Pretend()
    monkeypatch.setattr(sys, "argv", ["engine_test"])
    monkeypatch.setattr(engine_test, "Engine", lambda desktop: engine)
    for module in (engine_test, publish):
        monkeypatch.setattr(module, "RESULTS", tmp_path / "results" / "engine_results.json")
    engine_test.main()
    assert engine.changed == {COPY}
    assert engine.roles == {ROLE: rules_in()}
    assert engine.access_list == REAL_LIST
    results = publish.load()
    assert f"**{len(PEOPLE)} of {len(PEOPLE)} people saw exactly the rows they should**" in publish.readme_results(results)
    assert "DATA_GOES_HERE" not in publish.page(results)


@pytest.mark.parametrize("roles", [{ROLE: {}}, {ROLE: rules_in(), COPY: rules_in()}])  # another report, or a copy left by a test that was killed
def test_a_report_with_any_other_rules_is_left_alone(roles):
    engine = Pretend()
    engine.roles = roles
    with pytest.raises(SystemExit, match="aren't the ones in the model's files"):
        run(engine)
    assert engine.changed == set()
    assert engine.access_list == REAL_LIST


@pytest.mark.parametrize("broken", [None, *ATTEMPTS, ONE_STORE])
def test_an_attempt_that_never_worked_stops_the_test(broken):
    """Otherwise the engine refusing it would look like the role doing its job."""
    asks, _ = questions(irish_today())
    wording = {text: what for person in asks.values() for what, text in person.items()}

    class NoRole:
        def ask(self, asked):
            return [{"rows": [] if wording[text] == broken else self.rows(text), "error": ""} for _, text in asked]

        def rows(self, text):
            table = ATTEMPTS.get(wording[text], ["Stores"])[0]
            rows = [next(iter(row.values())) for row in tables_tested()[table]]
            return [code for code in rows if f'"{code}"' in text] if wording[text] == ONE_STORE else rows

    if broken:
        with pytest.raises(SystemExit, match="doesn't work even with no role on"):
            check_attempts(NoRole(), asks)
    else:
        check_attempts(NoRole(), asks)


def test_only_the_one_role_is_in_the_files():
    assert [path.name for path in (MODEL / "roles").iterdir()] == [ROLE_FILE.name]


# Runs ask_as.ps1 with a pretend list of Desktops and nothing to ask. If it accepts one, it stops at the next step: there's no such program.
CHOOSE = r"""
function Get-CimInstance { [pscustomobject]@{ ProcessId = 1; CommandLine = "PBIDesktop.exe `"$opened`""; ExecutablePath = 'C:\no such\PBIDesktop.exe' } }
function Get-NetTCPConnection { }
$demo = 'ROOT\powerbi\FieldSalesDemo.pbip'
foreach ($case in @($demo, 0), @($demo, 1), @($demo, 2), @('C:\a copy\powerbi\FieldSalesDemo.pbip', 0), @('C:\Another report.pbip', 0), @('', 0)) {
    $opened, $id = $case
    [Console]::SetIn((New-Object IO.StringReader '{"asks": []}'))
    try { & 'ROOT\rls\ask_as.ps1' -DesktopPid $id; 'refused' } catch { 'accepted' }
}
"""


@pytest.mark.skipif(sys.platform != "win32", reason="Power BI Desktop only runs on Windows")
def test_only_the_desktop_that_was_opened_with_this_file_is_accepted(tmp_path):
    (tmp_path / "choose.ps1").write_text(CHOOSE.replace("ROOT", str(ROOT)), encoding="utf-8")
    command = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(tmp_path / "choose.ps1")]
    said = subprocess.run(command, capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout.split()
    assert said == ["accepted", "accepted", "refused", "refused", "refused", "refused"]
    with pytest.raises(SystemExit, match="FieldSalesDemo.pbip from File Explorer"):
        Engine(os.getpid())


@pytest.mark.parametrize("no_role, rep, told", [
    ((120, ""), (0, "No permission."), "was refused"),
    ((120, ""), (120, ""), "gave them the rows of 120 of the 120 stores"),
    ((0, "No such thing."), (0, "No such thing."), "didn't work even with no role on, so it shows nothing"),
])
def test_what_the_rep_got_is_told_as_it_was(no_role, rep, told):
    answers = {who: dict(zip(("stores", "error"), answer)) for who, answer in (("no_role", no_role), ("rep", rep))}
    assert publish.code_result(answers) == told
