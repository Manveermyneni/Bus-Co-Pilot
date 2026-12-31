"""Central configuration for the Bus Engine-Health Model (Module 1)."""

from pathlib import Path

# Project paths
PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent
DATA_DIR: Path = PROJECT_ROOT / "data"
DATA_PATH: Path = DATA_DIR / "bus_daily_readings.csv"
FEATURES_PATH: Path = DATA_DIR / "features.parquet"
MODELS_DIR: Path = PROJECT_ROOT / "models"
OUTPUTS_DIR: Path = PROJECT_ROOT / "outputs"
RISK_TABLE_PATH: Path = OUTPUTS_DIR / "bus_risk_table.parquet"
FEEDBACK_DB_PATH: Path = OUTPUTS_DIR / "feedback.db"
REPORTS_DIR: Path = PROJECT_ROOT / "reports"
FIGURES_DIR: Path = REPORTS_DIR / "figures"

MODEL_VERSION: str = "1.1.0"
DATASET_TYPE: str = "synthetic"
MODEL_METADATA_PATH: Path = OUTPUTS_DIR / "model_metadata.json"

# Modeling & splitting parameters
HORIZON: int = 7
PURGE_GAP: int = 7
RANDOM_STATE: int = 42
BOOTSTRAP_N_RESAMPLES: int = 1000
BOOTSTRAP_CI_LEVEL: float = 0.95

# Alerting / classification thresholds
DEFAULT_THRESHOLD: float = 0.5
TARGET_ALERTS_PER_DAY: float = 3.0
MEDIUM_ALERTS_PER_DAY: float = 8.0
TOP_K_PER_DAY: int = 5
RULE_COOLANT_THRESHOLD_C: float = 95.0
RULE_OIL_PRESSURE_THRESHOLD_KPA: float = 320.0

# Schema & feature column definitions
ID_COL: str = "bus_id"
TIME_COL: str = "day"
TARGET_COL: str = "breakdown"

SENSOR_COLS: list[str] = [
    "engine_hours",
    "engine_rpm",
    "coolant_temp_c",
    "oil_pressure_kpa",
    "fuel_rate_lph",
    "engine_load_pct",
    "battery_voltage",
    "intake_air_temp_c",
    "adblue_level_pct",
    "fault_codes",
]

EVENT_STUDY_SENSORS: list[str] = [
    "coolant_temp_c",
    "oil_pressure_kpa",
    "fuel_rate_lph",
    "engine_load_pct",
    "battery_voltage",
    "fault_codes",
]

# EDA parameters
EVENT_STUDY_WINDOW_DAYS: int = 30
ADBLUE_REFILL_JUMP_PCT: float = 15.0

# Feature engineering parameters
WARMUP_DAYS: int = 45
ROLLING_WINDOWS: list[int] = [3, 7, 14]
BASELINE_START_LAG: int = 45
BASELINE_END_LAG: int = 15
BASELINE_MASK_PRE_BREAKDOWN_DAYS: int = 14
BASELINE_MIN_VALID_DAYS: int = 15
FEATURE_TARGET_COL: str = "target_7d"
CENSORED_COL: str = "is_right_censored"
ADBLUE_CONSUMPTION_WINDOW: int = 7

# Ablation feature-set switches
INCLUDE_FAULT_CODE_FEATURES: bool = True
INCLUDE_RPM_AND_INTAKE_FEATURES: bool = True
EXCLUDED_ABLATION_SENSORS: list[str] = ["engine_rpm", "intake_air_temp_c"]

# Chronological split parameters
TRAIN_END_DAY: int = 250
TEST_START_DAY: int = TRAIN_END_DAY + PURGE_GAP + 1  # 258
VAL_WINDOW_DAYS: int = 40
VAL_START_DAY: int = TRAIN_END_DAY - VAL_WINDOW_DAYS + 1  # 211
TRAIN_FIT_END_DAY: int = VAL_START_DAY - PURGE_GAP - 1  # 203
CV_N_SPLITS: int = 4
GROUP_KFOLD_SPLITS: int = 5

# Model training parameters
RF_N_ESTIMATORS: int = 500
RF_TUNING_N_ESTIMATORS: int = 150
RF_TUNING_N_ITER: int = 12
CV_TREE_N_ESTIMATORS: int = 200
BRF_N_ESTIMATORS: int = 500
CALIBRATION_METHOD: str = "sigmoid"

# Rule-based tyre-pressure module (NOT an input to engine RandomForest)
TYRE_DATA_PATH: Path = DATA_DIR / "bus_tyre_readings.csv"
TYRE_EVENTS_PATH: Path = DATA_DIR / "tyre_events.csv"
TYRE_STATUS_PATH: Path = OUTPUTS_DIR / "tyre_status.parquet"
TYRE_HISTORY_PATH: Path = OUTPUTS_DIR / "tyre_history.parquet"
TYRE_REPORT_PATH: Path = REPORTS_DIR / "tyre_report.md"

