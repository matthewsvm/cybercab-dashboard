"""Tesla Robotaxi cities.

`data/tesla_cities.json` is maintained by hand. The daily fleet collector does
not write it. Every field is optional except `city`. A missing fleet figure
stays missing: the app says "no public estimate" instead of filling one in.
"""
import json
from datetime import datetime
from pathlib import Path

from service_areas import feature_collection

ROOT = Path(__file__).resolve().parent.parent
PATH = ROOT / "data" / "tesla_cities.json"
HISTORY_PATH = ROOT / "data" / "tesla_city_history.csv"
OPERATOR_PATH = ROOT / "data" / "city_operator_estimates.csv"
OTHER_OPERATORS = ("Waymo", "Zoox", "Avride", "Nuro", "May Mobility")
ALL_CITIES = "All cities"
HISTORY_COLUMNS = (
    "date", "city", "est_fleet", "cybercab", "model_y",
    "source_name", "source_url", "quality",
)

STATUS_LABELS = {
    "driverless": "Driverless",
    "safety monitor": "Safety monitor",
    "waitlist": "Waitlist",
    "public": "Public",
    "announced": "Announced",
}

_EMPTY = {
    "updated": "",
    "overview_note": "",
    "cities": [],
    "not_operating": [],
    "error": "",
}


def load_document(path=PATH):
    path = Path(path)
    if not path.exists():
        return None
    try:
        document = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(document, dict):
        return None
    return document


def _text(value):
    if value is None:
        return ""
    return str(value).strip()


def _whole_number(value):
    """A published vehicle count. Blank, fractional, and non-numeric values are missing."""
    if isinstance(value, bool) or value is None or value == "":
        return None
    if isinstance(value, int):
        return value if value >= 0 else None
    if isinstance(value, float):
        if value >= 0 and value.is_integer():
            return int(value)
        return None
    text = str(value).strip().replace(",", "")
    if text.isdigit():
        return int(text)
    return None


def _area_sq_mi(value):
    if isinstance(value, bool) or value is None or value == "":
        return None
    try:
        number = float(str(value).strip().replace(",", ""))
    except (TypeError, ValueError):
        return None
    if number < 0:
        return None
    return number


def _http_url(value):
    text = _text(value)
    if text.startswith("http://") or text.startswith("https://"):
        return text
    return ""


def _city(raw):
    if not isinstance(raw, dict):
        return None
    city = _text(raw.get("city"))
    if not city:
        return None
    return {
        "id": _text(raw.get("id")) or city.lower().replace(" ", "-"),
        "city": city,
        "state": _text(raw.get("state")),
        "status": _text(raw.get("status")),
        "status_detail": _text(raw.get("status_detail")),
        "launch_date": _text(raw.get("launch_date")),
        "launch_source_name": _text(raw.get("launch_source_name")),
        "launch_source_url": _http_url(raw.get("launch_source_url")),
        "vehicles": _text(raw.get("vehicles")),
        "service_area_key": _text(raw.get("service_area_key")),
        "service_area_source_name": _text(raw.get("service_area_source_name")),
        "service_area_source_url": _http_url(raw.get("service_area_source_url")),
        "service_area_as_of": _text(raw.get("service_area_as_of")),
        "service_area_sq_mi": _area_sq_mi(raw.get("service_area_sq_mi")),
        "service_area_sq_mi_as_of": _text(raw.get("service_area_sq_mi_as_of")),
        "service_area_sq_mi_source_name": _text(raw.get("service_area_sq_mi_source_name")),
        "service_area_sq_mi_source_url": _http_url(raw.get("service_area_sq_mi_source_url")),
        "service_area_note": _text(raw.get("service_area_note")),
        "est_fleet": _whole_number(raw.get("est_fleet")),
        "est_fleet_min": _whole_number(raw.get("est_fleet_min")),
        "est_label": _text(raw.get("est_label")),
        "est_source_name": _text(raw.get("est_source_name")),
        "est_source_url": _http_url(raw.get("est_source_url")),
        "est_as_of": _text(raw.get("est_as_of")),
        "notes": _text(raw.get("notes")),
    }


