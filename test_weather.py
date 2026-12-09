import unittest

from weather import wind_dir_he


class WindDirTests(unittest.TestCase):
    def test_cardinal_and_intercardinal(self):
        self.assertEqual(wind_dir_he(0), "צפון")
        self.assertEqual(wind_dir_he(90), "מזרח")
        self.assertEqual(wind_dir_he(180), "דרום")
        self.assertEqual(wind_dir_he(270), "מערב")
        self.assertEqual(wind_dir_he(45), "צפון-מזרח")
        self.assertEqual(wind_dir_he(359), "צפון")
        self.assertIsNone(wind_dir_he(None))


if __name__ == "__main__":
    unittest.main()
