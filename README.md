# Texas Robotaxi Fleet Tracker (Cybercab dashboard)

Streamlit app charting Tesla (Model Y + Cybercab) and other robotaxi operators' registered fleets in Texas.

- `app.py` – Streamlit app (entry point)
- `data/history.csv` – Texas fleet history. `quality` is `exact` (VIN census matched the fleet size, or fsddb published usable model names), `partial` (VIN census matched the fleet size and some VINs did not decode), `carried_forward` (no usable names and the operator total was unchanged), or `approximate` (early tracker totals)
- `data/tesla_cities.json` – Tesla Robotaxi cities, status, launch date, service area, and the current per-city fleet estimate. Not a TxDMV count. See below.
- `data/tesla_city_history.csv` – one row per city per day for Tesla's estimates. The city picker charts this file. See below.
- `data/city_operator_estimates.csv` – cited per-city figures for other operators. Empty for a city means that operator is left off the comparison. See below.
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

The city picker defaults to **All cities**: a nationwide Tesla estimate. Since Dec 28, 2026, it is `max(Texas registry, Texas cities sum) + non-Texas cities`. **Texas (official TxDMV)** in the picker is the statewide registration series from `history.csv`, with its longer history. `data/tesla_cities.json` is the city table. It is separate from `history.csv`. An empty selection is All cities. Choosing one or more cities switches the top charts to those cities' rows in `data/tesla_city_history.csv`. The collector in `scripts/collect.py` does not write the city files, and the daily workflow does not regenerate them.

### All cities formula change on Dec 28, 2026

Before Dec 28, 2026, All cities was the sum of the per-city Tesla estimates. Starting Dec 28, 2026, the All cities metric card, the Tesla bar in Operator comparison, and the All cities estimate on the "Tesla fleet over time" chart use:

`max(Texas registry, Texas cities sum) + non-Texas cities`

Texas cities are those whose `state` in `data/tesla_cities.json` is `TX`. If a city has no state, Austin, Dallas, Fort Worth, Houston, and San Antonio are recognized as Texas cities. Every other operating city, including future non-Texas cities, is added to the non-Texas sum. Fort Worth is excluded from the Texas cities sum when Dallas's `region_assignment` is included. If any included city has `quality` `floor`, the total is shown as "at least N".

When the Texas registry is larger, using it includes the Texas vehicles not assigned to a tracked city exactly once. When the Texas cities sum is equal or larger, that city sum is used. If a chart date has no registry count, the latest earlier registry count is used; if there is none, the Texas city sum is used. The Cybercab and Model Y cards continue to show only published per-city splits.

On Dec 28, 2026: `max(2,862, 2,360) + 1,177 = 4,039` (at least). Texas cities were Austin 1,262 + Dallas 810 + Houston 178 + San Antonio 110 = 2,360. Non-Texas cities were Bay Area 846 + Miami 293 + Orlando at least 10 + Tampa 28 = 1,177. The previous formula gave at least 3,537 on the same data. The +502 difference is a methodology change, not a one-day fleet jump, and the chart marks that date. Earlier chart points and stored history rows keep the previous city-sum basis. Selecting individual cities still sums only the selected cities.

Per-city fleet counts are estimates. TxDMV registers Tesla Robotaxi as one statewide operator. If you cannot find a public figure for a city, set both `est_fleet` and `est_fleet_min` to `null`. The app then shows "no public estimate". Do not invent a number, and do not split the Texas total across cities yourself.

### How to update

