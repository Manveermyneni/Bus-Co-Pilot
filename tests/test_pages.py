from pathlib import Path

from streamlit.testing.v1 import AppTest

import decisions
from route_engine.report import report

VIEWS = Path(__file__).resolve().parent.parent / "views"


def page(name):
    at = AppTest.from_file(str(VIEWS / name), default_timeout=30).run()
    assert not at.exception
    return at


def test_accept_then_reopen():
    at = page("route_insights.py")
    at.button(key="ok-merge:S2:S1").click().run()
    assert not at.exception and decisions.latest("route")["merge:S2:S1"]["decision"] == "Accepted"
    at.button(key="re-merge:S2:S1").click().run()
    assert not at.exception and at.button(key="ok-merge:S2:S1")


def test_every_slot_and_single_route():
    at = page("route_insights.py")
    for slot in at.selectbox[0].options:
        assert not at.selectbox[0].select(slot).run().exception
    assert not at.multiselect[0].select("S3").run().exception


def test_every_day_and_feedback():
    at = page("fleet_health.py")
    for day in (354, 337, 364):
        assert not at.selectbox[0].set_value(day).run().exception
    next(b for b in at.button if b.label == "False alarm").click().run()
    assert [d["decision"] for d in decisions.latest("bus").values()] == ["False alarm"]


def test_edit_and_reject_need_a_note_and_reach_the_report():
    at = page("route_insights.py")
    save = [b for b in at.button if b.label == "Save"]
    save[0].click().run()
    assert decisions.latest("route") == {} and at.error[0].value == "Write a short note first."
    at.text_area[0].input("Keep one trip via Railway Station")
    next(b for b in at.button if b.label == "Save").click().run()
    d = decisions.latest("route")["merge:S2:S1"]
    assert d["decision"] == "Accepted with edits"
    at.text_area[1].input("Crew not available")
    [b for b in at.button if b.label == "Save"][1].click().run()
    assert not at.exception
    assert sorted(x["decision"] for x in decisions.latest("route").values()) == ["Accepted with edits", "Rejected"]
    text = report([d])
    assert "Merge S2 into S1" in text and "Keep one trip via Railway Station" in text and "₹13,042" in text
