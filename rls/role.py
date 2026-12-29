"""The role: one shared part, then one rule for each table that needs its own.

Run  python -m rls.role  to write the role into the model.
"""
import re
from pathlib import Path

from rls.model import MODEL, write

ROLE = "Field team"
OPEN_TABLES = ["Calendar"]  # everyone may see these: it only holds dates

# Stores and Visits have no rule here. They are linked to Reps, so the rule on Reps filters them too.
RULES = {
    "Reps": "RETURN IsAdmin || Reps[Rep] IN MyReps || Reps[Manager] IN MyTeams",
    "Weekly results": "RETURN IsAdmin || 'Weekly results'[Rep] IN MyReps || 'Weekly results'[Manager] IN MyTeams",
    "Comments": """VAR StoreRep = LOOKUPVALUE ( Stores[Rep], Stores[Store Code], Comments[Store Code] )
RETURN IsAdmin || StoreRep IN MyReps || LOOKUPVALUE ( Reps[Manager], Reps[Rep], StoreRep ) IN MyTeams""",
    "Access list": "RETURN IsAdmin || 'Access list'[Row] IN SELECTCOLUMNS ( MyRows, \"Row\", 'Access list'[Row] )",
}

SHARED = (Path(__file__).parent / "shared.dax").read_text(encoding="utf-8")
ROLE_FILE = Path("roles", f"{ROLE}.tmdl")


def role_text() -> str:
    """The whole role file."""
    text = ("/// Everyone is given this one role. Made by rls/role.py from rls/shared.dax: change it there, not here.\n"
            f"role '{ROLE}'\n\tmodelPermission: read\n")
    for table, own_part in RULES.items():
        lines = "".join(f"\t\t\t{line}\n" for line in (SHARED + own_part).splitlines())
        text += f"\n\ttablePermission '{table}' =\n{lines}"
    return text


def rules_in(model: Path = MODEL) -> dict[str, str]:
    """Each table's rule, as the role file really has it."""
    text = (model / ROLE_FILE).read_text(encoding="utf-8")
    found = re.findall(r"^\ttablePermission '(.+)' =\n((?:\t\t\t.*\n)+)", text, re.M)
    return {table: body.replace("\t\t\t", "").rstrip("\n") for table, body in found}


def unsecured_tables(model: Path = MODEL) -> list[str]:
    """Tables with no rule, no link to a table that has one, and no place on the open list."""
    tables = {path.stem for path in (model / "tables").glob("*.tmdl")}
    # Only a plain link counts. One with any other setting, such as isActive: false, may not carry the rule.
    links = re.findall(r"^relationship .+\n\tfromColumn: ('[^']+'|\w+)\..+\n\ttoColumn: ('[^']+'|\w+)\..+\n(?!\t)",
                       (model / "relationships.tmdl").read_text(encoding="utf-8"), re.M)
    secured = set(rules_in(model))
    for _ in links:  # a rule on the "one" side reaches the "many" side, and on from there
        secured |= {many.strip("'") for many, one in links if one.strip("'") in secured}
    return sorted(tables - secured - set(OPEN_TABLES))


if __name__ == "__main__":
    write(MODEL / ROLE_FILE, role_text())
    print(f"Wrote the role '{ROLE}' with {len(RULES)} rules.")
