"""The city file loads when fields are missing, and never invents a fleet count."""
import json
import tempfile
import unittest
from pathlib import Path

from tesla_cities import (
    PATH,
    count_kind,
    estimate_text,
    has_estimate,
    load_cities,
    load_photos,
    normalize,
    polygon_is_older,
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

    def test_vehicle_photos_carry_a_commons_credit(self):
        photos = load_photos()
        self.assertEqual([photo["vehicle"] for photo in photos], ["Cybercab", "Model Y"])
        for photo in photos:
            self.assertTrue(Path(photo["path"]).is_file())
            self.assertIn("CC BY", photo["license"])
            self.assertTrue(photo["license_url"].startswith("https://creativecommons.org/"))
            self.assertIn("commons.wikimedia.org", photo["source_url"])
            self.assertTrue(photo["author"])
            self.assertTrue(photo["changes"])

    def test_seed_json_is_an_object(self):
        document = json.loads(PATH.read_text())
        self.assertIsInstance(document["cities"], list)
        self.assertEqual(document["schema_version"], 1)


if __name__ == "__main__":
    unittest.main()
