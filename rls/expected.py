"""What each person should see, worked out from the CSVs with the rules in the README.

This is the check on the role, so it is written separately and never reads the role.
"""
import datetime as dt
from zoneinfo import ZoneInfo

from rls.model import DATE, FROM_TODAY, Row


def irish_time(utc: dt.datetime) -> dt.datetime:
    """The time in Ireland, with no zone attached. The clock changes come from the standard time zone database."""
    return utc.replace(tzinfo=dt.timezone.utc).astimezone(ZoneInfo("Europe/Dublin")).replace(tzinfo=None)


def irish_today() -> dt.date:
    return irish_time(dt.datetime.now(dt.timezone.utc)).date()


def to_date(text: str, today: dt.date) -> dt.date | None:
    """A date such as 2026-12-24, or one counted from today: 'today', 'today-3', 'today+4'. Blank is no date."""
    if text == "":
        return None
    if FROM_TODAY.fullmatch(text):
        return today + dt.timedelta(days=int(text[5:] or 0))
    if DATE.fullmatch(text):
        return dt.date.fromisoformat(text)
    raise ValueError(f"{text} is not a date")


def why_not(row: Row, today: dt.date) -> str:
    """Why this row of the access list doesn't count today, or nothing if it does."""
    start, end = to_date(row["Valid From"], today), to_date(row["Valid To"], today)
    if row["Active"] != "Yes":
        return "switched off"
    if row["Access Type"] == "Cover" and not (start and end):
        return "cover needs both dates"
    if start and end and end < start:
        return "ends before it starts"
    if start and today < start:
        return f"starts on {start:%d %b %Y}"
    if end and today > end:
        return f"ended on {end:%d %b %Y}"
    return ""


def rows_for(email: str, access: list[Row], today: dt.date) -> list[Row]:
    """This person's rows in the access list that count today. A blank sign-in has none, even if an address is blank too."""
    me = email.strip().lower()
    return [row for row in access if me and row["Email"].strip().lower() == me and not why_not(row, today)]


def should_see(email: str, tables: dict[str, list[Row]], today: dt.date) -> dict[str, list[str]]:
    """For each table, the first column of every row this person should see."""
    mine = rows_for(email, tables["Access list"], today)
    is_admin = any(row["Access Type"] == "Admin" for row in mine)
    reps = {row["Name"] for row in mine if row["Access Type"] in ("Rep", "Cover")}
    managers = {row["Name"] for row in mine if row["Access Type"] == "Manager"}
    team = reps | {row["Rep"] for row in tables["Reps"] if row["Manager"] in managers}  # who reports to them now
    stores = {row["Store Code"] for row in tables["Stores"] if row["Rep"] in team}
    allowed = {
        "Reps": lambda row: row["Rep"] in team,
        "Stores": lambda row: row["Store Code"] in stores,
        "Visits": lambda row: row["Store Code"] in stores,
        "Comments": lambda row: row["Store Code"] in stores,
        "Weekly results": lambda row: row["Rep"] in reps or row["Manager"] in managers,  # the manager on the row
        "Access list": lambda row: row in mine,
        "Calendar": lambda row: True,
    }
    return {table: [next(iter(row.values())) for row in rows if is_admin or allowed[table](row)]
            for table, rows in tables.items()}
