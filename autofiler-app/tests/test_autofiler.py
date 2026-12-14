import os

import pytest

from autofiler import index, mover, reader
from autofiler import settings as st
from autofiler.model import Item, Model
from autofiler.textutil import name_tokens, stem_key

PROJECTS = {
    "IMCC Siwan": [("Siwan_ANC_register_Oct.txt", "ANC register pregnant women ASHA Siwan block LMP EDD"),
                   ("Siwan_ANC_register_Sep.txt", "ANC register pregnant women ASHA Siwan block haemoglobin"),
                   ("ASHA incentive claims.txt", "ASHA incentive payment claims Siwan district"),
                   ("HRP line list.txt", "high risk pregnancy line list Siwan referral")],
    "EAG Course": [("Week3 agents notes.txt", "agent tool calling planner memory LLM course"),
                   ("Week4 RAG assignment.txt", "retrieval augmented generation embeddings vector course assignment"),
                   ("EAG session 5 slides.txt", "MCP server agents course session slides")],
    os.path.join("Finance", "Invoices"): [("Invoice_Airtel_Sep.txt", "invoice amount due GST broadband bill"),
                                         ("Invoice_Jio_Oct.txt", "invoice amount GST mobile bill payment"),
                                         ("Electricity bill Aug.txt", "electricity bill units amount due")],
}


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTOFILER_HOME", str(tmp_path / "home"))
    root = tmp_path / "Projects"
    for folder, files in PROJECTS.items():
        d = root / folder
        d.mkdir(parents=True)
        for name, text in files:
            (d / name).write_text(text, encoding="utf-8")
    inbox = tmp_path / "Downloads"
    inbox.mkdir()
    cfg = dict(st.DEFAULTS, inboxes=[str(inbox)], roots=[str(root)])
    st.save(cfg)
    con = index.connect()
    res = index.build(con, st.load())
    return {"root": root, "inbox": inbox, "con": con, "cfg": st.load(), "res": res}


def test_tokens():
    assert name_tokens("Siwan_ANC_Register-Nov2026 (1).xlsx") == ["siwan", "anc", "register"]
    assert stem_key("HMIS_Report_Nov_2026.xlsx") == "hmis report"
    assert "सिवान" in name_tokens("सिवान रिपोर्ट.pdf")


def test_index_counts(env):
    assert env["res"]["folders"] == 4  # IMCC Siwan, EAG Course, Finance, Finance/Invoices
    assert env["res"]["files"] == 10


def test_suggest_by_name_and_content(env):
    m = Model(env["con"])
    f = env["inbox"] / "Siwan_ANC_register_Nov.txt"
    f.write_text("ANC register Siwan pregnant women", encoding="utf-8")
    r = m.score(Item.from_path(str(f)))
    assert r["suggestions"][0]["rel"] == "IMCC Siwan"
    assert r["band"] in ("Sure", "Maybe")
    g = env["inbox"] / "download (3).txt"
    g.write_text("retrieval embeddings assignment for the agents course", encoding="utf-8")
    r2 = m.score(Item.from_path(str(g)))
    assert r2["suggestions"][0]["rel"] == "EAG Course"
    assert any("words inside" in x for x in r2["suggestions"][0]["reasons"])


def test_folder_name_match_without_content(env):
    m = Model(env["con"])
    f = env["inbox"] / "invoices_bsnl.txt"
    f.write_text("", encoding="utf-8")
    r = m.score(Item.from_path(str(f)))
    assert r["suggestions"][0]["rel"] == os.path.join("Finance", "Invoices")