TYRE_POSITIONS: list[str] = [
    "tyre_fl_kpa",
    "tyre_fr_kpa",
    "tyre_rlo_kpa",
    "tyre_rli_kpa",
    "tyre_rri_kpa",
    "tyre_rro_kpa",
]

TYRE_BASE_PRESSURE_KPA: float = 800.0
TYRE_BASE_PRESSURE_STD_KPA: float = 15.0
TYRE_DAILY_NOISE_STD_KPA: float = 4.0
TYRE_NATURAL_LOSS_KPA_PER_DAY: float = 1.0
TYRE_TOPUP_INTERVAL_MIN: int = 7
TYRE_TOPUP_INTERVAL_MAX: int = 10
TYRE_FLAT_THRESHOLD_KPA: float = 300.0
TYRE_SLOW_LEAK_COUNT: int = 12
TYRE_EXTERNAL_PUNCTURE_COUNT: int = 10

TYRE_BASELINE_EXCLUDE_RECENT_DAYS: int = 14
TYRE_WATCH_PCT: float = 10.0
TYRE_WATCH_PCT_TIGHT: float = 7.0
TYRE_CRITICAL_PCT: float = 20.0
TYRE_LEAK_SLOPE_KPA_PER_DAY: float = 15.0
TYRE_LEAK_SLOPE_WINDOW_DAYS: int = 3
TYRE_SUDDEN_LOSS_PCT: float = 30.0
TYRE_DUAL_MISMATCH_KPA: float = 35.0

TYRE_REPAIRED_WATCH_DAYS: int = 30
TYRE_REPEAT_DAMAGE_WINDOW_DAYS: int = 180
TYRE_REPEAT_DAMAGE_COUNT: int = 2

# Phase 2: Incident reporting & backup dispatch (decision support only)
BUS_POSITIONS_PATH: Path = DATA_DIR / "bus_positions.csv"
ROSTER_PATH: Path = DATA_DIR / "roster.csv"
DEPOT_LAT: float = 17.3850
DEPOT_LON: float = 78.4867
DEPOT_SPREAD_DEG: float = 0.08
BACKUP_AVG_SPEED_KMPH: float = 25.0
BACKUP_MAX_OPTIONS: int = 3

# Phase 3: Synthetic fleet operations data (data/fleet/)
FLEET_OPS_DIR: Path = DATA_DIR / "fleet"
OSM_PLAN_PATH: Path = DATA_DIR / "osm_plan.json"
BUS_MASTER_PATH: Path = FLEET_OPS_DIR / "bus_master.csv"
DUTY_ROSTER_PATH: Path = FLEET_OPS_DIR / "duty_roster.csv"
FUEL_LOG_PATH: Path = FLEET_OPS_DIR / "fuel_log.csv"
SERVICE_LOG_PATH: Path = FLEET_OPS_DIR / "service_log.csv"
FLEET_OPS_README_PATH: Path = FLEET_OPS_DIR / "README.md"

OPS_SYNTHETIC_NOTE: str = "synthetic"
OPS_TANK_NOTE: str = "synthetic; PLACEHOLDER tank_capacity_l to confirm with APSRTC"
OPS_SERVICE_NOTE: str = (
    "synthetic; PLACEHOLDER OEM_OIL_INTERVAL_KM to confirm with workshop manual"
)

# PLACEHOLDER bus models & tank capacities (litres) — to confirm with APSRTC
BUS_MODELS: list[dict[str, object]] = [
    {"bus_model": "Ashok Leyland Viking", "tank_capacity_l": 350.0, "seats": 52},
    {"bus_model": "Tata Starbus Urban", "tank_capacity_l": 320.0, "seats": 44},
    {"bus_model": "Ashok Leyland Lynx", "tank_capacity_l": 300.0, "seats": 40},
    {"bus_model": "Tata LPO 1618 Express", "tank_capacity_l": 400.0, "seats": 55},
]
DEPOT_NAMES: list[str] = ["PNBS Depot", "Autonagar Depot", "Vijayawada Central"]

# Per-route average speed assumptions (km/h) for synthetic km_run generation
ROUTE_SPEED_KMPH: dict[str, float] = {
    "5G": 15.0,
    "16RR": 15.0,
    "345": 25.0,
    "GNT": 25.0,
}
DEFAULT_ROUTE_SPEED_KMPH: float = 18.0
OPS_KM_NOISE_STD_FRAC: float = 0.05
OPS_FUEL_NOISE_STD_FRAC: float = 0.03
OPS_SPARE_PROB: float = 0.08
OPS_REFUEL_TRIGGER_FRAC: float = 0.35
OPS_INITIAL_TANK_MIN_FRAC: float = 0.65
OPS_INITIAL_TANK_MAX_FRAC: float = 0.95

# PLACEHOLDER OEM oil-change cap (km) — to confirm with the workshop manual
OEM_OIL_INTERVAL_KM: float = 15000.0
OEM_OIL_MIN_INTERVAL_KM: float = 7000.0
WEAR_COOLANT_REF_C: float = 88.0
WEAR_OIL_PRESSURE_REF_KPA: float = 400.0
WEAR_LOAD_REF_PCT: float = 50.0

