"""The model's files: the same rows as the CSVs, nothing to set up, and saved the way Power BI Desktop needs."""
import re
import shutil

from data import make_data
from rls.model import DATA, MODEL, ROOT, TABLES, csv_path, m_value


def test_the_same_seed_gives_the_files_in_the_repo(tmp_path):
    model = shutil.copytree(MODEL, tmp_path / "definition")
    shutil.copy(csv_path("Access list"), tmp_path)
    make_data.main(tmp_path, model)
    for table in TABLES:
        assert csv_path(table, tmp_path).read_bytes() == csv_path(table, DATA).read_bytes(), table
        assert (model / "tables" / f"{table}.tmdl").read_bytes() == (MODEL / "tables" / f"{table}.tmdl").read_bytes(), table


def test_csv_values_become_power_query_values():
    assert m_value("") == "null"
    assert m_value("25") == "25"
    assert m_value("2026-09-07") == "#date(2026, 9, 7)"
    assert [m_value(day) for day in ("today", "today-3", "today+4")] == ["Day(0)", "Day(-3)", "Day(4)"]
    assert m_value('Asked for "more"') == '"Asked for ""more"""'
    assert m_value("20261224x") == '"20261224x"'


def test_the_model_reads_no_files_and_has_no_paths():
    text = "\n".join(path.read_text(encoding="utf-8") for path in MODEL.rglob("*.tmdl"))
    assert not re.findall(r"\b(?:File|Folder|Csv|Excel|Web|Sql|Odbc|SharePoint)\.\w+|[A-Z]:\\|/Users/", text)


def test_the_report_only_uses_names_the_model_has():
    model = {path.stem: path.read_text(encoding="utf-8") for path in (MODEL / "tables").glob("*.tmdl")}
    visuals = "".join(path.read_text(encoding="utf-8") for path in (ROOT / "powerbi").rglob("visual.json"))
    used = re.findall(r'"Entity": "([^"]+)"\s*\}\s*\},\s*"Property": "([^"]+)"', visuals)
    assert len(used) == visuals.count('"queryRef"') > 10
    for table, name in used:
        assert re.search(rf"^\t(?:column|measure) '?{name}'?(?: =|$)", model[table], re.M), f"{table}[{name}]"


def test_power_bi_files_have_no_byte_order_mark():
    files = [path for path in (ROOT / "powerbi").rglob("*") if path.is_file() and ".pbi" not in path.parts]
    assert len(files) > 20
    for path in files:
        assert not path.read_bytes().startswith((b"\xef\xbb\xbf", b"\xff\xfe")), path.name
