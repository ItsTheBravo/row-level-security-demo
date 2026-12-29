# Row-level security demo: one Power BI report, and each person sees only their own stores

[![CI](https://github.com/ItsTheBravo/row-level-security-demo/actions/workflows/ci.yml/badge.svg)](https://github.com/ItsTheBravo/row-level-security-demo/actions/workflows/ci.yml)

**How can a whole sales team share one Power BI report when each person may only see their own stores? And how do you know it works?**

This is one small answer: a Power BI project with one security role, and a test that asks its engine questions as different people. The company, people, stores and figures are all invented.

## The part that's easy to miss

Filtering the table of reps isn't enough. The filter only reaches tables that are linked to it. Here that covers Stores and Visits, but not these three:

- **Weekly results** has the rep and manager as text, because each row keeps the manager the rep had that week.
- **Comments** was never linked to anything.
- **The access list** says who may see what. It is hidden, but hiding a table doesn't protect it.

Without their own rules, everyone could read all three in full. So every table must have a rule, be on the many side of a link to a table that has one, or be on a short list of open tables. Here that list is just the calendar. A test fails if a table is missed.

## Who sees what

| Person | Stores, visits and comments | Weekly results |
|---|---|---|
| A rep | Their own | Their own |
| A rep covering a colleague | Theirs, plus all of the colleague's, on every day from Valid From to Valid To | The same |
| A manager | Those of the reps who report to them now | Only the rows that name them as manager |
| An admin | Everything | Everything |
| Anyone else, or someone whose rows are all switched off | Nothing | Nothing |

When a rep moves, the old manager keeps the weeks that name them, and the new manager starts from the move. They never both see the same week, unless one of them is also covering that rep. Cover with a missing date, or that ends before it starts, gives nothing. A blank sign-in never matches anyone, even if an address in the list is blank too. Each person also sees their own live rows in the access list.

## Results

<!-- results:start -->
![The page with the manager of the North region picked](docs/img/who-sees-what.png)

`docs/index.html` is one static page with no outside requests. Pick a person and it shows what they see, and why. Its numbers, and the ones below, are read from `results/engine_results.json`. They come from a run on 29 December 2026 in Power BI Desktop's engine, version 17.0.103.16.

- **19 of 19 people saw exactly the rows they should**, in every table.
- Everyone but the admin tried to get round the role, 126 times in all. 0 of those tries showed a row it shouldn't.
- A rep also asked for the model's own Power Query code, which has every row of this demo in it. `INFO.PARTITIONS ()` was refused. `$SYSTEM.TMSCHEMA_PARTITIONS` was refused.
- For a blank sign-in, the role's own formula matched 0 of the 23 rows in the access list. One of those rows has a blank address.
- The date in Ireland was right at 18 of 18 test moments.
- I broke 13 rules on purpose, one at a time. 11 changed what someone saw, and the tests noticed 11 of those 11. The rest changed nothing these people see, so I don't count them.

| Rows each person saw | Stores | Visits | Weekly results | Comments | Access list |
|---|---:|---:|---:|---:|---:|
| A rep | 18 | 54 | 12 | 7 | 1 |
| A rep who is covering a colleague | 38 | 114 | 24 | 14 | 2 |
| A rep whose cover ended yesterday | 16 | 48 | 12 | 7 | 1 |
| A rep who moved to another manager in week 7 | 24 | 72 | 12 | 4 | 1 |
| A rep whose address is in the list in capitals, after a space | 19 | 57 | 12 | 6 | 1 |
| A rep whose cover starts tomorrow | 21 | 63 | 12 | 8 | 1 |
| A relief rep on the first day of cover | 21 | 63 | 12 | 8 | 1 |
| A relief rep on the last day of cover | 18 | 54 | 12 | 7 | 1 |
| The manager of the North region | 56 | 168 | 42 | 21 | 1 |
| The manager of the South region | 64 | 192 | 30 | 18 | 1 |
| A second manager of the South region, who is covering a rep in the North | 82 | 246 | 42 | 25 | 2 |
| A manager whose access starts tomorrow | 0 | 0 | 0 | 0 | 0 |
| An admin | 120 | 360 | 72 | 40 | 23 |
| An admin whose access ended yesterday | 0 | 0 | 0 | 0 | 0 |
| Someone who left, so their row is switched off | 0 | 0 | 0 | 0 | 0 |
| Someone who isn't in the list | 0 | 0 | 0 | 0 | 0 |
| Someone whose cover has no start date | 0 | 0 | 0 | 0 | 0 |
| Someone whose cover has no end date | 0 | 0 | 0 | 0 | 0 |
| Someone whose cover ends before it starts | 0 | 0 | 0 | 0 | 0 |
| **All the rows there are** | **120** | **360** | **72** | **40** | **23** |

| The rule I broke | People who saw a difference | Rows too many | Rows missing | Did the tests notice? |
|---|---:|---:|---:|---|
| End dates are ignored | 2 | 714 | 0 | Yes |
| Start dates are ignored | 2 | 387 | 0 | Yes |
| Cover counts without a start date | 1 | 109 | 0 | Yes |
| Cover counts with either date missing | 2 | 218 | 0 | Yes |
| End dates only count for cover, so an admin's access never ends | 1 | 621 | 0 | Yes |
| Rows that are switched off still count | 1 | 96 | 0 | Yes |
| An address with a stray space doesn't count | 1 | 0 | 96 | Yes |
| A blank sign-in matches a blank address | 0 | 0 | 0 | Only the blank sign-in check |
| Someone with no live row sees everything | 7 | 4347 | 0 | Yes |
| Weekly results go to the rep's manager now, not the one on the row | 3 | 12 | 6 | Yes |
| Comments has no rule | 18 | 595 | 0 | Yes |
| The access list has no rule | 18 | 401 | 0 | Yes |
| Today is taken from UTC, which is the same as Irish time in winter | 0 | 0 | 0 | Only the clock check |
<!-- results:end -->

## How it works

- **One role, written once.** `rls/shared.dax` finds the signed-in person's rows in the access list that count today. `rls/role.py` puts it at the start of every rule, and a test checks that every copy is the same.
- **Today means today in Ireland.** Power BI's servers run on UTC, so for an hour after midnight in summer they are still on yesterday. The role works out Irish time, and the engine test checks it around midnight and both clock changes.
- **A second opinion.** `rls/expected.py` has the same rules in plain Python. It works from the CSVs in `data/` and never reads the role.
- **Asked in the real engine.** `rls/engine_test.py` signs in to the engine inside Power BI Desktop as each person and compares every table with the second opinion. It also tries to get round the role. Each of those questions is asked with no role on first, to show that it works. For this test only, it adds four rows that the checker below would refuse: cover with no start date, cover with no end date, cover that ends before it starts, and an admin with a blank address. For a blank sign-in, it runs the role's own formula with a blank in place of the address.
- **Asked for the code too.** This demo's rows sit in its Power Query code, so anyone who can read that code can read every row. The test asks for it as a rep, and records the answer whatever it is.
- **Broken on purpose.** The same test then breaks one rule at a time in a copy of the role, and asks everything again to see whether it notices. All of that happens in Desktop's memory. The role and the files never change.
- **Results can't go stale.** They are saved with a fingerprint of the model's files. If the model changes and the test isn't run again, CI fails.
- **A bad access list is refused.** `rls/update_access.py` checks a new list first. If anything is wrong, it says what, and the last good list stays in place:

<!-- refused:start -->
```text
REFUSED. The last good access list is still in place.
Row 3: cover needs both Valid From and Valid To.
Row 4: there's no rep called "Rep O3".
Row 5: "Boss" isn't an access type. Use Rep, Cover, Manager or Admin.
Row 6: Valid To is before Valid From.
Row 7: this is the same as row 2.
Row 8: Email is empty.
```
<!-- refused:end -->

## Run it

Needs Python 3.11 or later. No account or key. On Windows, use `py -m venv .venv` and `.venv\Scripts\activate` instead.

```bash
git clone https://github.com/ItsTheBravo/row-level-security-demo.git
cd row-level-security-demo
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python data/make_data.py
python -m rls.role
python -m rls.update_access data/access_list.csv
python -m rls.update_access examples/access_list_with_mistakes.csv
python -m rls.publish
pytest
```

The second `update_access` is meant to be refused.

The engine test needs Windows and Power BI Desktop. Open `powerbi/FieldSalesDemo.pbip` from File Explorer and wait for it to load. Then run:

```bash
python -m rls.engine_test
python -m rls.publish
```

It only talks to the Desktop that was opened with that file, and refuses if there isn't one. When it ends, or you stop it with Ctrl+C, it puts everything in Desktop's memory back. Close Desktop without saving.

## Try it by hand

1. Open `powerbi/FieldSalesDemo.pbip` in Power BI Desktop and select **Refresh**. The data is inside the file, so there is nothing to set up.
2. Select **Modeling**, then **View as**. Tick **Other user** and type an address, such as `rep02@example.com` or `manager.north@example.com`. Tick **Field team** too, and select **OK**.
3. The page should now show only what the table under "Who sees what" gives that person.

## What it can't do

- **It limits what queries return, not the file.** Anyone with the project files can see everything, because the data is inside them. So can anyone with edit rights in a Power BI workspace: its admins, members and contributors. Row-level security only limits people who can view but not edit.
- **The engine test uses Power BI Desktop, not the Power BI service.**
- **Cover is per day.** It can't start or stop at a set time.
- **A new access list needs a refresh.** Here the list is inside the project, so open the file again first, or publish it again. Cover still starts and ends on its own dates without a refresh.
- **It hides rows, not columns.** It also limits totals: "share of all sales" would be a share of what that person can see.
- **Dates such as `today-3` are only for the demo.** They keep the examples fresh each time you refresh. A real list would use real dates, which the checker also accepts.

MIT licence. I designed this and set the rules; AI coding agents wrote the code.
