"""PLACEHOLDER model so the Fleet Health page has something to show.

Replace its two output files with the team's trained model (see README).
Target: a breakdown in the next 7 days. Split by time, with 7-day gaps.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import average_precision_score, f1_score, precision_score, recall_score

DATA = Path(__file__).resolve().parent.parent / "data"
OUT = DATA / "model_results"
SENSORS = ["engine_rpm", "coolant_temp_c", "oil_pressure_kpa", "fuel_rate_lph", "engine_load_pct",
           "battery_voltage", "intake_air_temp_c", "fault_codes"]
# sensor: (direction that signals trouble, component hint, wording)
HINTS = {"coolant_temp_c": (1, "Cooling system", "coolant temperature is above"),
         "oil_pressure_kpa": (-1, "Lubrication", "oil pressure is below"),
         "battery_voltage": (-1, "Electrical", "battery voltage is below"),
         "fuel_rate_lph": (1, "Fuel system", "fuel use is above")}


def main():
    d = pd.read_csv(DATA / "bus_daily_readings.csv").sort_values(["bus_id", "day"]).reset_index(drop=True)
    g = d.groupby("bus_id")
    X = pd.DataFrame(index=d.index)
    z = pd.DataFrame(index=d.index)
    for s in SENSORS:
        recent = g[s].transform(lambda v: v.rolling(3, min_periods=1).mean())
        base = g[s].transform(lambda v: v.shift(3).rolling(30, min_periods=10).median())
        spread = g[s].transform(lambda v: v.shift(3).rolling(30, min_periods=10).std())
        z[s] = (recent - base) / spread.replace(0, np.nan)
        X[f"{s}_recent"], X[f"{s}_shift"] = recent, z[s]
    X = X.fillna(0)
    y = sum(g.breakdown.shift(-k).fillna(0) for k in range(1, 8)).gt(0).astype(int)

    train, val, test = d.day.between(13, 200), d.day.between(208, 270), d.day.between(278, 357)
    model = RandomForestClassifier(300, min_samples_leaf=5, n_jobs=4, random_state=25).fit(X[train], y[train])
    p_val, p = model.predict_proba(X[val])[:, 1], model.predict_proba(X[test])[:, 1]
    cut = max(np.arange(.05, .8, .05), key=lambda c: f1_score(y[val], p_val >= c, zero_division=0))
    metrics = {"model_name": "Placeholder random forest", "is_placeholder": True, "threshold": round(100 * cut),
               "precision": round(precision_score(y[test], p >= cut), 3),
               "recall": round(recall_score(y[test], p >= cut), 3),
               "average_precision": round(average_precision_score(y[test], p), 3),
               "share_of_days_before_breakdown": round(float(y[test].mean()), 3),
               "evaluated_on": "days 278-357, later than all training days"}

    last = d.day > d.day.max() - 28
    out = d.loc[last, ["bus_id", "day"]].copy()
    out["risk_score"] = (100 * model.predict_proba(X[last])[:, 1]).round(1)
    comp, why = [], []
    for i in out.index:
        hits = sorted(((sign * z.at[i, s], c, w) for s, (sign, c, w) in HINTS.items()
                       if sign * z.at[i, s] > 1.5), reverse=True)
        comp.append(hits[0][1] if hits else "No clear sign")
        why.append(("Over the last 3 days, " + " and ".join(w for _, _, w in hits[:2]) + " this bus's own normal.")
                   if hits else "No single reading stands out from this bus's own normal.")
    out["likely_component"], out["reason"] = comp, why
    OUT.mkdir(parents=True, exist_ok=True)
    out.sort_values(["day", "bus_id"]).to_csv(OUT / "predictions.csv", index=False)
    (OUT / "metrics.json").write_text(json.dumps(metrics, indent=2))
    print(json.dumps(metrics, indent=2), out.sort_values("risk_score").tail(8).to_string(), sep="\n")


if __name__ == "__main__":
    main()