def _sort_key(city):
    launch = city["launch_date"]
    try:
        datetime.strptime(launch, "%Y-%m-%d")
    except ValueError:
        return (1, "9999-99-99", city["city"].lower())
    return (0, launch, city["city"].lower())


def _pending(raw):
    if not isinstance(raw, dict):
        return None
    city = _text(raw.get("city"))
    if not city:
        return None
    return {
        "city": city,
        "state": _text(raw.get("state")),
        "status": _text(raw.get("status")),
        "notes": _text(raw.get("notes")),
        "source_name": _text(raw.get("source_name")),
        "source_url": _http_url(raw.get("source_url")),
    }


def normalize(document):
    document = document if isinstance(document, dict) else {}
    cities = []
    for raw in document.get("cities") or []:
        city = _city(raw)
        if city:
            cities.append(city)
    cities.sort(key=_sort_key)
    pending = []
    for raw in document.get("not_operating") or []:
        item = _pending(raw)
        if item:
            pending.append(item)
    return {
        "updated": _text(document.get("updated")),
        "overview_note": _text(document.get("overview_note")),
        "cities": cities,
        "not_operating": pending,
    }


def load_cities(path=PATH):
    document = load_document(path)
    if document is None:
        empty = dict(_EMPTY)
        empty["error"] = "City file is missing or is not valid JSON."
        return empty
    normalized = normalize(document)
    normalized["error"] = ""
    return normalized


def status_label(city):
    raw = _text(city.get("status"))
    if not raw:
        return "Not published"
    return STATUS_LABELS.get(raw.lower(), raw)


def format_date(value):
    text = _text(value)
    if not text:
        return ""
    try:
        parsed = datetime.strptime(text, "%Y-%m-%d")
    except ValueError:
        return text
    return f"{parsed.strftime('%b')} {parsed.day}, {parsed.year}"


def format_sq_mi(value):
    if value is None:
        return ""
    number = float(value)
    if number.is_integer():
        return f"{int(number):,} sq mi"
    return f"{number:,.1f} sq mi"


def estimate_text(city):
    """The figure to show. Missing data stays the words 'no public estimate'."""
    if city.get("est_fleet") is not None:
        return f"{int(city['est_fleet']):,}"
    if city.get("est_fleet_min") is not None:
        return f"at least {int(city['est_fleet_min']):,}"
    return "no public estimate"


def has_estimate(city):
    return estimate_text(city) != "no public estimate"


def count_kind(city):
    """Short overview label. An in-service note that mentions a region stays in-service."""
    label = _text(city.get("est_label")).lower()
    if "floor" in label:
        return "Tracker floor"
    if "supervised" in label:
        return "Supervised tracker count"
    if "in-service" in label:
        return "Tracker in-service count"
    if "lookup" in label or "region" in label:
        return "Tesla region assignment"
    return _text(city.get("est_label")) or "—"


def polygon_is_older(city):
    polygon = city.get("service_area_as_of") or ""
    measured = city.get("service_area_sq_mi_as_of") or ""
    if not polygon or not measured:
        return False
    return polygon < measured


def tesla_features(document, keys=None):
    """Tesla polygons from the cached service-area file. `keys` limits the set."""
    empty = {"type": "FeatureCollection", "features": []}
    if not document:
        return empty, []
    geojson, rows = feature_collection(document)
    wanted = None if keys is None else {key for key in keys if key}
    by_key = {row["key"]: row for row in rows}
    features = []
    kept = []
    for feature in geojson.get("features") or []:
        props = feature.get("properties") or {}
        if props.get("provider") != "Tesla":
            continue
        key = props.get("key")
        if wanted is not None and key not in wanted:
            continue
        features.append(feature)
        if key in by_key:
            kept.append(by_key[key])
    return {"type": "FeatureCollection", "features": features}, kept


def area_record(document, key):
    if not document or not key:
        return None
    for area in document.get("areas") or []:
        if area.get("key") == key:
            return area
    return None


