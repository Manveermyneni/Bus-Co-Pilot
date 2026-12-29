"""Wording shared by both front ends, and the report of accepted changes."""


def rupees(v):
    return f"₹{abs(v):,.0f}"


def cost_text(v):
    if round(v) == 0:
        return "No change in daily cost"
    return f"{'Saves' if v < 0 else 'Costs'} about {rupees(v)} a day"


def trips_text(n):
    return "Same number of trips" if n == 0 else f"{abs(n)} {'more' if n > 0 else 'fewer'} trip{'s' * (abs(n) > 1)} a day"


def report(accepted):
    lines = ["# Route changes accepted for management review", "",
             "Passenger, delay and cost numbers are synthetic, and routes marked S are samples. "
             "These are proposals to test the tool, not findings about APSRTC services.", ""]
    for d in accepted:
        s = d["snapshot"]
        lines += [f"## {s['title']}", "", s["reason"], ""]
        lines += [f"- {k}: {v}" for k, v in s["evidence"].items()]
        lines += [f"- Effect as suggested: {trips_text(s['trips_change'])}. {cost_text(s['cost_change'])}.",
                  f"- To check: {s['check']}", f"- Decision: {d['decision']} on {d['made_at'].replace('T', ' ')}"]
        if d["note"]:
            lines.append(f"- Planner's note: {d['note']}")
        lines.append("")
    return "\n".join(lines)


def osm_report(accepted):
    lines = ["# Route changes accepted for review", "",
             "Worked out from OpenStreetMap only, which does not hold every APSRTC route or stop. "
             "Check each one with the depot before acting. No passenger numbers were used.", ""]
    for d in accepted:
        s = d["snapshot"]
        lines += [f"## {s['title']}", "", s["reason"], ""]
        lines += [f"- {k}: {v}" for k, v in s["evidence"].items()]
        lines += [f"- To check: {s['check']}", f"- Decision: {d['decision']} on {d['made_at'].replace('T', ' ')}"]
        if d["note"]:
            lines.append(f"- Planner's note: {d['note']}")
        lines.append("")
    return "\n".join(lines)
