"""The city files stay well formed as each morning's counts change.

Counts and dates are not pinned. A new row is valid when its types, sources,
and relationships to the other files still hold.
"""
import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from tesla_cities import (
    all_cities_series,
    all_cities_totals,
    is_texas_city,
    ALL_CITIES,
    HISTORY_PATH,
    OPERATOR_PATH,
    OTHER_OPERATORS,
    PATH,
    STATUS_LABELS,
    estimate_text,
    has_estimate,
    latest_by_city,
    load_cities,
    load_city_history,
    load_operator_estimates,
    normalize,
    normalize_city_selection,
    selection_totals,
)

HISTORY_QUALITIES = {"region_assignment", "in_service", "supervised", "floor"}
OPERATOR_QUALITIES = {"in_service", "company", "floor"}
# The history file starts on this morning. Later days append. Earlier days are backfill.
HISTORY_START = "2026-12-12"


def _iso_date(value):
    if not isinstance(value, str) or len(value) != 10:
        return False
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        return False
    return True


class TeslaCityTests(unittest.TestCase):
    def test_seed_file_lists_the_operating_cities(self):
        loaded = load_cities(PATH)
        self.assertEqual(loaded["error"], "")
        self.assertTrue(loaded["cities"])
        self.assertTrue(_iso_date(loaded["updated"]))
        names = []
        for city in loaded["cities"]:
            self.assertTrue(city["city"])
            self.assertNotIn(city["city"], names)
            names.append(city["city"])
            self.assertEqual(len(city["state"]), 2)
            self.assertIn(city["status"], STATUS_LABELS)
            self.assertTrue(_iso_date(city["launch_date"]))
            fleet = city["est_fleet"]
            floor = city["est_fleet_min"]
            self.assertTrue(fleet is None or (isinstance(fleet, int) and fleet >= 0))
            self.assertTrue(floor is None or (isinstance(floor, int) and floor >= 0))
            # A point estimate and a floor are different claims. Do not store both.
            self.assertTrue(fleet is None or floor is None)
            if not has_estimate(city):
                self.assertEqual(estimate_text(city), "no public estimate")
                continue
            self.assertTrue(city["est_source_name"])
            self.assertTrue(city["est_source_url"].startswith("https://"))
            self.assertTrue(_iso_date(city["est_as_of"]))
            self.assertLessEqual(city["est_as_of"], loaded["updated"])
            if fleet is None:
                self.assertEqual(estimate_text(city), f"at least {floor:,}")
            else:
                self.assertEqual(estimate_text(city), f"{fleet:,}")
        pending = {item["city"] for item in loaded["not_operating"]}
        self.assertTrue(pending.isdisjoint(names))
        for item in loaded["not_operating"]:
            self.assertTrue(item["city"])
            self.assertIn(item["status"], STATUS_LABELS)

    def test_missing_estimate_stays_unpublished(self):
        loaded = normalize({
            "cities": [
                {"city": "Example", "state": "TX"},
                {"city": "Rounded", "est_fleet": "about 40", "est_fleet_min": ""},
                {"city": "Floor", "est_fleet": None, "est_fleet_min": "12"},
                {"city": ""},
                "not a city",
            ]
        })
        by_name = {city["city"]: city for city in loaded["cities"]}
        self.assertEqual(set(by_name), {"Example", "Rounded", "Floor"})
        self.assertEqual(estimate_text(by_name["Example"]), "no public estimate")
        self.assertFalse(has_estimate(by_name["Example"]))
        self.assertIsNone(by_name["Rounded"]["est_fleet"])
        self.assertEqual(estimate_text(by_name["Rounded"]), "no public estimate")
        self.assertEqual(by_name["Floor"]["est_fleet_min"], 12)
        self.assertEqual(estimate_text(by_name["Floor"]), "at least 12")

    def test_bad_file_does_not_raise(self):
        with tempfile.TemporaryDirectory() as directory:
            missing = Path(directory) / "absent.json"
            self.assertIn("missing", load_cities(missing)["error"])
            broken = Path(directory) / "broken.json"
            broken.write_text("{", encoding="utf-8")
            self.assertIn("not valid", load_cities(broken)["error"])
            wrong = Path(directory) / "list.json"
            wrong.write_text("[]", encoding="utf-8")
            self.assertIn("not valid", load_cities(wrong)["error"])

    def test_extra_and_partial_fields_are_kept_when_usable(self):
        loaded = normalize({
            "updated": "2026-12-12",
            "cities": [{
                "city": "Partial",
                "state": "TX",
                "status": "driverless",
                "est_fleet": 10.0,
                "service_area_sq_mi": "12.5",
                "launch_source_url": "not a url",
                "researcher_note": "ignored",
            }],
        })
        city = loaded["cities"][0]
        self.assertEqual(city["est_fleet"], 10)
        self.assertEqual(city["service_area_sq_mi"], 12.5)
        self.assertEqual(city["launch_source_url"], "")
        self.assertNotIn("researcher_note", city)
        self.assertEqual(loaded["updated"], "2026-12-12")

    def test_city_history_matches_the_city_file(self):
        loaded = load_cities(PATH)
        rows = load_city_history(HISTORY_PATH)
        self.assertTrue(rows)
        operating = {city["city"] for city in loaded["cities"]}
        seen = set()
        for row in rows:
            self.assertIn(row["city"], operating)
            self.assertTrue(_iso_date(row["date"]))
            self.assertGreaterEqual(row["date"], HISTORY_START)
            self.assertLessEqual(row["date"], loaded["updated"])
            self.assertNotIn((row["date"], row["city"]), seen)
            seen.add((row["date"], row["city"]))
            self.assertIsInstance(row["est_fleet"], int)
            self.assertGreaterEqual(row["est_fleet"], 0)
            self.assertIn(row["quality"], HISTORY_QUALITIES)
            self.assertTrue(row["source_name"])
            self.assertTrue(row["source_url"].startswith("https://"))
            cab, model_y = row["cybercab"], row["model_y"]
            self.assertEqual(cab is None, model_y is None)
            if cab is not None:
                self.assertGreaterEqual(cab, 0)
                self.assertGreaterEqual(model_y, 0)
                self.assertEqual(cab + model_y, row["est_fleet"])
        latest = latest_by_city(rows)
        self.assertEqual(max(row["date"] for row in rows), loaded["updated"])
        for city in loaded["cities"]:
            if not has_estimate(city):
                continue
            row = latest[city["city"]]
            self.assertEqual(row["date"], loaded["updated"])
            if row["quality"] == "floor":
                self.assertIsNone(city["est_fleet"])
                self.assertEqual(city["est_fleet_min"], row["est_fleet"])
            else:
                self.assertEqual(city["est_fleet"], row["est_fleet"])
                self.assertIsNone(city["est_fleet_min"])

    def test_all_cities_selection_is_exclusive(self):
        self.assertEqual(normalize_city_selection([], [ALL_CITIES]), [ALL_CITIES])
        self.assertEqual(
            normalize_city_selection([ALL_CITIES, "Austin, TX"], [ALL_CITIES]),
            ["Austin, TX"],
        )
        self.assertEqual(
            normalize_city_selection(["Austin, TX", ALL_CITIES], ["Austin, TX"]),
            [ALL_CITIES],
        )
        self.assertEqual(
            normalize_city_selection(["Austin, TX", "Miami, FL"], ["Austin, TX"]),
            ["Austin, TX", "Miami, FL"],
        )

    def test_dallas_region_is_not_added_to_fort_worth(self):
        cities = load_cities(PATH)["cities"]
        history = load_city_history(HISTORY_PATH)
        latest = latest_by_city(history)
        dallas = latest["Dallas"]
        worth = latest["Fort Worth"]
        chosen = [city for city in cities if city["city"] in ("Dallas", "Fort Worth")]
        totals = selection_totals(chosen, history)
        if dallas["quality"] == "region_assignment":
            self.assertEqual(totals["excluded"], ["Fort Worth"])
            self.assertEqual(totals["total"], dallas["est_fleet"])
            self.assertNotIn("Fort Worth", totals["included"])
            self.assertEqual(totals["cybercab"], dallas["cybercab"])
            self.assertEqual(totals["model_y"], dallas["model_y"])
        else:
            self.assertEqual(totals["excluded"], [])
            self.assertEqual(totals["total"], dallas["est_fleet"] + worth["est_fleet"])

    def test_a_floor_makes_the_sum_a_lower_bound_and_a_missing_split_stays_partial(self):
        cities = [
            {"city": "Austin"},
            {"city": "Orlando"},
        ]
        history = [
            {"date": "2026-12-13", "city": "Austin", "est_fleet": 10, "cybercab": 7, "model_y": 3, "quality": "region_assignment"},
            {"date": "2026-12-13", "city": "Orlando", "est_fleet": 4, "cybercab": None, "model_y": None, "quality": "floor"},
        ]
        totals = selection_totals(cities, history)
        self.assertEqual(totals["total"], 14)
        self.assertTrue(totals["is_floor"])
        self.assertEqual(totals["cybercab"], 7)
        self.assertTrue(totals["cybercab_partial"])
        self.assertEqual(totals["model_y"], 3)
        self.assertTrue(totals["model_y_partial"])

        dallas_region = [
            {"date": "2026-12-13", "city": "Dallas", "est_fleet": 100, "cybercab": 60, "model_y": 40, "quality": "region_assignment"},
            {"date": "2026-12-13", "city": "Fort Worth", "est_fleet": 9, "cybercab": None, "model_y": None, "quality": "in_service"},
        ]
        excluded = selection_totals([{"city": "Dallas"}, {"city": "Fort Worth"}], dallas_region)
        self.assertEqual(excluded["total"], 100)
        self.assertEqual(excluded["excluded"], ["Fort Worth"])
        self.assertEqual(excluded["cybercab"], 60)

        separate = [
            {"date": "2026-12-13", "city": "Dallas", "est_fleet": 100, "cybercab": None, "model_y": None, "quality": "in_service"},
            {"date": "2026-12-13", "city": "Fort Worth", "est_fleet": 9, "cybercab": None, "model_y": None, "quality": "in_service"},
        ]
        added = selection_totals([{"city": "Dallas"}, {"city": "Fort Worth"}], separate)
        self.assertEqual(added["excluded"], [])
        self.assertEqual(added["total"], 109)

    def test_other_operator_counts_are_cited_and_national_is_not_a_city_sum(self):
        loaded = load_cities(PATH)
        known = {city["city"] for city in loaded["cities"]}
        known.update(item["city"] for item in loaded["not_operating"])
        rows = load_operator_estimates(OPERATOR_PATH)
        self.assertTrue(rows)
        seen = set()
        city_sums = {}
        national = {}
        for row in rows:
            self.assertTrue(row["city"] == "All" or row["city"] in known)
            self.assertIn(row["operator"], OTHER_OPERATORS)
            self.assertNotEqual(row["operator"], "Tesla")
            self.assertTrue(_iso_date(row["date"]))
            self.assertGreaterEqual(row["date"], HISTORY_START)
            self.assertTrue(_iso_date(row["as_of"]))
            self.assertIsInstance(row["est_fleet"], int)
            self.assertGreaterEqual(row["est_fleet"], 0)
            self.assertIn(row["quality"], OPERATOR_QUALITIES)
            self.assertTrue(row["source_name"])
            self.assertTrue(row["source_url"].startswith("https://"))
            key = (row["date"], row["city"], row["operator"])
            self.assertNotIn(key, seen)
            seen.add(key)
            bucket = national if row["city"] == "All" else city_sums
            bucket[(row["date"], row["operator"])] = bucket.get((row["date"], row["operator"]), 0) + row["est_fleet"]
        self.assertTrue(national)
        for key, total in national.items():
            if key in city_sums:
                self.assertNotEqual(total, city_sums[key])

    def test_header_cartoons_are_local_drawings(self):
        vehicles = Path(__file__).resolve().parent.parent / "assets" / "vehicles"
        self.assertTrue((vehicles / "cybercab-cartoon.png").is_file())
        self.assertTrue((vehicles / "model-y-cartoon.png").is_file())
        self.assertFalse((vehicles / "credits.json").exists())
        self.assertFalse((vehicles / "cybercab.jpg").exists())
        self.assertFalse((vehicles / "model-y.jpg").exists())

    def test_seed_json_is_an_object(self):
        document = json.loads(PATH.read_text())
        self.assertIsInstance(document["cities"], list)
        self.assertEqual(document["schema_version"], 1)