1. Check public sources (Tesla posts, the Robotaxi app map, reputable news, and community trackers such as [Robotaxi Tracker](https://robotaxitracker.com/) and its [vehicle-info file](https://robotaxitracker.com/data/tesla-robotaxi-fleet.json)). That file is the region lookup. It sometimes refuses automated clients. When it loads, use it for the Texas region total and the Cybercab / Model Y split. When it does not, read **Operator data** on the public city page and leave `cybercab` and `model_y` empty. Do not copy the previous day's split forward.
2. Edit `data/tesla_cities.json`. One object per city that is actually in service. Cities that are only announced stay in `not_operating`.
3. Set `updated` to the day you edited the file.
4. For a point estimate, set `est_fleet` to a whole number and leave `est_fleet_min` null. For a published floor such as "15+", leave `est_fleet` null and set `est_fleet_min`.
5. Always set `est_source_name`, `est_source_url`, and `est_as_of` (`YYYY-MM-DD`) when either number is set. Say what was counted in `est_label` and `notes` (registered VINs assigned to a region, in-service tracker count, and so on).
6. Append that day's row for every operating city to `data/tesla_city_history.csv`. Do not edit or delete older rows. In-service counts for cities without their own region label come from the homepage city switcher. A trailing plus, such as `15+`, is `quality` `floor`. The Fort Worth page's operator-data cell repeats the Dallas-Fort Worth VIN total. Fort Worth's own row is the switcher or tracker-minimum count, not that combined number.
7. Append the same morning's other-operator rows to `data/city_operator_estimates.csv`, including one `city` `All` row when a page publishes a company-wide figure. Do not sum the city rows to invent that national figure.
8. When rewriting `overview_note` in `data/tesla_cities.json`, keep the note about the Dec 28, 2026 All cities formula change.
9. Commit the files. A research pass can do this just before the daily fleet snapshot. The snapshot job will not overwrite them. `scripts/test_tesla_cities.py` checks shape, sources, and invariants such as "do not add Fort Worth to a Dallas region row." It does not pin a day's counts, so a new morning does not need a test edit.

The header cartoons are `assets/vehicles/cybercab-cartoon.png` and `assets/vehicles/model-y-cartoon.png`. They were drawn for this app. The white backdrop is removed so the drawings sit on the page background. They do not need a photo credit.

The app sorts cities by `launch_date`, then name. It ignores unknown fields. A missing file, broken JSON, or a city with no `city` name is skipped instead of crashing. A non-number in `est_fleet` is treated as missing.

`service_area_key` must match an `areas[].key` in `data/service-areas.json` (Tesla keys look like `tesla:austin`), or be `""`. Do not paste a guessed polygon. Square mileage is optional and, unless the note says Tesla published it, is a third-party measurement of Tesla's map. Keep `service_area_sq_mi_source_name`, `service_area_sq_mi_source_url`, and `service_area_sq_mi_as_of`.

### Per-city history the morning updater writes

`data/tesla_city_history.csv` is the only file the fleet-over-time and fleet-comparison charts read when a city is selected. Append one row per operating city. Leave earlier rows unchanged.

Header, in this order:

```
date,city,est_fleet,cybercab,model_y,source_name,source_url,quality
```

| Column | What to write |
| --- | --- |
| `date` | The morning of the update, `YYYY-MM-DD`. This is the chart's x-axis. History on file starts `2026-12-12`. Do not backfill earlier days. |
| `city` | The `city` value from `data/tesla_cities.json`, such as `Austin` or `Bay Area`. Not `Austin, TX`. |
| `est_fleet` | Whole number, or empty when no public figure exists. For a published floor such as `15+`, put the floor here and set `quality` to `floor`. |
| `cybercab` | Whole number only when that morning's source splits Cybercab out. Empty when it does not. Do not reuse an older split. `0` is a real zero. When both model columns are filled, they add up to `est_fleet`. |
| `model_y` | Same rule as `cybercab`. Fill both columns or neither. |
| `source_name` | Short name of the public source. |
| `source_url` | `https://` link for that figure. |
| `quality` | `region_assignment`, `in_service`, `supervised`, or `floor`. `floor` means `est_fleet` is a lower bound, shown as "at least N". |

One existing row, which shows the shape. Its counts are that morning's figures, not a target for later days:

```
2026-12-12,Austin,1097,899,198,Robotaxi Tracker Tesla vehicle-info file,https://robotaxitracker.com/data/tesla-robotaxi-fleet.json,region_assignment
```

On the same morning, update that city's `est_fleet`, `est_fleet_min`, `est_label`, `est_source_name`, `est_source_url`, `est_as_of`, and `notes` in `data/tesla_cities.json`, and set `updated`. The city card reads the JSON. The charts read the CSV. A city with `quality` `floor` keeps `est_fleet` null and `est_fleet_min` set in the JSON, while the CSV stores the floor in `est_fleet`.

Write both the Dallas and Fort Worth rows. Do not pre-sum them. Dallas's `region_assignment` count includes Fort Worth, and Fort Worth's own row is a separate `in_service` count. The All cities total uses the latest row for every operating city and drops Fort Worth when Dallas's region row is included, then applies the formula described above. A `floor` row makes that total "at least N". Cybercab and Model Y are summed only where the row has a number; if some included cities leave the column empty, the card says "partly split".

The All cities "Tesla fleet over time" chart reads `tesla_city_history.csv` by date and overlays Tesla's `operator_total` from `history.csv`, labeled "Texas official registry". Before Dec 28, 2026, each estimate point is the sum of that day's city rows. From Dec 28, 2026, each point uses the larger of that day's Texas registry (or the latest earlier one) and that day's Texas city sum, plus that day's non-Texas cities. The morning updater does not write that overlay. The existing Texas registry job does.

### Other operators, per city

`data/city_operator_estimates.csv` is what the operator comparison reads for other operators. Tesla is not in this file. A city chart uses that city's rows from `tesla_city_history.csv`. All cities uses the All cities Tesla estimate against rows whose `city` is `All`. If those national rows are missing, the caption says so. Do not build the All cities comparison by adding the city rows: a cited company-wide figure is stored once, with `city` `All`. If a city has no row here, that city's chart shows Tesla alone and says there is no public per-city count for the other operators.

Append one row per operator per city when you find a cited figure. Do not invent a number, and do not copy a statewide TxDMV total into a city.

```
date,city,operator,est_fleet,source_name,source_url,as_of,quality,notes
```

| Column | What to write |
| --- | --- |
| `date` | The morning of the update, `YYYY-MM-DD`. |
| `city` | Same `city` string as in `tesla_cities.json`, or `All` for one cited national figure. The All cities comparison uses `All` rows instead of adding the city rows. |
| `operator` | `Waymo`, `Zoox`, `Avride`, `Nuro`, or `May Mobility`. |
| `est_fleet` | Whole number from that source. |
| `source_name` | Short name of the public source. |
| `source_url` | `https://` link. |
| `as_of` | The day the source's figure was current, `YYYY-MM-DD`. |
| `quality` | `in_service`, `company`, or `floor`. |
| `notes` | What was counted. Quote the field if it contains a comma. |

A row already in the file:

```
2026-12-12,Austin,Waymo,288,Robotaxi Tracker,https://robotaxitracker.com/cities/austin,2026-12-12,in_service,Tracker minimum: vehicles seen on the road.
```

Leave Fort Worth with no other-operator rows until a source publishes one. The app then shows Tesla only.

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
