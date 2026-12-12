# Texas Robotaxi Fleet Tracker (Cybercab dashboard)

Streamlit app charting Tesla (Model Y + Cybercab) and other robotaxi operators' registered fleets in Texas.

- `app.py` – Streamlit app (entry point)
- `data/history.csv` – Texas fleet history. `quality` is `exact` (VIN census matched the fleet size, or fsddb published usable model names), `partial` (VIN census matched the fleet size and some VINs did not decode), `carried_forward` (no usable names and the operator total was unchanged), or `approximate` (early tracker totals)
- `data/tesla_cities.json` – Tesla Robotaxi cities, status, launch date, service area, and a per-city fleet estimate. Not a TxDMV count. See below.
- `scripts/collect.py` – daily job: fsddb totals, TxMCCS VIN pages, then cached map and California files
- `scripts/vin_models.py` – VIN prefix table and the one-source model choice
- `data/service-areas.json` – city boundaries, cached. Not a fleet count
- `data/cpuc_activity_monthly.json` – California trips and miles, cached. Not a fleet count
- `.github/workflows/daily.yml` – runs the collector daily and commits those files

## Data
Three feeds, kept apart. Texas registered vehicles stay the headline. Please be gentle with the upstream sites: the Action sleeps between TxMCCS pages and requests fsddb once.

| Feed | What it contributes |
| --- | --- |
| TxDMV TxMCCS VIN list | Per-model counts. Prefixes such as `7SAY` Model Y and `5YJA` Cybercab. |
| [fsddb.com/robotaxi.json](https://fsddb.com/robotaxi) | Operator totals (`fleet_size`). Its `models` map is currently `Unknown model`, so those names are not used. |
| [Robotaxi-Tracker service areas](https://github.com/Robotaxi-Tracker/robotaxi-service-areas) | City polygons for the map. |
| [AV Observatory CPUC monthly file](https://av-observatory.com/data/cpuc_activity_monthly.json) | California trips and vehicle miles from CPUC quarterly reports. |

A model row comes from the VIN census when the number of unique VINs equals that operator's fsddb `fleet_size`. fsddb model counts are not added on top. If TxMCCS fails or the totals disagree, names fall back as follows:

- If `fleet_size` equals that operator's previous snapshot total, the previous model rows are copied and marked `carried_forward`.
- If the total changed, or there is no previous snapshot, one `(all models)` row is written with `count` equal to `fleet_size`.

Only the immediately previous snapshot is consulted. After a total change, a later day that returns to an older total does not reuse the pre-change mix.

The same fallback runs in `app.py` `load()`. California rows and map polygons never enter `history.csv`.

### 2026-11-05

[Run 42096654111](https://github.com/matthewsvm/cybercab-dashboard/actions/runs/42096654111) stored fsddb's placeholder. Those fleet sizes matched 2026-11-04, so Tesla Robotaxi that day is Model Y 671 and Cybercab 573, marked `carried_forward`. Later days with a changed total use the VIN census when it matches.

## Tesla cities

`data/tesla_cities.json` is the city picker at the top of the app. It is separate from `history.csv`. The Texas charts stay the statewide TxDMV / fsddb series. The collector in `scripts/collect.py` does not write the city file, and the daily workflow does not regenerate it.

Per-city fleet counts are estimates. TxDMV registers Tesla Robotaxi as one statewide operator. If you cannot find a public figure for a city, set both `est_fleet` and `est_fleet_min` to `null`. The app then shows "no public estimate". Do not invent a number, and do not split the Texas total across cities yourself.

### How to update

1. Check public sources (Tesla posts, the Robotaxi app map, reputable news, and community trackers such as [Robotaxi Tracker](https://robotaxitracker.com/) and its [vehicle-info file](https://robotaxitracker.com/data/tesla-robotaxi-fleet.json)).
2. Edit `data/tesla_cities.json`. One object per city that is actually in service. Cities that are only announced stay in `not_operating`.
3. Set `updated` to the day you edited the file.
4. For a point estimate, set `est_fleet` to a whole number and leave `est_fleet_min` null. For a published floor such as "15+", leave `est_fleet` null and set `est_fleet_min`.
5. Always set `est_source_name`, `est_source_url`, and `est_as_of` (`YYYY-MM-DD`) when either number is set. Say what was counted in `est_label` and `notes` (registered VINs assigned to a region, in-service tracker count, and so on).
6. Commit the file. A research pass can do this just before the daily fleet snapshot. The snapshot job will not overwrite it.

The app sorts cities by `launch_date`, then name. It ignores unknown fields. A missing file, broken JSON, or a city with no `city` name is skipped instead of crashing. A non-number in `est_fleet` is treated as missing.

`service_area_key` must match an `areas[].key` in `data/service-areas.json` (Tesla keys look like `tesla:austin`), or be `""`. Do not paste a guessed polygon. Square mileage is optional and, unless the note says Tesla published it, is a third-party measurement of Tesla's map. Keep `service_area_sq_mi_source_name`, `service_area_sq_mi_source_url`, and `service_area_sq_mi_as_of`.

Vehicle photos live in `assets/vehicles/` with `credits.json`. They are Wikimedia Commons files under a Creative Commons license. The app shows the photographer, license, and file page under each image. Do not hotlink Tesla's site or commit an unlicensed press photo.

### Fields

| Field | Required | Meaning |
| --- | --- | --- |
| `city`, `state` | city | Display name. `state` is the postal abbreviation. |
| `status` | no | `driverless`, `safety monitor`, `waitlist`, `public`, or `announced`. Other text is shown as written. |
| `status_detail` | no | One line under the city name. |
| `launch_date` | no | `YYYY-MM-DD`. |
| `launch_source_name`, `launch_source_url` | no | Where the launch date came from. |
| `vehicles` | no | Short text, such as `Model Y` or `Model Y and Cybercab`. |
| `service_area_key` | no | Key in `data/service-areas.json`, or empty. |
| `service_area_source_name`, `service_area_source_url`, `service_area_as_of` | no | Where the polygon came from, and the day that file was generated. |
| `service_area_sq_mi` | no | Area size. Number, or null. |
| `service_area_sq_mi_source_name`, `service_area_sq_mi_source_url`, `service_area_sq_mi_as_of` | no | Who measured it, and when. |
| `service_area_note` | no | Caveat. Say when the polygon is older than the measurement. |
| `est_fleet` | no | Whole-number point estimate, or null. |
| `est_fleet_min` | no | Published floor. Used only when `est_fleet` is null. Shown as "at least N". |
| `est_label` | no | What the number counts. |
| `est_source_name`, `est_source_url`, `est_as_of` | when a number is set | Source link and the day that figure was current. |
| `notes` | no | Longer sourcing. Shown in the city panel. |

`not_operating` uses `city`, `state`, `status`, `notes`, `source_name`, and `source_url`. Those cities are named under the overview and are not in the picker.

`overview_note` is one sentence under the all-cities table. Use it when city figures must not be added together.

## Deploy
1. Push these files to the repo's `main` branch.
2. On GitHub: Settings → Actions → General → Workflow permissions → allow read/write (the workflow also declares `contents: write`).
3. Run the "Daily fleet snapshot" workflow once from the Actions tab.
4. At share.streamlit.io, sign in with GitHub → New app → this repo, branch `main`, main file `app.py`.

Run locally: `pip install -r requirements.txt && streamlit run app.py`
