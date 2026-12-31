import pytest
from fastapi.testclient import TestClient

import decisions
from route_engine.osm_plan import Graph, buses_needed, line_km, pieces, shared_road
from scripts.make_osm_plan import join_parts
from server import app

api = TestClient(app)


def test_only_real_routes_and_three_groups():
    net = api.get("/api/routes").json()
    assert {r["route_id"] for r in net["routes"]} == {"5G", "16RR", "345", "GNT"}
    assert {p["group"] for p in net["places"]} == {"route", "stop", "none"} == set(net["road_km"])
    assert all(p["stop_km"] >= 1 and p["route_km"] >= .5 for p in net["places"] if p["group"] == "none")


def test_suggestions_never_count_a_place_twice_and_fit_their_limits():
    found = api.get("/api/suggestions").json()
    group = {(p["lat"], p["lon"]): p["group"] for p in api.get("/api/routes").json()["places"]}
    assert {s["kind"] for s in found} == {"Add a stop", "Extend", "New route"}
    seen = [(lat, lon) for s in found for _, lat, lon in s["places"]]
    assert len(seen) == len(set(seen)) and len({s["id"] for s in found}) == len(found)
    for s in found:
        want = "route" if s["kind"] == "Add a stop" else "none"
        assert all(group[lat, lon] == want for _, lat, lon in s["places"])
        if s["path"]:
            assert line_km(s["path"]) <= (6 if s["kind"] == "Extend" else 20) and len(s["places"]) >= 3


def test_extensions_do_not_double_back():
    routes = {r["route_id"]: r for r in api.get("/api/routes").json()["routes"]}
    for s in api.get("/api/suggestions").json():
        if s["kind"] == "Extend":
            assert shared_road({"lines": [s["path"]]}, routes[s["routes"][0]]) <= 10


def test_decision_flow_and_report():
    first = api.get("/api/suggestions").json()[0]
    post = lambda **b: api.post("/api/decisions/route", json={"id": first["id"], **b})
    assert post(decision="Rejected", note="  ").status_code == 422
    assert post(decision="Maybe").status_code == 422
    assert api.post("/api/decisions/route", json={"id": "osm-nope", "decision": "Accepted"}).status_code == 404
    assert post(decision="Accepted with edits", note="Ask the depot").json()["note"] == "Ask the depot"
    text = api.get("/api/report").text
    assert "Ask the depot" in text and first["title"] in text
    post(decision="Reopened")
    assert api.get("/api/suggestions").json()[0]["decision"] is None and first["title"] not in api.get("/api/report").text


def test_old_sample_decisions_stay_out_of_the_new_report():
    decisions.save("route", "merge:S2:S1", "Accepted", "", {"title": "Merge S2 into S1"})
    assert "S2" not in api.get("/api/report").text


def test_buses_needed_matches_the_worked_example():
    assert buses_needed(7.7) == (31, 6)  # 2 x (31 + 10) = 82 minutes; one every 15 minutes needs 6


def test_paths_follow_the_roads():
    a, b, c, far = [16.5, 80.6], [16.5, 80.61], [16.51, 80.61], [16.9, 80.9]
    g = Graph([[a, b], [b, c], [far, [16.91, 80.9]]])
    dist, _ = g.paths(tuple(a), 10)
    assert dist[tuple(c)] == pytest.approx(1.066 + 1.112) and tuple(far) not in dist
    assert sum(map(line_km, pieces([a, b, c]))) == pytest.approx(1.066 + 1.112)


def test_fleet_readings_stop_at_the_chosen_day():
    fleet = api.get("/api/fleet").json()
    assert len(fleet["days"]) == 28 and len(fleet["days"]["339"]) == 60
    rows = api.get("/api/bus/BUS-041/readings?day=339").json()
    assert len(rows) == 60 and rows[-1]["day"] == 339
    assert api.get("/api/bus/NOPE/readings?day=339").status_code == 404


def test_bus_finding_is_saved():
    r = api.post("/api/decisions/bus", json={"bus_id": "BUS-041", "day": 339, "decision": "True alert"})
    assert r.json()["decision"] == "True alert" and "BUS-041:339" in decisions.latest("bus")


def test_road_pieces_are_chained_in_any_direction():
    a, b, c, d = [16.5, 80.6], [16.501, 80.6], [16.502, 80.6], [16.503, 80.6]
    assert join_parts([[b, a], [b, c], [d, c]]) == [[a, b, b, c, c, d]]


@pytest.mark.parametrize("path", ["/", "/style.css", "/app.js", "/vendor/leaflet.js"])
def test_site_files_are_served(path):
    res = api.get(path)
    assert res.status_code == 200 and res.headers["cache-control"] == "no-cache"


def test_distance_to_a_line_uses_the_whole_line():
    from route_engine.planning import km_to_lines
    assert km_to_lines(16.5, 80.65, [[[16.5, 80.6], [16.5, 80.7]]]) == pytest.approx(0, abs=1e-9)
    assert km_to_lines(16.51, 80.65, [[[16.5, 80.6], [16.5, 80.7]]]) == pytest.approx(1.112)


def test_merge_is_suggested_only_when_routes_share_enough_road():
    from route_engine.osm_plan import suggestions
    line = lambda lon_to: [[[16.5, 80.6], [16.5, lon_to]]]
    route = lambda id, lon_to: {"route_id": id, "length_km": 5, "lines": line(lon_to)}
    graph, hubs = Graph(line(80.7)), {"Hub": (16.5, 80.6)}
    found, pairs = suggestions([route("A", 80.64), route("B", 80.65)], [], graph, hubs)
    assert [s["title"] for s in found] == ["Check merging A into B"] and pairs[0]["shared_pct"] == 100
    apart = {**route("C", 80.64), "lines": [[[16.6, 80.6], [16.6, 80.64]]]}
    assert suggestions([apart, route("B", 80.65)], [], graph, hubs)[0] == []
