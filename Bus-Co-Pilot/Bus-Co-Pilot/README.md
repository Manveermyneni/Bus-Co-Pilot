# Bus Co-Pilot (C2-25)

A website that helps bus depot managers and route planners. It has two parts:

| Page | What it does | Status |
|---|---|---|
| **Routes** | Shows places in and around Vijayawada where no bus was found on the map, and suggests stops, extensions and new routes | Working, on real OpenStreetMap data |
| **Fleet** | Shows which buses to check first, and why | Page is working. **The trained model still has to be added** |

The system suggests. People accept, edit or reject.

**Working on the model? Go to [Add the trained model](#add-the-trained-model).**

## Run it

You need Python 3 (tested on 3.14).

Mac or Linux:

```bash
git clone https://github.com/cherrieee24/Bus-Co-Pilot.git
cd Bus-Co-Pilot
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python server.py
```

Windows:

```bash
git clone https://github.com/cherrieee24/Bus-Co-Pilot.git
cd Bus-Co-Pilot
py -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python server.py
```

On a Mac you can also double-click `Start website.command`: it sets everything up and opens the website.

Open <http://localhost:8540>. To stop the website, press Ctrl + C in the terminal. The map background needs internet; everything else works offline.
API documentation: <http://localhost:8540/docs>

The earlier Streamlit version still works as a backup: `.venv/bin/streamlit run app.py`.
It is the older demo; route decisions made there are kept apart from the website's.

Tests: `.venv/bin/python -m pytest -q` (Windows: `.venv\Scripts\python -m pytest -q`)

## What is real and what is sample data

| Part | Status |
|---|---|
| Roads, places, bus stops, and routes 5G, 16RR, 345 and GNT (Guntur) | **Real**, from OpenStreetMap. Roads fetched 29 Dec 2026, the rest 22 to 27 Dec 2026 |
| "No bus found" | None **on the map**. OSM does not have every APSRTC route or stop |
| Trip times and bus counts | Estimates from distance and speed |
| Engine readings (`data/bus_daily_readings.csv`) | The team's synthetic dataset |
| Risk scores (`data/model_results/`) | **Placeholder** model, made by `scripts/make_placeholder_predictions.py` |

The website uses no passenger, delay or cost data. The Streamlit backup still shows the older demo with
sample routes S1 to S8 and synthetic passengers (`data/routes/`).

## Add the trained model

The Fleet page only reads two files. Replace them and the page uses the trained model. No website code changes are needed.

1. **Train** on `data/bus_daily_readings.csv`: 60 buses, days 0 to 364, one row per bus per day.
   `breakdown` is 1 on a day the bus broke down. The placeholder predicts "a breakdown in the next 7 days".
   `scripts/make_placeholder_predictions.py` is a working example that writes both files.
2. **Replace** `data/model_results/predictions.csv`, one row per bus per day:

   | Column | Required | Meaning |
   |---|---|---|
   | `bus_id` | yes | Same IDs as the readings, e.g. `BUS-001` |
   | `day` | yes | Same day numbers as the readings |
   | `risk_score` | yes | 0 to 100 (probability x 100) |
   | `likely_component` | no | e.g. `Cooling system` |
   | `reason` | no | One plain sentence, e.g. from SHAP |

3. **Replace** `data/model_results/metrics.json`:

   ```json
   {
     "model_name": "Name of the model",
     "threshold": 40,
     "precision": 0.0,
     "recall": 0.0,
     "evaluated_on": "which days it was tested on"
   }
   ```

   Use the real test results. `threshold` is 0 to 100; `precision` and `recall` are 0 to 1.
   Leave out `is_placeholder`, and the "placeholder model" notice on the Fleet page disappears.
4. **Check**: run the tests, start the website and open the Fleet page. If a file has a mistake, the page says what is wrong.
   If you also changed `bus_daily_readings.csv`, restart the server.
5. **Send it** on your own branch, then open a pull request:

   ```bash
   git checkout -b trained-model
   git add data/model_results scripts
   git commit -m "Add the trained model results"
   git push -u origin trained-model
   ```

Please also add the training script to `scripts/`, and update the "Risk scores" row above.

## How the Routes page works

`data/osm/` holds the raw OpenStreetMap extracts and the queries that fetched them.
`scripts/make_osm_plan.py` turns them into `data/osm_plan.json`, which the page shows (about 15 seconds).
Run it again after changing the data or the limits at the top of `route_engine/osm_plan.py`, then restart the server.

Every place and piece of main road goes in one of three groups:

| Group | Rule |
|---|---|
| Has a bus route | A mapped route runs on the road, or passes within 0.5 km of the place |
| Probably has a bus | No route, but a mapped stop within 1 km |
| No bus found | Neither |

| Suggestion | Rule |
|---|---|
| Merge | Two routes share at least 70% of their road (none do today) |
| Add a stop | A route passes within 0.5 km of a place whose nearest stop is over 1 km away |
| Extend | Up to 6 km more road from the outer end of a route reaches at least 3 places with no bus found |
| New route | A road path of up to 20 km from a bus stand reaches at least 3 places with no bus found |

Each place is counted in one suggestion only. New routes start at PNBS, Autonagar, Mangalagiri or Kankipadu.
Distances to stops are straight lines; suggested routes follow roads.

**Trip calculator**: trip minutes = km / speed x 60. Trips per bus = (working minutes + break) / (trip + break), rounded down.
Buses needed = 2 x (trip + break) / minutes between buses, rounded up.

Known limits:

- OSM has only four distinct bus routes for Vijayawada. The full APSRTC list would make the groups more accurate.
- Stop lists are incomplete. For example, 5G has no stop mapped at Auto Nagar, where it ends.
- It cannot say how full a bus is or how many people would use a new route.
- OSM data is under the ODbL licence: keep the "© OpenStreetMap contributors" credit.
- The background map needs internet.

## Layout

- `server.py`: FastAPI backend. Serves the website and the API.
- `web/`: the website (plain HTML, CSS and JavaScript, no build step). `OPEN_ON` in `app.js` sets the day Fleet opens on.
- `app.py`, `views/`: the Streamlit backup
- `route_engine/`: Module 2 logic, with no UI code
- `fleet_engine/`: reads and checks the model's files
- `decisions.py`: log of accept/reject and true alert/false alarm, in `data/decisions.db`

Not built yet: PostgreSQL, logins, LLM summaries, driver fault form.
