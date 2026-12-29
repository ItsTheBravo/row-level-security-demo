"""The invented people the role is tested with, what gets asked as each one, and what should come back."""
import datetime as dt

from rls.expected import irish_time, should_see
from rls.model import csv_path, numbered, read_csv, read_tables
from rls.update_access import COLUMNS

PEOPLE = {  # the address they sign in with, and who they are
    "rep01@example.com": "A rep",
    "rep02@example.com": "A rep who is covering a colleague",
    "rep03@example.com": "A rep whose cover ended yesterday",
    "rep04@example.com": "A rep who moved to another manager in week 7",
    "Rep05@Example.com": "A rep whose address is in the list in capitals, after a space",
    "rep06@example.com": "A rep whose cover starts tomorrow",
    "relief.first.day@example.com": "A relief rep on the first day of cover",
    "relief.last.day@example.com": "A relief rep on the last day of cover",
    "manager.north@example.com": "The manager of the North region",
    "manager.south@example.com": "The manager of the South region",
    "deputy.south@example.com": "A second manager of the South region, who is covering a rep in the North",
    "new.manager@example.com": "A manager whose access starts tomorrow",
    "admin@example.com": "An admin",
    "admin.ended@example.com": "An admin whose access ended yesterday",
    "leaver@example.com": "Someone who left, so their row is switched off",
    "stranger@example.com": "Someone who isn't in the list",
    "cover.no.start@example.com": "Someone whose cover has no start date",
    "cover.no.end@example.com": "Someone whose cover has no end date",
    "cover.backwards@example.com": "Someone whose cover ends before it starts",
}
# update_access.py refuses these rows. Only the engine test loads them, to see that the role ignores them too.
BAD_ROWS = [dict(zip(COLUMNS, row)) for row in (
    ["cover.no.start@example.com", "Cover", "Rep 02", "", "today+3", "Yes"],
    ["cover.no.end@example.com", "Cover", "Rep 02", "today-3", "", "Yes"],
    ["cover.backwards@example.com", "Cover", "Rep 02", "today+3", "today-3", "Yes"],
    ["", "Admin", "", "", "", "Yes"],
)]

ATTEMPTS = {  # ways to get round the role: the table each one is after, and the DAX
    "ALL on Stores": ("Stores", "ALL ( Stores )"),
    "REMOVEFILTERS on Visits": ("Visits", "CALCULATETABLE ( Visits, REMOVEFILTERS () )"),
    "Stores, with the link to Reps turned off": ("Stores", "CALCULATETABLE ( Stores, CROSSFILTER ( Stores[Rep], Reps[Rep], NONE ) )"),
    "Weekly results in full": ("Weekly results", "ALL ( 'Weekly results' )"),
    "Comments in full": ("Comments", "ALL ( Comments )"),
    "The access list in full": ("Access list", "ALL ( 'Access list' )"),
}
ONE_STORE = "Someone else's store, by its code"
CODE = {  # ways to ask for the model's own Power Query code, which has every row of this demo in it
    "INFO.PARTITIONS ()": 'EVALUATE SELECTCOLUMNS ( INFO.PARTITIONS (), "Code", [QueryDefinition] )',
    "$SYSTEM.TMSCHEMA_PARTITIONS": "SELECT [QueryDefinition] FROM $SYSTEM.TMSCHEMA_PARTITIONS",
}

MOMENTS = [  # UTC, in order: both clock changes, and midnight in winter and summer. In 2024 and 2027 the month ends on that Sunday.
    "2024-03-31T00:59:59", "2024-03-31T01:00:00", "2026-01-15T23:59:59", "2026-01-16T00:00:00", "2026-03-28T23:30:00",
    "2026-03-29T00:59:59", "2026-03-29T01:00:00", "2026-03-29T22:59:59", "2026-03-29T23:00:00", "2026-07-01T22:59:59",
    "2026-07-01T23:00:00", "2026-10-24T23:00:00", "2026-10-25T00:59:59", "2026-10-25T01:00:00", "2026-10-25T23:30:00",
    "2026-12-31T23:59:59", "2027-10-31T00:59:59", "2027-10-31T01:00:00",
]


def tables_tested() -> dict:
    """The CSVs, with the bad rows added to the access list."""
    return {**read_tables(), "Access list": numbered([*read_csv(csv_path("Access list")), *BAD_ROWS])}


def questions(today: dt.date) -> tuple[dict, dict]:
    """For each person, what to ask in DAX, and the rows that should come back."""
    tables, asks, wanted = tables_tested(), {}, {}
    for person in PEOPLE:
        should = should_see(person, tables, today)
        after = {table: (table, f"'{table}'") for table in tables} | ATTEMPTS
        hidden = [row["Store Code"] for row in tables["Stores"] if row["Store Code"] not in should["Stores"]]
        if hidden:
            after[ONE_STORE] = ("Stores", f'FILTER ( ALL ( Stores ), Stores[Store Code] = "{hidden[0]}" )')
        asks[person] = {what: f"EVALUATE SELECTCOLUMNS ( {dax}, \"Row\", '{table}'[{next(iter(tables[table][0]))}] )"
                        for what, (table, dax) in after.items()}
        wanted[person] = {what: [] if what == ONE_STORE else sorted(should[table]) for what, (table, _) in after.items()}
    return asks, wanted


def wrong(seen: dict, wanted: dict) -> dict[str, list[str]]:
    """Who got rows they shouldn't, or missed rows they should have, and where. A refused attempt is fine."""
    found = {}
    for person, answers in seen.items():
        for what, rows in answers.items():
            if rows != wanted[person][what] and not (rows == ["refused"] and what in ATTEMPTS):
                found.setdefault(person, []).append(what)
    return found


def clock_faults(clock: list[list[str]]) -> list[str]:
    """The moments when the role's time or date, or the refresh's date, isn't what the time zone database says."""
    right = {moment: irish_time(dt.datetime.fromisoformat(moment)) for moment in MOMENTS}
    return [moment for moment, *answers in clock
            if answers != [f"{right[moment]:%Y-%m-%d %H:%M:%S}", f"{right[moment]:%Y-%m-%d}", f"{right[moment]:%Y-%m-%d}"]]