def test_move_undo_and_learning(env):
    con = env["con"]
    m = Model(con)
    target = str(env["root"] / "EAG Course")
    for k in range(3):
        f = env["inbox"] / f"zz_misc_{k}.txt"
        f.write_text("nothing useful", encoding="utf-8")
        res = mover.move(con, str(f), target)
        assert os.path.exists(res["dst"]) and not f.exists()
    m.reload()
    f = env["inbox"] / "zz_misc_9.txt"
    f.write_text("nothing useful", encoding="utf-8")
    r = m.score(Item.from_path(str(f)))
    assert r["suggestions"][0]["rel"] == "EAG Course"
    assert "you filed files like this here" in r["suggestions"][0]["reasons"][0]
    # name clash gets (2), undo returns the file
    (env["inbox"] / "Week3 agents notes.txt").write_text("dup", encoding="utf-8")
    res = mover.move(con, str(env["inbox"] / "Week3 agents notes.txt"), target)
    assert res["dst"].endswith("Week3 agents notes (2).txt")
    back = mover.undo(con)
    assert back[0]["ok"] and (env["inbox"] / "Week3 agents notes.txt").exists()
    assert len(mover.history(con)) == 4


def test_partial_download_not_moved(env):
    f = env["inbox"] / "big.zip.crdownload"
    f.write_text("x")
    with pytest.raises(mover.MoveError):
        mover.move(env["con"], str(f), str(env["root"] / "EAG Course"))
    assert str(f) not in index.inbox_files(env["cfg"])


def test_inbox_excluded_from_targets(env, tmp_path):
    cfg = dict(env["cfg"], roots=[str(tmp_path)])
    res = index.build(env["con"], cfg)
    m = Model(env["con"])
    assert not any(p.endswith("Downloads") for p in m.folders)
    assert res["folders"] >= 4


def test_selftest_runs(env):
    r = Model(env["con"]).self_test(sample=20)
    assert r["tested"] == 10 and r["top3"] >= 70


def test_incremental_reindex(env):
    res = index.build(env["con"], env["cfg"])
    assert res["changed"] == 0
    (env["root"] / "EAG Course" / "new.txt").write_text("course", encoding="utf-8")
    assert index.build(env["con"], env["cfg"])["changed"] == 1


def test_reader_office(tmp_path):
    docx = pytest.importorskip("docx")
    d = docx.Document()
    d.add_paragraph("Siwan block ANC review meeting")
    p = tmp_path / "a.docx"
    d.save(p)
    assert "Siwan block" in reader.read_text(str(p))
    openpyxl = pytest.importorskip("openpyxl")
    wb = openpyxl.Workbook()
    wb.active.title = "ASHA list"
    wb.active["A1"] = "Village name"
    q = tmp_path / "b.xlsx"
    wb.save(q)
    t = reader.read_text(str(q))
    assert "Village name" in t and "ASHA list" in t


def test_window_api_flow(env):
    import time as _t
    from autofiler.webui import Api
    api = Api()
    f = env["inbox"] / "Siwan_ANC_register_Dec.txt"
    f.write_text("ANC register Siwan pregnant women", encoding="utf-8")
    assert api.start_suggest()["ok"]
    for _ in range(100):
        if not api.status()["busy"]:
            break
        _t.sleep(0.05)
    res = api.results_list()
    assert res and res[0]["suggestions"][0]["rel"] == "IMCC Siwan"
    out = api.accept(res[0]["path"], res[0]["suggestions"][0]["folder"], 0)
    assert out["ok"] and not f.exists()
    assert api.undo(out["id"], None)[0]["ok"] and f.exists()
    assert api.init()["indexed_files"] == 10


def test_new_folder_ideas(env):
    from autofiler.model import new_folder_ideas
    m = Model(env["con"])
    for n in ("MEDHA_Film_v2.mp4", "MEDHA_Audio_Test.mp3", "MEDHA Cinematic Final.mp4", "Tarang_BRD.docx", "random.bin",
              "FutureLabs_WO003.docx", "FutureLabs_Addendum.docx", "KEF_FutureLabs_Signed.pdf"):
        (env["inbox"] / n).write_bytes(b"")
    res = [m.score(Item.from_path(p)) for p in index.inbox_files(env["cfg"])]
    groups = new_folder_ideas(res, m)
    assert groups["medha"] == {"name": "MEDHA", "count": 3}
    assert groups["futurelabs"] == {"name": "FutureLabs", "count": 3}
    assert sum(1 for r in res if r.get("group")) == 6


