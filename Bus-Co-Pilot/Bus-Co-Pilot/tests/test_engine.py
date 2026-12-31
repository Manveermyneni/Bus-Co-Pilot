import pandas as pd
import pytest

from fleet_engine.results import load_predictions
from route_engine.data import load_tables
from route_engine.kpis import compute_kpis, overlap_matrix
from route_engine.suggestions import Rules, build_suggestions


def test_kpis_by_hand():
    routes = pd.DataFrame({"route_id": ["A"], "length_km": [10]})
    trips = pd.DataFrame({"trip_id": [1, 2], "route_id": "A", "day": [1, 2], "delay_min": [5, 6], "seats": 50,
                          "boardings": [50, 50], "passenger_km": [100, 300], "cost_inr": [400, 400]})
    k = compute_kpis(trips, routes).iloc[0]
    assert (k.load_pct, k.on_time_pct, k.cost_per_pkm, k.trips_per_day) == (40, 50, 2, 1)


def test_overlap_is_directional():
    m = overlap_matrix(pd.DataFrame({"route_id": list("AABBBB"), "stop_id": list("xywxyz")}))
    assert m.loc["A", "B"] == 100 and m.loc["B", "A"] == 50


def test_finds_the_planted_problems():
    ids = {s.id for s in build_suggestions(load_tables())}
    assert ids == {"merge:S2:S1", "add-trips:S4:AM peak 07-10", "add-trips:S4:PM peak 16-20",
                   "trim-trips:S3:Night 20-23", "re-time:S6:PM peak 16-20"}


def test_merge_names_the_stop_that_loses_service():
    merge = build_suggestions(load_tables())[0]
    assert "Railway Station" in merge.check and merge.cost_change < 0


def test_strict_rules_give_no_suggestions():
    assert build_suggestions(load_tables(), Rules(merge_overlap=101, crowded=200, empty=0, late=0)) == []


@pytest.mark.parametrize("text,msg", [("bus_id,day\nB1,1", "missing"), ("bus_id,day,risk_score\nB1,1,140", "0 to 100"),
                                      ("bus_id,day,risk_score\nB1,1,.2\nB2,1,.9", "multiply"),
                                      ("bus_id,day,risk_score\nB1,1,20\nB1,1,90", "more than one")])
def test_bad_predictions_are_refused(tmp_path, text, msg):
    f = tmp_path / "p.csv"
    f.write_text(text)
    with pytest.raises(ValueError, match=msg):
        load_predictions(f)


def test_minimal_predictions_file_is_enough(tmp_path):
    f = tmp_path / "p.csv"
    f.write_text("bus_id,day,risk_score\nB1,1,20\nB2,1,90")
    assert load_predictions(f).bus_id.tolist() == ["B2", "B1"]
