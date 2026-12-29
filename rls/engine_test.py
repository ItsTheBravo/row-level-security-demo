"""Test the role in the engine inside Power BI Desktop. Windows only.

Open powerbi/FieldSalesDemo.pbip from File Explorer, then run:  python -m rls.engine_test

1. With no role on, every table must match its CSV, and every attempt to get round the role must work.
2. The role's own formulas must give the right date in Ireland at fixed moments, and no rows to a blank sign-in.
3. Each invented person must see exactly the rows rls/expected.py gives them, even when they try to get round the role.
4. A rep asks for the model's own code, which has every row in it. The answer is recorded, whatever it is.
5. The rules are broken on purpose, one at a time, to see whether steps 2 and 3 notice.

It all happens in the memory of the Desktop that was opened with this folder's file. The model's files never change, and nor
does the role: the rules are broken in a copy of it. However the test ends, it takes the copy away and puts the access list
back. If something kills it before it can, close Desktop without saving.
"""
import json
import subprocess
import sys
from pathlib import Path

from rls.expected import irish_today, to_date
from rls.model import MODEL, RESULTS, TABLES, Row, fingerprint, read_tables, with_rows, write
from rls.people import ATTEMPTS, CODE, MOMENTS, ONE_STORE, PEOPLE, clock_faults, questions, tables_tested, wrong
from rls.role import ROLE, RULES, SHARED, rules_in

COPY = "Broken on purpose"  # the copy of the role
BREAKS = [  # what goes wrong, the words to find in the rules, and what to put there instead
    ("End dates are ignored", "'Access list'[Valid To] >= IrishToday", "TRUE ()"),
    ("Start dates are ignored", "'Access list'[Valid From] <= IrishToday", "TRUE ()"),
    ("Cover counts without a start date", "NOT ISBLANK ( 'Access list'[Valid From] ) && ", ""),
    ("Cover counts with either date missing", "'Access list'[Access Type] <> \"Cover\"", "TRUE ()"),
    ("End dates only count for cover, so an admin's access never ends", "( ISBLANK ( 'Access list'[Valid To] )",
     "( 'Access list'[Access Type] <> \"Cover\" || ISBLANK ( 'Access list'[Valid To] )"),
    ("Rows that are switched off still count", "'Access list'[Active] = \"Yes\"", "TRUE ()"),
    ("An address with a stray space doesn't count", "LOWER ( TRIM ( 'Access list'[Email] ) )", "'Access list'[Email]"),
    ("A blank sign-in matches a blank address", "LEN ( Me ) > 0", "TRUE ()"),
    ("Someone with no live row sees everything", "VAR IsAdmin = ", "VAR IsAdmin = ISEMPTY ( MyRows ) || "),
    ("Weekly results go to the rep's manager now, not the one on the row", "'Weekly results'[Manager] IN MyTeams",
     "LOOKUPVALUE ( Reps[Manager], Reps[Rep], 'Weekly results'[Rep] ) IN MyTeams"),
    ("Comments has no rule", RULES["Comments"], "RETURN TRUE ()"),
    ("The access list has no rule", RULES["Access list"], "RETURN TRUE ()"),
    ("Today is taken from UTC, which is the same as Irish time in winter",
     "IF ( Utc >= SummerStarts && Utc < SummerEnds, Utc + TIME ( 1, 0, 0 ), Utc )", "Utc"),
]