class AllCitiesFormulaTests(unittest.TestCase):
    def setUp(self):
        values = [
            ("Austin", "TX", 1262, "region_assignment"),
            ("Dallas", "TX", 810, "region_assignment"),
            ("Houston", "TX", 178, "region_assignment"),
            ("San Antonio", "TX", 110, "region_assignment"),
            ("Fort Worth", "TX", 65, "in_service"),
            ("Bay Area", "CA", 846, "supervised"),
            ("Miami", "FL", 293, "in_service"),
            ("Orlando", "FL", 10, "floor"),
            ("Tampa", "FL", 28, "in_service"),
        ]
        self.cities = [{"city": city, "state": state} for city, state, _, _ in values]
        self.values = values
        self.rows = self.day("2026-12-28")

    def day(self, date):
        return [
            {"date": date, "city": city, "est_fleet": count, "cybercab": None,
             "model_y": None, "quality": quality}
            for city, _, count, quality in self.values
        ]

    def test_registry_above_texas_cities_includes_unassigned_vehicles(self):
        totals = all_cities_totals(self.cities, self.rows, 2862)
        self.assertEqual(totals["texas_cities"], 2360)
        self.assertEqual(totals["non_texas"], 1177)
        self.assertEqual(totals["unassigned_texas"], 502)
        self.assertEqual(totals["city_sum"], 3537)
        self.assertEqual(totals["total"], 4039)
        self.assertTrue(totals["is_floor"])

    def test_texas_cities_at_or_above_registry_use_city_sum(self):
        for registry in (2000, 2360):
            with self.subTest(registry=registry):
                totals = all_cities_totals(self.cities, self.rows, registry)
                self.assertEqual(totals["total"], 2360 + 1177)
                self.assertEqual(totals["unassigned_texas"], 0)
                self.assertTrue(totals["is_floor"])

    def test_fort_worth_excluded_only_with_dallas_region_assignment(self):
        for registry in (2000, 2862):
            with self.subTest(registry=registry):
                totals = all_cities_totals(self.cities, self.rows, registry)
                self.assertEqual(totals["excluded"], ["Fort Worth"])
                self.assertNotIn("Fort Worth", totals["included"])
                self.assertEqual(totals["texas_cities"], 2360)
                self.assertEqual(totals["total"], max(registry, 2360) + 1177)
        separate = [dict(row, quality="in_service") if row["city"] == "Dallas" else row
                    for row in self.rows]
        totals = all_cities_totals(self.cities, separate, 2000)
        self.assertEqual(totals["excluded"], [])
        self.assertEqual(totals["texas_cities"], 2360 + 65)
        self.assertEqual(totals["total"], 2360 + 65 + 1177)

    def test_series_switches_formula_on_december_28(self):
        rows = self.day("2026-12-25") + self.day("2026-12-27") + self.day("2026-12-28") + self.day("2026-12-29")
        registry = {"2026-12-25": 2862, "2026-12-27": 2862, "2026-12-28": 2862, "2026-12-29": 2900}
        series = all_cities_series(self.cities, rows, registry)
        self.assertEqual(
            [(point["date"], point["total"]) for point in series],
            [("2026-12-25", 3537), ("2026-12-27", 3537), ("2026-12-28", 4039), ("2026-12-29", 4077)],
        )
        self.assertTrue(all(point["is_floor"] for point in series))

    def test_series_uses_only_earlier_registry_when_same_day_is_missing(self):
        rows = self.day("2026-12-28") + self.day("2026-12-29")
        series = all_cities_series(self.cities, rows, {"2026-12-27": 2800, "2026-12-30": 5000})
        self.assertEqual([point["total"] for point in series], [2800 + 1177, 2800 + 1177])
        self.assertEqual([point["registry_date"] for point in series], ["2026-12-27", "2026-12-27"])
        missing = all_cities_series(self.cities, rows, {"2026-12-30": 5000})
        self.assertEqual([point["total"] for point in missing], [3537, 3537])

    def test_state_metadata_future_cities_and_missing_state_fallback(self):
        cities = self.cities + [{"city": "Las Vegas", "state": "NV"}, {"city": "El Paso", "state": "TX"}]
        extra = [
            {"date": "2026-12-28", "city": "Las Vegas", "est_fleet": 20, "cybercab": None,
             "model_y": None, "quality": "in_service"},
            {"date": "2026-12-28", "city": "El Paso", "est_fleet": 5, "cybercab": None,
             "model_y": None, "quality": "in_service"},
        ]
        totals = all_cities_totals(cities, self.rows + extra, 2000)
        self.assertEqual(totals["texas_cities"], 2365)
        self.assertEqual(totals["non_texas"], 1197)
        self.assertEqual(totals["total"], 3562)
        self.assertTrue(is_texas_city({"city": "Austin"}))
        self.assertTrue(is_texas_city({"city": "El Paso", "state": "TX"}))
        self.assertFalse(is_texas_city({"city": "Austin", "state": "MN"}))
        self.assertFalse(is_texas_city({"city": "Miami", "state": ""}))

    def test_selected_cities_keep_plain_sum_and_missing_data_stays_missing(self):
        austin = [city for city in self.cities if city["city"] == "Austin"]
        pair = [city for city in self.cities if city["city"] in ("Austin", "Miami")]
        self.assertEqual(selection_totals(austin, self.rows)["total"], 1262)
        self.assertEqual(selection_totals(pair, self.rows)["total"], 1262 + 293)
        self.assertIsNone(all_cities_totals(self.cities, [], 2862)["total"])
        self.assertEqual(all_cities_totals(self.cities, self.rows, None)["total"], 3537)
        no_floor = [dict(row, quality="in_service") if row["quality"] == "floor" else row
                    for row in self.rows]
        self.assertFalse(all_cities_totals(self.cities, no_floor, 2862)["is_floor"])


if __name__ == "__main__":
    unittest.main()
