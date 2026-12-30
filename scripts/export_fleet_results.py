"""Turn the Random Forest outputs into the two files the Fleet page reads.

Reads : outputs/bus_risk_table.parquet, data/bus_daily_readings.csv
Writes: data/model_results/predictions.csv and data/model_results/metrics.json

Example:
  python scripts/export_fleet_results.py --threshold 40 --precision 0.62 --recall 0.71
"""
import argparse
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))   # so fleet_engine can be imported from scripts/
OUT = ROOT / "data" / "model_results"
SHOW_DAYS = 28  # the Fleet page shows the last 28 days
# The page knows these four names exactly: Cooling system, Lubrication, Electrical, Fuel system.
AREAS = [("coolant", "Cooling system"), ("radiator", "Cooling system"), ("oil", "Lubrication"),
         ("battery", "Electrical"), ("voltage", "Electrical"), ("fuel", "Fuel system"),
         ("load", "Engine"), ("fault", "Engine fault codes"), ("tyre", "Tyres"), ("tire", "Tyres")]


def area_of(reasons):
    for text in reasons:
        low = str(text).lower()
        for key, area in AREAS:
            if key in low:
                return area
    return "No clear sign"


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--threshold", type=float, required=True, help="alert level, 0 to 100")
    a.add_argument("--precision", type=float, required=True, help="0 to 1, on the test days")
    a.add_argument("--recall", type=float, required=True, help="0 to 1, on the test days")
    a.add_argument("--pr-auc", type=float, default=None)
    a.add_argument("--model-name", default="Random forest, calibrated")
    a.add_argument("--evaluated-on", default="days 258-357, later than all training days")
    a.add_argument("--table", default=str(ROOT / "outputs" / "bus_risk_table.parquet"))
    args = a.parse_args()

    risk = pd.read_parquet(args.table)
    readings = pd.read_csv(ROOT / "data" / "bus_daily_readings.csv")
    last = int(readings.day.max())
    days = range(last - SHOW_DAYS + 1, last + 1)
    risk = risk[risk.day.isin(days)].copy()
    cols = [c for c in ("top_reason_1", "top_reason_2", "top_reason_3") if c in risk]
    if not cols:
        raise SystemExit("bus_risk_table.parquet has no top_reason_1..3 columns")

    out = risk[["bus_id", "day", "risk_score"]].copy()
    out["risk_score"] = out.risk_score.astype(float).round(1)
    out["likely_component"] = [area_of(r) for r in risk[cols].itertuples(index=False)]
    out["reason"] = ["; ".join(str(x).rstrip(". ") for x in r if isinstance(x, str) and x) + "."
                     for r in risk[cols].itertuples(index=False)]
    # The model skips the day a bus broke down. The page needs every bus on every day.
    grid = pd.MultiIndex.from_product([sorted(readings.bus_id.unique()), list(days)], names=["bus_id", "day"])
    out = out.set_index(["bus_id", "day"]).reindex(grid)
    broke = readings.set_index(["bus_id", "day"]).breakdown.reindex(grid).eq(1)
    gap = out.risk_score.isna()
    unexplained = gap & ~broke
    if unexplained.any():
        raise SystemExit(f"Missing scores that are not breakdown days: {list(unexplained[unexplained].index[:5])}")
    out["likely_component"] = out.groupby(level="bus_id").likely_component.ffill().fillna("Not provided")
    out.loc[gap, "risk_score"] = 100.0
    out.loc[gap, "reason"] = "This bus broke down on this day."
    out = out.reset_index().sort_values(["day", "bus_id"])
    if not out.risk_score.between(0, 100).all():
        raise SystemExit("risk_score must be 0 to 100")

    OUT.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUT / "predictions.csv", index=False)
    metrics = {"model_name": args.model_name, "threshold": args.threshold, "precision": args.precision,
               "recall": args.recall, "evaluated_on": args.evaluated_on}
    if args.pr_auc is not None:
        metrics["average_precision"] = args.pr_auc
    (OUT / "metrics.json").write_text(json.dumps(metrics, indent=2))

    from fleet_engine.results import load_predictions   # the page's own checker
    check = load_predictions()
    print(f"OK: {len(check)} rows, {check.bus_id.nunique()} buses, days {check.day.min()}-{check.day.max()}; "
          f"{int(gap.sum())} breakdown-day rows filled")


if __name__ == "__main__":
    main()