class Engine:
    """The engine of the Power BI Desktop that has the demo open."""

    def __init__(self, desktop: int):
        self.desktop, self.errors = desktop, set()
        found = self.rows("SELECT [CATALOG_NAME] FROM $SYSTEM.DBSCHEMA_CATALOGS")
        if not found:
            raise SystemExit("Power BI Desktop is still opening the model. Run this again in a minute.")
        self.database = found[0]

    def ask(self, asks: list[tuple[str, str]], role: str = ROLE) -> list[dict]:
        """Ask each (person, text) in turn, with this role on. Every answer has its rows and an error, which is usually blank."""
        script = str(Path(__file__).with_name("ask_as.ps1"))
        command = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script, "-DesktopPid", str(self.desktop)]
        request = {"role": role, "asks": [{"person": person, "text": text} for person, text in asks]}
        run = subprocess.run(command, input=json.dumps(request), capture_output=True, text=True, encoding="utf-8")
        if run.returncode:
            raise SystemExit(run.stderr)
        answers = json.loads(run.stdout)
        self.errors |= {answer["error"] for answer in answers if answer["error"]}
        return answers

    def rows(self, text: str) -> list[str]:
        """Ask as yourself, with no role. Each row comes back as text, with a tab between values."""
        answer = self.ask([("", text)])[0]
        if answer["error"]:
            raise SystemExit(f"The engine said: {answer['error']}")
        return answer["rows"]

    def see(self, asks: dict, role: str = ROLE) -> dict[str, dict[str, list[str]]]:
        """What each person sees with this role on, or ["refused"] where the engine wouldn't answer."""
        answers = iter(self.ask([(person, dax) for person, texts in asks.items() for dax in texts.values()], role))
        return {person: {what: ["refused"] if answer["error"] else sorted(answer["rows"]) for what, answer in zip(texts, answers)}
                for person, texts in asks.items()}

    def refresh(self, **where: str) -> None:
        self.rows(json.dumps({"refresh": {"type": "full", "objects": [{"database": self.database, **where}]}}))

    def replace(self, kind: str, new: dict, **where: str) -> None:
        """Add or swap one part of the model in memory."""
        name = {"database": self.database, **where, kind: new["name"]}
        self.rows(json.dumps({"createOrReplace": {"object": name, kind: new}}))

    def load_access_list(self, power_query: str) -> None:
        source = {"type": "m", "expression": power_query}
        self.replace("partition", {"name": "Access list", "mode": "import", "source": source}, table="Access list")
        self.refresh(table="Access list")

    def copy_role(self, rules: dict[str, str]) -> None:
        """Make the copy of the role, with these rules in it."""
        permissions = [{"name": table, "filterExpression": rule} for table, rule in rules.items()]
        self.replace("role", {"name": COPY, "modelPermission": "read", "tablePermissions": permissions})

    def put_back(self) -> None:
        """Take the copy of the role away and load the real access list."""
        delete = {"delete": {"object": {"database": self.database, "role": COPY}}}
        self.ask([("", json.dumps(delete))])  # an error here only means there was no copy yet
        self.load_access_list(access_list_query(read_tables()["Access list"]))

    def has_rules(self, rules: dict[str, str]) -> bool:
        """Whether these are all the rules it has, apart from spacing."""
        names = dict(row.split("\t") for row in self.rows('EVALUATE SELECTCOLUMNS ( INFO.TABLES (), "ID", [ID], "Name", [Name] )'))
        found = self.rows('EVALUATE SELECTCOLUMNS ( INFO.TABLEPERMISSIONS (), "Table", [TableID], "Rule", [FilterExpression] )')
        has = [(names[table], rule.split()) for table, rule in (row.split("\t", 1) for row in found)]
        return sorted(has) == sorted((table, rule.split()) for table, rule in rules.items())


def access_list_query(rows: list[Row]) -> str:
    """The access list's Power Query code, with these rows in it."""
    return with_rows((MODEL / "tables" / "Access list.tmdl").read_text(encoding="utf-8"), rows).split("source =\n")[1]


def check_tables(engine: Engine) -> None:
    """With no role on, every table must match its CSV, column by column."""
    for table, rows in read_tables().items():
        for row in rows:
            row.update({column: str(to_date(row[column], irish_today()) or "") for column in ("Valid From", "Valid To") if column in row})
        columns = ", ".join(f'"{column}", \'{table}\'[{column}]' for column in rows[0])
        if sorted(engine.rows(f"EVALUATE SELECTCOLUMNS ( '{table}', {columns} )")) != sorted("\t".join(row.values()) for row in rows):
            raise SystemExit(f"{table} in the open report doesn't match its CSV. Close Desktop without saving, then open the file again.")


