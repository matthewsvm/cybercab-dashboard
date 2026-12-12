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
PHOTOS_PATH = ROOT / "assets" / "vehicles" / "credits.json"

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


def load_photos(path=PHOTOS_PATH):
    path = Path(path)
    if not path.exists():
        return []
    try:
        document = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return []
    raw_photos = document.get("photos") if isinstance(document, dict) else None
    photos = []
    folder = path.parent
    for raw in raw_photos or []:
        if not isinstance(raw, dict):
            continue
        file_name = _text(raw.get("file"))
        if not file_name or "/" in file_name or "\\" in file_name or file_name.startswith("."):
            continue
        image = folder / file_name
        if not image.is_file():
            continue
        photos.append({
            "path": str(image),
            "vehicle": _text(raw.get("vehicle")) or file_name,
            "caption": _text(raw.get("caption")),
            "author": _text(raw.get("author")),
            "license": _text(raw.get("license")),
            "license_url": _http_url(raw.get("license_url")),
            "source_url": _http_url(raw.get("source_url")),
            "changes": _text(raw.get("changes")),
        })
    return photos