def test_create_group_moves_all(env, tmp_path):
    import time as _t
    from autofiler.webui import Api
    for n in ("MEDHA_a.mp4", "MEDHA_b.mp4", "MEDHA_c.mp4"):
        (env["inbox"] / n).write_bytes(b"")
    api = Api()
    api.start_suggest()
    while api.status()["busy"]:
        _t.sleep(0.05)
    out = api.create_group("MEDHA", str(env["root"]))
    assert out["moved"] == 3 and len(os.listdir(env["root"] / "MEDHA")) == 3
    assert all(x["ok"] for x in api.undo(None, out["batch"]))
    assert len(list(env["inbox"].glob("MEDHA_*"))) == 3


def _suggest(api):
    import time as _t
    api.start_suggest()
    while api.status()["busy"]:
        _t.sleep(0.05)
    assert not api.status()["error"], api.status()["error"]


def test_apply_group_to_existing_folder(env):
    from autofiler.webui import Api
    for n in ("MEDHA_a.mp4", "MEDHA_b.mp4", "MEDHA_c.mp4", "MEDHA_d.mp4"):
        (env["inbox"] / n).write_bytes(n.encode())
    api = Api()
    _suggest(api)
    target = str(env["root"] / "EAG Course")
    first = next(r for r in api.results_list() if r["name"] == "MEDHA_a.mp4")
    assert api.accept(first["path"], target, -1)["ok"]
    assert api.group_left("MEDHA") == 3
    out = api.apply_group("MEDHA", target)
    assert out["moved"] == 3 and api.group_left("MEDHA") == 0
    assert len(list((env["root"] / "EAG Course").glob("MEDHA_*"))) == 4


def test_duplicates_with_other_names(env):
    from autofiler import dupes
    from autofiler.webui import Api
    (env["inbox"] / "ASHA claims (1).txt").write_text("ASHA incentive payment claims Siwan district", encoding="utf-8")
    (env["inbox"] / "report_final.pdf").write_bytes(b"%PDF same bytes")
    (env["inbox"] / "report_final (1).pdf").write_bytes(b"%PDF same bytes")
    (env["inbox"] / "other.pdf").write_bytes(b"%PDF diff bytes")
    found = dupes.find(env["con"], index.inbox_files(env["cfg"]))
    names = {os.path.basename(k): [os.path.basename(x) for x in v] for k, v in found.items()}
    assert names["ASHA claims (1).txt"] == ["ASHA incentive claims.txt"]  # already filed in a project
    assert names["report_final.pdf"] == ["report_final (1).pdf"]
    assert "other.pdf" not in names
    api = Api()
    _suggest(api)
    spare = {r["name"] for r in api.results_list() if r.get("spare")}
    assert spare == {"ASHA claims (1).txt", "report_final (1).pdf"}
    out = api.move_spares()
    assert out["moved"] == 2 and (env["inbox"] / "report_final.pdf").exists()
    assert len(os.listdir(env["inbox"] / "Duplicates (AutoFiler)")) == 2
    assert all(x["ok"] for x in api.undo(None, out["batch"]))


def test_deep_folders_and_drive_root(env, tmp_path):
    deep = env["root"] / "A" / "B" / "C" / "D" / "Siwan Deep Five"
    deep.mkdir(parents=True)
    for k in range(3):
        (deep / f"zeta_plan_{k}.txt").write_text("zeta plan", encoding="utf-8")
    (env["root"] / "Windows" / "System32").mkdir(parents=True)
    (env["root"] / "Windows" / "System32" / "zeta_plan.dll").write_text("x")
    cfg = dict(env["cfg"], max_depth=5)
    index.build(env["con"], cfg)
    m = Model(env["con"])
    assert any(p.endswith("Siwan Deep Five") for p in m.folders)
    assert not any("Windows" in p for p in m.folders)
    f = env["inbox"] / "zeta_plan_9.txt"
    f.write_text("zeta plan", encoding="utf-8")
    assert m.score(Item.from_path(str(f)))["suggestions"][0]["folder"].endswith("Siwan Deep Five")
