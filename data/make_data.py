"""Make the invented data: the CSVs in this folder, and the same rows inside the Power BI model.

Run  python data/make_data.py . The same seed always gives the same files.
The access list isn't made here. People edit that one, and rls/update_access.py checks it.
"""
import datetime as dt
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from rls.model import DATA, MODEL, csv_path, put_rows, read_tables, write_csv  # noqa: E402
from rls.update_access import update  # noqa: E402

SEED = 20260907
WEEKS = [dt.date(2026, 9, 7) + dt.timedelta(weeks=n) for n in range(12)]  # Mondays
NORTH, SOUTH = "Manager North", "Manager South"
REPS = {"Rep 01": (NORTH, 18), "Rep 02": (NORTH, 22), "Rep 03": (NORTH, 16),  # manager now, and how many stores
        "Rep 04": (SOUTH, 24), "Rep 05": (SOUTH, 19), "Rep 06": (SOUTH, 21)}
MOVED, OLD_MANAGER, MOVE_WEEK = "Rep 04", NORTH, WEEKS[6]  # this rep changed manager at the start of week 7
REMARKS = ["Asked for deliveries before noon.", "Display moved beside the tills.", "Closed for a refit until Monday.",
           "New owner, happy to take a second display.", "Shelf labels were missing.", "Ran out on Saturday.",
           "Wants fewer deliveries in winter.", "Use the side door, the car park is closed."]


def make_tables() -> dict[str, list[dict]]:
    rng = random.Random(SEED)
    owners = [rep for rep, (_, count) in REPS.items() for _ in range(count)]
    rng.shuffle(owners)
    stores = [{"Store Code": f"S{n:03}", "Store Name": f"Store {n:03}", "Rep": rep} for n, rep in enumerate(owners, 1)]

    planned = []  # every store gets a visit every fourth week, on a weekday
    for store in stores:
        for week in WEEKS[rng.randrange(4)::4]:
            planned.append((week + dt.timedelta(days=rng.randrange(5)), store["Store Code"], rng.randrange(15, 61, 5)))
    visits = [{"Visit ID": f"V{n:03}", "Visit Date": day, "Store Code": code, "Minutes": minutes}
              for n, (day, code, minutes) in enumerate(sorted(planned), 1)]

    weekly = []  # the manager is the one the rep had that week, not the one they have now
    for week in WEEKS:
        for rep, (manager, count) in REPS.items():
            weekly.append({"Result ID": f"R{len(weekly) + 1:02}", "Week Starting": week, "Rep": rep,
                           "Manager": OLD_MANAGER if rep == MOVED and week < MOVE_WEEK else manager,
                           "Sales": count * rng.randrange(150, 251)})

    codes = [store["Store Code"] for store in rng.sample(stores, 39)] + ["S999"]  # the last code is a typing mistake
    comments = [{"Comment ID": f"C{n:02}", "Store Code": code, "Comment": rng.choice(REMARKS)} for n, code in enumerate(codes, 1)]

    return {
        "Reps": [{"Rep": rep, "Manager": manager} for rep, (manager, _) in REPS.items()],
        "Stores": stores,
        "Visits": visits,
        "Weekly results": weekly,
        "Comments": comments,
        "Calendar": [{"Date": week + dt.timedelta(days=n), "Week Starting": week} for week in WEEKS for n in range(7)],
    }


def main(folder: Path = DATA, model: Path = MODEL) -> None:
    for table, rows in make_tables().items():
        write_csv(csv_path(table, folder), rows)
    if found := update(csv_path("Access list", folder), folder, model):  # it isn't made here, so it gets the same check as a new one
        raise SystemExit("\n".join(["data/access_list.csv has mistakes in it, so the model still has the last good one.", *found]))
    for table, rows in read_tables(folder).items():
        put_rows(table, rows, model)
        print(f"{table}: {len(rows)} rows")


if __name__ == "__main__":
    main()
