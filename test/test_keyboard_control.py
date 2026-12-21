"""Check the keyboard command presets without ROS or physical hardware."""
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('keyboard_control', Path(__file__).resolve().parents[1] / 'keyboard-control.py')
keyboard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(keyboard)


class KeyboardControlTest(unittest.TestCase):
    def test_forward_and_turn_are_independent(self):
        settings = keyboard.SpeedSettings()
        self.assertEqual(settings.command('i'), (0.05, 0.0))
        self.assertEqual(settings.command(','), (-0.05, 0.0))
        self.assertEqual(settings.command('j'), (0.0, 0.2))
        self.assertEqual(settings.command('l'), (0.0, -0.2))
        self.assertEqual(settings.command('k'), (0.0, 0.0))
        self.assertEqual(settings.command('w'), (0.0, 0.0))

    def test_speed_level_can_exceed_initial_preset_and_reset(self):
        settings = keyboard.SpeedSettings()
        for _ in range(100):
            settings.adjust(10)
        self.assertEqual(settings.percent, 1100)
        settings.reset()
        self.assertEqual(settings.percent, 100)
        settings.adjust(-10)
        self.assertAlmostEqual(settings.command('i')[0], 0.045)
        for _ in range(8):
            settings.adjust(-10)
        self.assertEqual(settings.percent, 10)
        for _ in range(6):
            settings.adjust(-10)
        self.assertAlmostEqual(settings.command('i')[0], 0.002)
        self.assertAlmostEqual(settings.command('j')[1], 0.008)
        settings.adjust(10)
        self.assertEqual(settings.percent, 5)
        for _ in range(100):
            settings.adjust(-10)
        self.assertEqual(settings.percent, 1)
        self.assertAlmostEqual(settings.command('j')[1], 0.002)

    def test_display_uses_readable_units(self):
        description = keyboard.SpeedSettings().describe()
        self.assertIn('50.000 mm/s', description)
        self.assertIn('11.459 deg/s (0.20000 rad/s)', description)


if __name__ == '__main__':
    unittest.main()
