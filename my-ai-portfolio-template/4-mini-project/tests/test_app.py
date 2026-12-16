import sys
import unittest
from pathlib import Path
from datetime import date, timedelta
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import validate_data, identify_due_vehicles


class FleetAdvisorTests(unittest.TestCase):
    def setUp(self):
        today = date(2026, 12, 14)
        self.data = pd.DataFrame({
            "vehicle_id": ["DIST", "TIME", "OK", "BOTH"],
            "vehicle_type": ["Bus", "Van", "Car", "Bus"],
            "service_date": [
                (today - timedelta(days=30)).isoformat(),
                (today - timedelta(days=180)).isoformat(),
                (today - timedelta(days=20)).isoformat(),
                (today - timedelta(days=200)).isoformat(),
            ],
            "odometer_km": [10000, 20000, 30000, 40000],
            "current_km": [20000, 22000, 35000, 51000],
            "service_type": ["Oil change", "Brake", "Tyre", "General"],
            "cost": [5000, 3000, 1500, 7000],
        })
        self.today = today

    def test_distance_due(self):
        clean, _ = validate_data(self.data)
        result = identify_due_vehicles(clean, self.today).set_index("vehicle_id")
        self.assertEqual(result.loc["DIST", "due_reason"], "Distance")

    def test_time_due(self):
        clean, _ = validate_data(self.data)
        result = identify_due_vehicles(clean, self.today).set_index("vehicle_id")
        self.assertEqual(result.loc["TIME", "due_reason"], "Time")

    def test_not_due(self):
        clean, _ = validate_data(self.data)
        result = identify_due_vehicles(clean, self.today).set_index("vehicle_id")
        self.assertFalse(bool(result.loc["OK", "is_due"]))

    def test_both_due_rules(self):
        clean, _ = validate_data(self.data)
        result = identify_due_vehicles(clean, self.today).set_index("vehicle_id")
        self.assertEqual(result.loc["BOTH", "due_reason"], "Distance and time")

    def test_missing_service_history_flagged(self):
        data = self.data.copy()
        data.loc[0, "service_date"] = None
        clean, issues = validate_data(data)
        self.assertTrue(any("service history unavailable" in item for item in issues))
        self.assertNotIn("DIST", clean["vehicle_id"].tolist())

    def test_odometer_lower_than_service_odometer_flagged(self):
        data = self.data.copy()
        data.loc[0, "current_km"] = 9000
        clean, issues = validate_data(data)
        self.assertTrue(any("lower than odometer" in item for item in issues))
        self.assertNotIn("DIST", clean["vehicle_id"].tolist())

    def test_missing_column_rejected(self):
        with self.assertRaises(ValueError):
            validate_data(self.data.drop(columns=["cost"]))

    def test_empty_file_rejected(self):
        with self.assertRaises(ValueError):
            validate_data(pd.DataFrame())

    def test_exact_10000_km_threshold_is_due(self):
        data = self.data.iloc[[0]].copy()
        data.loc[:, "service_date"] = (self.today - timedelta(days=10)).isoformat()
        data.loc[:, "current_km"] = data["odometer_km"] + 10000
        clean, _ = validate_data(data)
        result = identify_due_vehicles(clean, self.today)
        self.assertTrue(bool(result.iloc[0]["is_due"]))

    def test_exact_180_day_threshold_is_due(self):
        data = self.data.iloc[[0]].copy()
        data.loc[:, "service_date"] = (self.today - timedelta(days=180)).isoformat()
        data.loc[:, "current_km"] = data["odometer_km"] + 1000
        clean, _ = validate_data(data)
        result = identify_due_vehicles(clean, self.today)
        self.assertTrue(bool(result.iloc[0]["is_due"]))


if __name__ == "__main__":
    unittest.main()
