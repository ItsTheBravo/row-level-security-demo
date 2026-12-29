"""Where the files are, and how CSV rows get into the Power BI model."""
import csv
import hashlib
import io
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
MODEL = ROOT / "powerbi" / "FieldSalesDemo.SemanticModel" / "definition"
RESULTS = ROOT / "results" / "engine_results.json"
TABLES = ["Reps", "Stores", "Visits", "Weekly results", "Comments", "Access list", "Calendar"]

DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
FROM_TODAY = re.compile(r"today([+-][0-9]{1,4})?")
Row = dict[str, str]


def write(path: Path, text: str) -> None:
    """UTF-8 with no byte order mark, which Power BI Desktop insists on. The new file is swapped in whole, never half written."""
    path.parent.mkdir(parents=True, exist_ok=True)
    new = path.with_name(path.name + ".new")
    try:
        new.write_text(text, encoding="utf-8", newline="\n")
        os.replace(new, path)
    finally:
        new.unlink(missing_ok=True)


def csv_path(table: str, folder: Path = DATA) -> Path:
    return folder / (table.lower().replace(" ", "_") + ".csv")


def read_csv(path: Path) -> list[Row]:
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def write_csv(path: Path, rows: list[Row]) -> None:
    text = io.StringIO()
    writer = csv.DictWriter(text, list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    write(path, text.getvalue())


def numbered(rows: list[Row]) -> list[Row]:
    """Access list rows with the row number Excel shows, where the headings are row 1."""
    return [{"Row": str(number), **row} for number, row in enumerate(rows, start=2)]


def read_tables(folder: Path = DATA) -> dict[str, list[Row]]:
    """Every table's rows, as text. The first column always says which row it is."""
    tables = {table: read_csv(csv_path(table, folder)) for table in TABLES}
    return {**tables, "Access list": numbered(tables["Access list"])}


def m_value(text: str) -> str:
    """One CSV value as Power Query writes it. 'today-3' becomes Day(-3), which is worked out at each refresh."""
    if text == "":
        return "null"
    if re.fullmatch("[0-9]+", text):
        return text
    if DATE.fullmatch(text):
        return "#date({}, {}, {})".format(*map(int, text.split("-")))
    if FROM_TODAY.fullmatch(text):
        return f"Day({int(text[5:] or 0)})"
    return '"' + text.replace('"', '""') + '"'


def with_rows(tmdl: str, rows: list[Row]) -> str:
    """The table's file with these rows between its two markers."""
    indent = "\t\t\t\t        "
    lines = ",\n".join(indent + "{" + ", ".join(map(m_value, row.values())) + "}" for row in rows)
    before, start, rest = tmdl.partition("// rows start\n")
    _, end, after = rest.partition(indent + "// rows end")
    if not (start and end):
        raise ValueError("the table's file has lost its rows start and rows end markers")
    return before + start + lines + "\n" + end + after


def put_rows(table: str, rows: list[Row], model: Path = MODEL) -> None:
    path = model / "tables" / f"{table}.tmdl"
    write(path, with_rows(path.read_text(encoding="utf-8"), rows))


def fingerprint(model: Path = MODEL) -> str:
    """One hash over every model file, so saved results can be tied to the model they came from."""
    digest = hashlib.sha256()
    for name, path in sorted((path.relative_to(model).as_posix(), path) for path in model.rglob("*.tmdl")):
        digest.update(f"{name}\n{path.read_text(encoding='utf-8')}\n".encode())
    return digest.hexdigest()