def check_attempts(engine: Engine, asks: dict) -> None:
    """With no role on, each attempt must give its whole table, or the store it asks for. If not, a typing mistake could pass for a refusal."""
    tables = tables_tested()
    texts = {text: what for person in asks.values() for what, text in person.items() if what not in tables}
    for (text, what), answer in zip(texts.items(), engine.ask([("", text) for text in texts]), strict=True):
        rows = [next(iter(row.values())) for row in tables[ATTEMPTS[what][0] if what in ATTEMPTS else "Stores"]]
        wanted = [code for code in rows if f'"{code}"' in text] if what == ONE_STORE else rows
        if not wanted or sorted(answer["rows"]) != sorted(wanted):
            raise SystemExit(f"This attempt doesn't work even with no role on: {what}. It gave {len(answer['rows'])} rows, not {len(wanted)}. {answer['error']}")


def refresh_clock(engine: Engine) -> list[str]:
    """The refresh's own formula for the date in Ireland, read through the access list's Valid From column."""
    moments = ", ".join(f'"{moment}"' for moment in MOMENTS)
    columns = "Row = Int64.Type, Email = text, Access Type = text, Name = text, Valid From = date, Valid To = nullable date, Active = text"
    engine.load_access_list(f"let Moments = {{{moments}}} in #table(type table [{columns}], List.Transform(List.Positions(Moments), "
                            'each {_, "", "", "", DateInIreland(DateTime.FromText(Moments{_})), null, ""}))')
    days = "SELECTCOLUMNS ( 'Access list', \"Row\", 'Access list'[Row], \"Day\", 'Access list'[Valid From] )"
    return [row.split("\t")[1] for row in engine.rows(f"EVALUATE {days} ORDER BY [Row]")]


def role_formulas(engine: Engine, shared: str, days: list[str]) -> tuple[list[list[str]], int]:
    """The role's own formulas, asked with no role on.

    Gives the time and date in Ireland at each moment, with the refresh's date beside them, and how many rows a blank sign-in matches.
    """
    at_moment, as_nobody = shared.replace("UTCNOW ()", "[Value]"), shared.replace("USERPRINCIPALNAME ()", "BLANK ()")
    moments = ", ".join(f'dt"{moment}"' for moment in MOMENTS)
    times = engine.rows(f'EVALUATE SELECTCOLUMNS ( {{ {moments} }}, "UTC", [Value], '
                        f'"Time", {at_moment} RETURN FORMAT ( IrishTime, "yyyy-mm-dd hh:nn:ss" ), '
                        f'"Day", {at_moment} RETURN FORMAT ( IrishToday, "yyyy-mm-dd" ) ) ORDER BY [UTC]')
    matched = engine.rows(f'EVALUATE ROW ( "Rows", {as_nobody} RETURN COUNTROWS ( MyRows ) + 0 )')
    return [[moment, *row.split("\t")[1:], day] for moment, row, day in zip(MOMENTS, times, days, strict=True)], int(matched[0])


def ask_for_the_code(engine: Engine) -> dict[str, dict]:
    """Ask for the model's own code, with no role on and then as a rep, and count the stores that each answer names."""
    stores = [row["Store Code"] for row in read_tables()["Stores"]]
    found = {}
    for way, text in CODE.items():
        answers = engine.ask([("", text), (next(iter(PEOPLE)), text)])
        found[way] = {who: {"stores": sum(code in "".join(answer["rows"]) for code in stores), "error": answer["error"].partition("\n")[0].strip()}
                      for who, answer in zip(("no_role", "rep"), answers)}
    return found