def normalize_city_selection(picks, previous=None):
    """Multi-select rules. All cities is exclusive. An empty pick means all cities."""
    picks = [str(item).strip() for item in (picks or []) if str(item).strip()]
    previous = [str(item).strip() for item in (previous or []) if str(item).strip()]
    if not picks:
        return [ALL_CITIES]
    if ALL_CITIES in picks and ALL_CITIES not in previous:
        return [ALL_CITIES]
    if ALL_CITIES in picks:
        rest = [item for item in picks if item != ALL_CITIES]
        return rest or [ALL_CITIES]
    return picks


def load_city_history(path=HISTORY_PATH):
    """Per-city estimate rows. A missing file or a blank fleet cell stays blank."""
    path = Path(path)
    if not path.exists():
        return []
    import csv
    rows = []
    try:
        handle = path.open(newline="", encoding="utf-8")
    except OSError:
        return []
    with handle:
        reader = csv.DictReader(handle)
        for raw in reader:
            if not isinstance(raw, dict):
                continue
            city = _text(raw.get("city"))
            date = _text(raw.get("date"))
            if not city or not date:
                continue
            rows.append({
                "date": date,
                "city": city,
                "est_fleet": _whole_number(raw.get("est_fleet")),
                "cybercab": _whole_number(raw.get("cybercab")),
                "model_y": _whole_number(raw.get("model_y")),
                "source_name": _text(raw.get("source_name")),
                "source_url": _http_url(raw.get("source_url")),
                "quality": _text(raw.get("quality")),
            })
    rows.sort(key=lambda row: (row["date"], row["city"].lower()))
    return rows


def load_operator_estimates(path=OPERATOR_PATH):
    """Cited per-city figures for operators other than Tesla. Tesla stays in the city history file."""
    path = Path(path)
    if not path.exists():
        return []
    import csv
    rows = []
    try:
        handle = path.open(newline="", encoding="utf-8")
    except OSError:
        return []
    with handle:
        reader = csv.DictReader(handle)
        for raw in reader:
            if not isinstance(raw, dict):
                continue
            city = _text(raw.get("city"))
            operator = _text(raw.get("operator"))
            date = _text(raw.get("date"))
            if not city or not operator or not date:
                continue
            rows.append({
                "date": date,
                "city": city,
                "operator": operator,
                "est_fleet": _whole_number(raw.get("est_fleet")),
                "source_name": _text(raw.get("source_name")),
                "source_url": _http_url(raw.get("source_url")),
                "as_of": _text(raw.get("as_of")),
                "quality": _text(raw.get("quality")),
                "notes": _text(raw.get("notes")),
            })
    rows.sort(key=lambda row: (row["date"], row["city"].lower(), row["operator"].lower()))
    return rows


def latest_by_city(rows):
    latest = {}
    for row in rows:
        current = latest.get(row["city"])
        if current is None or row["date"] >= current["date"]:
            latest[row["city"]] = row
    return latest


def selection_totals(cities, history_rows):
    """Sum the latest Tesla estimate for the chosen cities.

    Dallas's region assignment already includes Fort Worth, so Fort Worth is left
    out of that sum. A floor anywhere in the sum makes the total a lower bound.
    Cybercab and Model Y are summed only when every included city publishes that split.
    """
    latest = latest_by_city(history_rows)
    dallas = latest.get("Dallas")
    dallas_included = any(city["city"] == "Dallas" for city in cities) and (
        dallas is not None and dallas.get("quality") == "region_assignment"
    )
    included = []
    excluded = []
    for city in cities:
        if city["city"] == "Fort Worth" and dallas_included:
            excluded.append("Fort Worth")
            continue
        included.append(city)
    total = 0
    have_total = False
    is_floor = False
    cybercab = 0
    model_y = 0
    cyber_known = 0
    model_known = 0
    cyber_missing = 0
    model_missing = 0
    for city in included:
        row = latest.get(city["city"])
        if row is None or row["est_fleet"] is None:
            cyber_missing += 1
            model_missing += 1
            continue
        have_total = True
        total += row["est_fleet"]
        if row["quality"] == "floor":
            is_floor = True
        if row["cybercab"] is None:
            cyber_missing += 1
        else:
            cybercab += row["cybercab"]
            cyber_known += 1
        if row["model_y"] is None:
            model_missing += 1
        else:
            model_y += row["model_y"]
            model_known += 1
    return {
        "total": total if have_total else None,
        "is_floor": is_floor,
        "cybercab": cybercab if cyber_known else None,
        "model_y": model_y if model_known else None,
        "cybercab_partial": cyber_known > 0 and cyber_missing > 0,
        "model_y_partial": model_known > 0 and model_missing > 0,
        "excluded": excluded,
        "included": [city["city"] for city in included],
    }


