"""The hand-off point with the ML model: read and check predictions.csv."""
import json
from pathlib import Path

import pandas as pd

DATA = Path(__file__).resolve().parent.parent / "data"
RESULTS = DATA / "model_results"
REQUIRED = ["bus_id", "day", "risk_score"]
OPTIONAL = {"likely_component": "Not provided", "reason": "The model gave no reason."}


def load_predictions(path=RESULTS / "predictions.csv") -> pd.DataFrame:
    df = pd.read_csv(path)
    missing = set(REQUIRED) - set(df.columns)
    if missing:
        raise ValueError(f"predictions.csv is missing columns: {sorted(missing)}")
    df["risk_score"] = pd.to_numeric(df.risk_score, errors="coerce")
    if not df.risk_score.between(0, 100).all():
        raise ValueError("risk_score must be a number from 0 to 100 in every row")
    if len(df) > 1 and df.risk_score.max() <= 1:
        raise ValueError("risk_score looks like a 0-1 probability; multiply it by 100")
    if df.duplicated(["bus_id", "day"]).any():
        raise ValueError("predictions.csv has more than one row for the same bus and day")
    for col, default in OPTIONAL.items():
        df[col] = df[col].fillna(default) if col in df else default
    return df.sort_values(["day", "risk_score"], ascending=[True, False]).reset_index(drop=True)


def load_metrics(path=RESULTS / "metrics.json") -> dict:
    return json.loads(Path(path).read_text()) if Path(path).exists() else {}


def load_readings(path=DATA / "bus_daily_readings.csv") -> pd.DataFrame:
    return pd.read_csv(path)