def changes(before: dict, after: dict) -> dict:
    """Who sees different rows now, how many rows too many, and how many are missing."""
    old, new = ({(person, table, row) for person in seen for table in TABLES for row in seen[person][table]} for seen in (before, after))
    return {"who": sorted({person for person, _, _ in old ^ new}), "too_many": len(new - old), "missing": len(old - new)}


def break_rules(engine: Engine, rules: dict, asks: dict, wanted: dict, seen: dict, days: list[str]) -> list[dict]:
    """Break one rule at a time in a copy of the role, ask everything again, and record what changed and which check noticed."""
    engine.copy_role(rules)
    if engine.see(asks, COPY) != seen:
        raise SystemExit("FAILED. A copy of the role with nothing broken doesn't do what the role does.")
    broken = []
    for what, find, instead in BREAKS:
        changed = {table: rule.replace(find, instead) for table, rule in rules.items()}
        if changed == rules:
            raise SystemExit(f"No rule contains: {find}")
        engine.copy_role(changed)
        now = engine.see(asks, COPY)
        clock, blank = role_formulas(engine, SHARED.replace(find, instead), days)
        broken.append({"broke": what, **changes(seen, now), "people_check": bool(wrong(now, wanted)),
                       "clock_check": bool(clock_faults(clock)), "blank_check": blank > 0})
        print(f"Broke: {what}. People who saw something different: {len(broken[-1]['who'])}.")
    return broken


def run(engine: Engine) -> dict:
    today, model, rules = irish_today(), fingerprint(), rules_in()
    if not engine.has_rules(rules):
        raise SystemExit("The open report's rules aren't the ones in the model's files. Close Desktop without saving, then open the file again.")
    engine.refresh()
    check_tables(engine)
    print("With no role on, every table matches its CSV.")
    version = engine.rows("SELECT [Value] FROM $SYSTEM.DISCOVER_PROPERTIES WHERE [PropertyName] = 'DBMSVersion'")[0]
    asks, wanted = questions(today)
    try:
        days = refresh_clock(engine)
        engine.load_access_list(access_list_query(tables_tested()["Access list"]))
        check_attempts(engine, asks)
        print("With no role on, every attempt to get round the role works.")
        clock, blank = role_formulas(engine, SHARED, days)
        seen = engine.see(asks)
        if clock_faults(clock) or blank or wrong(seen, wanted):
            raise SystemExit(f"FAILED. Wrong times: {clock_faults(clock)}. Rows for a blank sign-in: {blank}. Wrong rows: {wrong(seen, wanted)}. "
                             f"What the engine refused: {sorted(engine.errors)}.")
        print(f"The date in Ireland is right at all {len(MOMENTS)} moments, a blank sign-in matches nobody, and all {len(PEOPLE)} people "
              "see exactly what they should.")
        code = ask_for_the_code(engine)
        broken = break_rules(engine, rules, asks, wanted, seen, days)
    finally:
        engine.put_back()
    check_tables(engine)
    if not engine.has_rules(rules):
        raise SystemExit("Not saved: the copy of the role is still there. Close Desktop without saving.")
    if fingerprint() != model:
        raise SystemExit("Not saved: the model's files changed during the test. Close Desktop without saving, then open the file again.")
    if irish_today() != today:
        raise SystemExit("Not saved: midnight passed in Ireland during the test. Run it again.")
    people = {person: {what: ", ".join(rows) for what, rows in answers.items()} for person, answers in seen.items()}
    return {"run_on": str(today), "engine_version": version, "model_fingerprint": model, "people": people, "clock": clock,
            "blank_sign_in": blank, "code": code, "breaks": broken}


def main() -> None:
    engine = Engine(int(sys.argv[1]) if len(sys.argv) > 1 else 0)  # a Desktop's process ID, if two have the file open
    RESULTS.unlink(missing_ok=True)  # a test that fails must not leave an old pass behind
    write(RESULTS, json.dumps(run(engine), indent=1) + "\n")
    print(f"Saved results/{RESULTS.name}. Next: python -m rls.publish")


if __name__ == "__main__":
    main()
