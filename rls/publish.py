"""Turn the saved engine results into docs/index.html and the results section of the README.

    python -m rls.publish
"""
import datetime as dt
import json
from pathlib import Path

from rls.expected import to_date, why_not
from rls.model import RESULTS, ROOT, write
from rls.people import MOMENTS, ONE_STORE, PEOPLE, clock_faults, questions, tables_tested, wrong

PAGE, README, PICTURE = ROOT / "docs" / "index.html", ROOT / "README.md", ROOT / "docs" / "img" / "who-sees-what.png"
START, END = "<!-- results:start -->\n", "<!-- results:end -->"
NOT_RUN = "The engine test hasn't been run yet, so there are no results to show.\n"


def load() -> dict | None:
    """The saved results, or None if the engine test hasn't been run."""
    if not RESULTS.is_file():
        return None
    results = json.loads(RESULTS.read_text(encoding="utf-8"))
    results["people"] = {person: {what: rows.split(", ") if rows else [] for what, rows in answers.items()}
                         for person, answers in results["people"].items()}
    return results


def break_rows(results: dict) -> list[list]:
    """For each rule that was broken: how many people saw a difference, rows too many, rows missing, and what noticed."""
    noticed = {"people_check": "Yes", "clock_check": "Only the clock check", "blank_check": "Only the blank sign-in check"}
    return [[broken["broke"], len(broken["who"]), broken["too_many"], broken["missing"],
             next((words for check, words in noticed.items() if broken[check]), "No")] for broken in results["breaks"]]


def code_result(answers: dict) -> str:
    """What a rep got when they asked for the model's own code. It only means something if the question works with no role on."""
    if not answers["no_role"]["stores"]:
        return "didn't work even with no role on, so it shows nothing"
    return "was refused" if answers["rep"]["error"] else f"gave them the rows of {answers['rep']['stores']} of the {answers['no_role']['stores']} stores"


def readme_results(results: dict | None) -> str:
    if results is None:
        return NOT_RUN
    tables, ran = tables_tested(), dt.date.fromisoformat(results["run_on"])
    people, breaks, columns = results["people"], break_rows(results), ["Stores", "Visits", "Weekly results", "Comments", "Access list"]
    faults = wrong(people, questions(ran)[1])
    tries = [what in faults.get(person, []) for person, answers in people.items() if ONE_STORE in answers  # an admin has nothing to get round
             for what in answers if what not in tables]
    showed = [row for row in breaks if row[1]]
    asked = ". ".join(f"`{way}` {code_result(answers)}" for way, answers in results["code"].items())
    lines = [
        *([f"![The page with the manager of the North region picked]({PICTURE.relative_to(ROOT).as_posix()})", ""] if PICTURE.is_file() else []),
        "`docs/index.html` is one static page with no outside requests. Pick a person and it shows what they see, and why. "
        "Its numbers, and the ones below, are read from `results/engine_results.json`. "
        f"They come from a run on {ran:%d %B %Y} in Power BI Desktop's engine, version {results['engine_version']}.",
        "",
        f"- **{len(people) - len(faults)} of {len(people)} people saw exactly the rows they should**, in every table.",
        f"- Everyone but the admin tried to get round the role, {len(tries)} times in all. {sum(tries)} of those tries showed a row it shouldn't.",
        f"- A rep also asked for the model's own Power Query code, which has every row of this demo in it. {asked}.",
        f"- For a blank sign-in, the role's own formula matched {results['blank_sign_in']} of the {len(tables['Access list'])} rows in the access list. "
        "One of those rows has a blank address.",
        f"- The date in Ireland was right at {len(MOMENTS) - len(clock_faults(results['clock']))} of {len(MOMENTS)} test moments.",
        f"- I broke {len(breaks)} rules on purpose, one at a time. {len(showed)} changed what someone saw, and the tests noticed "
        f"{sum(row[-1] == 'Yes' for row in showed)} of those {len(showed)}. The rest changed nothing these people see, so I don't count them.",
        "",
        "| Rows each person saw | " + " | ".join(columns) + " |",
        "|---|" + "---:|" * len(columns),
        *(f"| {PEOPLE[person]} | " + " | ".join(str(len(answers[table])) for table in columns) + " |" for person, answers in people.items()),
        "| **All the rows there are** | " + " | ".join(f"**{len(tables[table])}**" for table in columns) + " |",
        "",
        "| The rule I broke | People who saw a difference | Rows too many | Rows missing | Did the tests notice? |",
        "|---|---:|---:|---:|---|",
        *("| " + " | ".join(map(str, row)) + " |" for row in breaks),
    ]
    return "\n".join(lines) + "\n"


def page(results: dict) -> str:
    """The page, with the results and the tables they are about inside it."""
    tables, ran = tables_tested(), dt.date.fromisoformat(results["run_on"])
    for row in tables["Access list"]:
        row["Why not"] = why_not(row, ran)
        row.update({column: f"{to_date(row[column], ran):%d %b %Y}" for column in ("Valid From", "Valid To") if row[column]})
    data = {"ran": f"{ran:%d %B %Y}", "who": PEOPLE, "tables": tables, "people": results["people"], "breaks": break_rows(results)}
    template = Path(__file__).with_name("page.html").read_text(encoding="utf-8")
    return template.replace("DATA_GOES_HERE", json.dumps(data, separators=(",", ":")).replace("</", "<\\/"))


def with_results(readme: str, results: dict | None) -> str:
    before, rest = readme.split(START)
    return before + START + readme_results(results) + END + rest.split(END)[1]


def main() -> None:
    results = load()
    write(README, with_results(README.read_text(encoding="utf-8"), results))
    if results:
        write(PAGE, page(results))
    print("Updated README.md and docs/index.html." if results else NOT_RUN.strip())


if __name__ == "__main__":
    main()
