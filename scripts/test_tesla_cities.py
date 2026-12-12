"""The city file loads when fields are missing, and never invents a fleet count."""
import json
import tempfile
import unittest
from pathlib import Path

from tesla_cities import (
    ALL_CITIES,
    HISTORY_PATH,
    OPERATOR_PATH,
    PATH,
    count_kind,
    estimate_text,
    format_split_number,
    has_estimate,
    load_cities,
    load_city_history,
    load_operator_estimates,
    normalize,
    normalize_city_selection,
    polygon_is_older,
    selection_totals,
)


class TeslaCityTests(unittest.TestCase):
    def test_seed_file_lists_the_operating_cities(self):
        loaded = load_cities(PATH)
        self.assertEqual(loaded["error"], "")
        ids = [city["id"] for city in loaded["cities"]]
        self.assertEqual(
            ids,
            [
                "austin",
                "bay-area",
                "dallas",
                "houston",
                "miami",
                "orlando",
                "tampa",
                "fort-worth",
                "san-antonio",
            ],
        )
        by_id = {city["id"]: city for city in loaded["cities"]}
        self.assertEqual(by_id["austin"]["est_fleet"], 1097)
        self.assertEqual(by_id["austin"]["status"], "driverless")
        self.assertEqual(by_id["bay-area"]["status"], "safety monitor")
        self.assertEqual(by_id["orlando"]["est_fleet"], None)
        self.assertEqual(by_id["orlando"]["est_fleet_min"], 15)
        self.assertEqual(estimate_text(by_id["orlando"]), "at least 15")
        self.assertEqual(by_id["fort-worth"]["service_area_key"], "")
        self.assertEqual(count_kind(by_id["fort-worth"]), "Tracker in-service count")
        self.assertEqual(count_kind(by_id["dallas"]), "Tesla region assignment")
        self.assertEqual(count_kind(by_id["orlando"]), "Tracker floor")
        self.assertEqual(by_id["san-antonio"]["service_area_key"], "")
        self.assertTrue(polygon_is_older(by_id["austin"]))
        for city in loaded["cities"]:
            self.assertTrue(city["launch_date"])
            self.assertTrue(city["status"])
            self.assertTrue(has_estimate(city))
            self.assertTrue(city["est_source_name"])
            self.assertTrue(city["est_source_url"])
            self.assertTrue(city["est_as_of"])
        pending = {item["city"] for item in loaded["not_operating"]}
        self.assertEqual(pending, {"Las Vegas", "Jacksonville", "Phoenix"})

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

    def test_city_history_starts_on_dec_12_without_backfill(self):
        rows = load_city_history(HISTORY_PATH)
        self.assertEqual({row["date"] for row in rows}, {"2026-12-12"})
        by_city = {row["city"]: row for row in rows}
        self.assertEqual(set(by_city), {
            "Austin", "Bay Area", "Dallas", "Fort Worth", "Houston",
            "Miami", "Orlando", "San Antonio", "Tampa",
        })
        self.assertEqual(by_city["Austin"]["est_fleet"], 1097)
        self.assertEqual(by_city["Austin"]["cybercab"], 899)
        self.assertEqual(by_city["Austin"]["model_y"], 198)
        self.assertEqual(by_city["Houston"]["cybercab"], 0)
        self.assertEqual(by_city["Houston"]["model_y"], 178)
        self.assertIsNone(by_city["Miami"]["cybercab"])
        self.assertIsNone(by_city["Miami"]["model_y"])
        self.assertEqual(by_city["Orlando"]["est_fleet"], 15)
        self.assertEqual(by_city["Orlando"]["quality"], "floor")
        self.assertTrue(by_city["Austin"]["source_url"].startswith("https://"))
        vehicles = ROOT_VEHICLES = Path(__file__).resolve().parent.parent / "assets" / "vehicles"
        self.assertTrue((vehicles / "cybercab-cartoon.png").is_file())
        self.assertTrue((vehicles / "model-y-cartoon.png").is_file())
        self.assertFalse((vehicles / "credits.json").exists())
        self.assertFalse((vehicles / "cybercab.jpg").exists())
        self.assertFalse((vehicles / "model-y.jpg").exists())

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
        chosen = [city for city in cities if city["city"] in ("Dallas", "Fort Worth")]
        totals = selection_totals(chosen, history)
        self.assertEqual(totals["total"], 533)
        self.assertEqual(totals["excluded"], ["Fort Worth"])
        self.assertEqual(totals["cybercab"], 299)
        self.assertEqual(totals["model_y"], 234)
        self.assertFalse(totals["is_floor"])

    def test_a_floor_makes_the_sum_a_lower_bound_and_blocks_a_partial_split(self):
        cities = load_cities(PATH)["cities"]
        history = load_city_history(HISTORY_PATH)
        chosen = [city for city in cities if city["city"] in ("Austin", "Orlando")]
        totals = selection_totals(chosen, history)
        self.assertEqual(totals["total"], 1112)
        self.assertTrue(totals["is_floor"])
        self.assertEqual(totals["cybercab"], 899)
        self.assertTrue(totals["cybercab_partial"])

    def test_other_operator_counts_are_cited_and_fort_worth_has_none(self):
        rows = load_operator_estimates(OPERATOR_PATH)
        austin = [row for row in rows if row["city"] == "Austin" and row["operator"] == "Waymo"]
        self.assertEqual(len(austin), 1)
        self.assertEqual(austin[0]["est_fleet"], 288)
        self.assertTrue(austin[0]["source_url"].startswith("https://"))
        self.assertEqual(austin[0]["as_of"], "2026-12-12")
        self.assertFalse(any(row["city"] == "Fort Worth" for row in rows))
        self.assertTrue(any(row["city"] == "Bay Area" and row["operator"] == "Zoox" for row in rows))
        national = {(row["operator"], row["est_fleet"]) for row in rows if row["city"] == "All"}
        self.assertIn(("Waymo", 4781), national)
        self.assertIn(("Zoox", 99), national)

    def test_seed_json_is_an_object(self):
        document = json.loads(PATH.read_text())
        self.assertIsInstance(document["cities"], list)
        self.assertEqual(document["schema_version"], 1)


if __name__ == "__main__":
    unittest.main()
