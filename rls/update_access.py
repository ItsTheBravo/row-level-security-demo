"""Check a new access list, then put it in the model or refuse it.

    python -m rls.update_access new_list.csv

If anything is wrong it says what, changes nothing, and ends with exit code 1. The last good list stays in place.
"""
import csv
import re
import sys
from pathlib import Path

from rls.expected import irish_today, to_date
from rls.model import DATA, MODEL, Row, csv_path, numbered, put_rows, read_csv, write, write_csv

COLUMNS = ["Email", "Access Type", "Name", "Valid From", "Valid To", "Active"]
EMAIL = re.compile(r" *[\w.%+'#-]+@[\w-]+(\.[\w-]+)+ *")  # stray spaces and capitals are fine: the role ignores them
WRONG_COLUMNS = "The file must have these columns, in this order and with commas between them: " + ", ".join(COLUMNS) + "."


def mistakes(rows: list[Row], reps: list[Row]) -> list[str]:
    """Everything wrong with the list, in plain words."""
    if not rows:
        return ["The file has no rows, so nobody would see anything."]
    if any(list(row) != COLUMNS or None in row.values() for row in rows):
        return [WRONG_COLUMNS]
    names = {"Rep": {row["Rep"] for row in reps}, "Manager": {row["Manager"] for row in reps}, "Admin": {""}}
    names["Cover"] = names["Rep"]
    found, earlier = [], []
    for number, row in enumerate(rows, start=2):  # as Excel numbers them, with the headings in row 1
        kind, name, dates, problems = row["Access Type"], row["Name"], [], []
        if not row["Email"].strip():
            problems.append("Email is empty.")
        elif not EMAIL.fullmatch(row["Email"]):
            problems.append(f'"{row["Email"]}" isn\'t an email address.')
        if kind not in names:
            problems.append(f'"{kind}" isn\'t an access type. Use Rep, Cover, Manager or Admin.')
        elif kind == "Admin" and name:
            problems.append("an admin sees everything, so leave Name empty.")
        elif name not in names[kind]:
            problems.append(f'there\'s no {"manager" if kind == "Manager" else "rep"} called "{name}".')
        for column in ("Valid From", "Valid To"):
            try:
                dates.append(to_date(row[column], irish_today()))
            except ValueError:
                problems.append(f'{column} "{row[column]}" isn\'t a date. Use 2026-12-24, or a day such as today, today-3 or today+4.')
        if kind == "Cover" and not (row["Valid From"] and row["Valid To"]):
            problems.append("cover needs both Valid From and Valid To.")
        elif len(dates) == 2 and None not in dates and dates[1] < dates[0]:
            problems.append("Valid To is before Valid From.")
        if row["Active"] not in ("Yes", "No"):
            problems.append(f'Active must be Yes or No, not "{row["Active"]}".')
        if len(dates) == 2:
            who, (start, end), rest = (row["Email"].strip().lower(), kind, name), dates, list(row.values())[3:]
            for before, other, first, last, other_rest in earlier:
                apart = (end and first and end < first) or (start and last and last < start)  # no date means no limit
                if who == other and not apart:
                    problems.append(f"this is the same as row {before}." if rest == other_rest else f"row {before} already has this for some of the same days.")
                    break
            earlier.append((number, who, start, end, rest))
        found += [f"Row {number}: {problem}" for problem in problems]
    return found


def update(new_list: Path, data: Path = DATA, model: Path = MODEL) -> list[str]:
    """Put the list in the model if nothing is wrong with it. Returns what was wrong."""
    try:
        with new_list.open(encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file, strict=True)
            rows, headings = list(reader), reader.fieldnames
    except UnicodeDecodeError:
        return ["The file isn't UTF-8 text. In Excel, save it as CSV UTF-8."]
    except csv.Error:
        return ["The file isn't a proper CSV. Look for a quote mark that is never closed."]
    found = mistakes(rows, read_csv(csv_path("Reps", data))) if (headings or COLUMNS) == COLUMNS else [WRONG_COLUMNS]
    if not found:
        files = [csv_path("Access list", data), model / "tables" / "Access list.tmdl"]
        before = [file.read_bytes().decode() for file in files]
        try:
            write_csv(files[0], rows)
            put_rows("Access list", numbered(rows), model)
        except BaseException:  # even Ctrl+C: the list and the model must never disagree
            for file, old in zip(files, before):
                if file.read_bytes().decode() != old:
                    write(file, old)
            raise
    return found


def main() -> int:
    if len(sys.argv) != 2 or not Path(sys.argv[1]).is_file():
        print("Give it one CSV file:  python -m rls.update_access new_list.csv")
        return 2
    try:
        found = update(Path(sys.argv[1]))
    except OSError as error:
        print(f"NOT CHANGED. {Path(error.filename2 or error.filename).name} can't be used. If something has it open, close that and try again.")
        return 1
    if found:
        print("REFUSED. The last good access list is still in place.", *found, sep="\n")
        return 1
    print("ACCEPTED. The new access list is in the model. Open the report again, then refresh it.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