FORMULA_CHANGE_DATE = "2026-12-28"
FORMULA_CHANGE_NOTE = (
    "On Dec 28, 2026, the All cities formula changed from the sum of per-city estimates to "
    "max(Texas registry, Texas cities sum) + non-Texas cities. "
    "On that day, the old formula gave at least 3,537 and the new formula gave at least 4,039. "
    "The +502 difference is a methodology change that includes Texas registry vehicles not assigned "
    "to a tracked city, not a one-day fleet jump. Chart points before Dec 28, 2026 keep the previous city-sum formula."
)
# Used only when a city has no state in its metadata.
_FALLBACK_TEXAS_CITIES = {"austin", "dallas", "fort worth", "houston", "san antonio"}


def is_texas_city(city):
    state = _text(city.get("state")).upper()
    if state:
        return state in ("TX", "TEXAS")
    return _text(city.get("city")).lower() in _FALLBACK_TEXAS_CITIES


def all_cities_totals(cities, history_rows, texas_registry):
    """max(Texas registry, Texas cities sum) + every non-Texas operating city.

    Fort Worth is dropped from the Texas cities sum when Dallas's region assignment
    is included. Model splits remain the published per-city splits.
    """
    base = selection_totals(cities, history_rows)
    texas = selection_totals([city for city in cities if is_texas_city(city)], history_rows)
    other = selection_totals([city for city in cities if not is_texas_city(city)], history_rows)
    texas_sum = texas["total"] or 0
    other_sum = other["total"] or 0
    registry = _whole_number(texas_registry)
    texas_used = texas_sum if registry is None else max(registry, texas_sum)
    unassigned = max(registry - texas_sum, 0) if registry is not None else 0
    result = dict(base)
    result.update({
        "total": texas_used + other_sum if base["total"] is not None else None,
        "city_sum": base["total"],
        "texas_registry": registry,
        "texas_cities": texas_sum,
        "texas_used": texas_used,
        "non_texas": other_sum,
        "unassigned_texas": unassigned,
    })
    return result


def registry_as_of(registry_by_date, date):
    """Latest registry count on or before date. Never use a later day's registry."""
    available = [
        day for day, value in registry_by_date.items()
        if day <= date and _whole_number(value) is not None
    ]
    if not available:
        return None, None
    day = max(available)
    return _whole_number(registry_by_date[day]), day


def all_cities_series(cities, history_rows, registry_by_date):
    """Daily All cities estimates. The new formula starts on Dec 28, 2026."""
    by_date = {}
    for row in history_rows:
        by_date.setdefault(row["date"], []).append(row)
    points = []
    for date, rows in sorted(by_date.items()):
        if date < FORMULA_CHANGE_DATE:
            day = selection_totals(cities, rows)
        else:
            registry, registry_date = registry_as_of(registry_by_date, date)
            day = all_cities_totals(cities, rows, registry)
            day["registry_date"] = registry_date
        if day["total"] is None:
            continue
        points.append({"date": date, **day})
    return points


def format_estimate_number(value, is_floor=False):
    if value is None:
        return "no public estimate"
    text = f"{int(value):,}"
    if is_floor:
        return f"at least {text}"
    return text


def format_split_number(value):
    if value is None:
        return "not split"
    return f"{int(value):,}"
