"""Tests with a fake mouse and fake keyboard, so nothing on screen is really clicked."""
import importlib.machinery
import importlib.util
import pathlib
import time
import tkinter as tk
import types
import unittest
import unittest.mock

path = str(pathlib.Path(__file__).with_name("auto_clicker.pyw"))
loader = importlib.machinery.SourceFileLoader("auto_clicker", path)
module = importlib.util.module_from_spec(importlib.util.spec_from_loader("auto_clicker", loader))
loader.exec_module(module)


class AutoClickerTest(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.clicks = []
        self.held = None
        self.mouse = ["Left", "Right"]
        self.app = module.AutoClicker(self.root, click=self.clicks.append,
                                      key_down=lambda key: key == self.held,
                                      buttons=lambda: self.mouse)

    def set_delay(self, hours="0", minutes="0", seconds="0", milliseconds="0"):
        for value, text in zip(self.app.delay.values(), (hours, minutes, seconds, milliseconds)):
            value.set(text)

    def tearDown(self):
        self.root.destroy()

    def run_for(self, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.root.update()
            time.sleep(0.002)

    def press(self, key, hold=0.1):
        self.held = key
        self.run_for(hold)
        self.held = None
        self.run_for(0.05)

    def press_f6(self, hold=0.1):
        self.press(module.VK_F6, hold)

    def choose(self, key, name):
        self.held = key
        self.app.key_chosen(types.SimpleNamespace(keycode=key, keysym=name))
        self.run_for(0.1)
        self.held = None
        self.run_for(0.05)

    def test_f6_starts_and_stops(self):
        self.set_delay(milliseconds="15")
        self.app.button.set("Right")
        self.run_for(0.1)
        self.assertEqual(self.clicks, [])
        self.press_f6()
        self.run_for(0.5)
        self.assertGreater(len(self.clicks), 4)
        self.assertEqual(set(self.clicks), {"Right"})
        self.press_f6()
        stopped_at = len(self.clicks)
        self.run_for(0.3)
        self.assertEqual(len(self.clicks), stopped_at)

    def test_holding_f6_toggles_once(self):
        self.press_f6(hold=0.4)
        self.assertTrue(self.app.running)

    def test_bad_delay_does_not_start(self):
        for delay in ({"seconds": ""}, {"seconds": "abc"}, {"milliseconds": "14"}, {"hours": "-1"},
                      {"hours": "1", "seconds": "-1"}, {"seconds": "nan"}, {"hours": "inf"},
                      {"hours": "24", "milliseconds": "1"}):
            self.set_delay(**delay)
            self.press_f6(hold=0.05)
            self.assertFalse(self.app.running, delay)
        self.assertEqual(self.clicks, [])

    def test_20_ms_is_accurate(self):
        self.set_delay(milliseconds="20")
        self.app.toggle()
        self.run_for(2)
        self.app.toggle()
        self.assertGreater(len(self.clicks), 80)
        self.assertLessEqual(len(self.clicks), 102)

    def test_choosing_a_hotkey(self):
        k = 0x4B
        self.app.choose_key()
        self.press_f6()
        self.assertFalse(self.app.running, "the old key must do nothing while choosing")
        self.choose(0x35, "5")
        self.assertTrue(self.app.choosing_key, "a digit is refused")
        self.choose(k, "k")
        self.assertFalse(self.app.running, "choosing a key must not start clicking")
        self.assertEqual(self.app.hint.get(), "Press K to start or stop")
        self.press_f6()
        self.assertFalse(self.app.running, "F6 no longer works")
        self.press(k)
        self.assertTrue(self.app.running)
        self.app.choose_key()
        self.assertFalse(self.app.choosing_key, "the key cannot be changed while clicking")
        self.press(k)
        self.assertFalse(self.app.running)

    def test_escape_keeps_the_old_hotkey(self):
        self.app.choose_key()
        self.choose(module.VK_ESCAPE, "Escape")
        self.assertEqual(self.app.hotkey, module.VK_F6)
        self.press_f6()
        self.assertTrue(self.app.running)

    def times(self):
        return [value.get() for value in self.app.delay.values()]

    def test_new_time_clears_the_old_one(self):
        delay = self.app.delay
        self.assertEqual(self.times(), ["0", "0", "1", "0"])
        delay["Milliseconds"].set("500")
        self.assertEqual(self.times(), ["0", "0", "0", "500"])
        delay["Minutes"].set("1")  # same time, still being typed
        self.assertEqual(self.times(), ["0", "1", "0", "500"])
        self.press_f6()
        self.press_f6()
        self.assertEqual(self.times(), ["0", "1", "0", "500"], "stopping keeps the time")
        delay["Hours"].set("2")
        self.assertEqual(self.times(), ["2", "0", "0", "0"])

    def test_blank_box_becomes_zero(self):
        self.set_delay(minutes="3", seconds="")
        self.app.old_time = True
        self.app.fill_blank(self.app.delay["Seconds"])
        self.assertEqual(self.times(), ["0", "3", "0", "0"])
        self.assertTrue(self.app.old_time)

    def test_button_list_follows_the_mouse(self):
        box = self.app.button_list
        self.assertEqual(list(box["values"]), ["Left", "Right"])
        self.mouse = list(module.MOUSE_EVENTS)
        self.app.refresh_buttons()
        self.assertEqual(list(box["values"]), self.mouse)
        self.app.button.set("Back (side)")
        self.press_f6()
        self.press_f6()
        self.assertEqual(set(self.clicks), {"Back (side)"})
        self.mouse = ["Left", "Right"]
        self.app.refresh_buttons()
        self.assertEqual(self.app.button.get(), "Left")

    def test_button_count(self):
        user32 = types.SimpleNamespace(GetSystemMetrics=lambda what: self.count)
        with unittest.mock.patch.object(module.ctypes, "windll", types.SimpleNamespace(user32=user32)):
            for self.count, expected in ((0, 2), (2, 2), (3, 3), (5, 5), (16, 5)):
                self.assertEqual(len(module.mouse_buttons()), expected)

    def test_every_button_sends_down_then_up(self):
        sent = []
        user32 = types.SimpleNamespace(mouse_event=lambda event, x, y, data, extra: sent.append((event, data)))
        with unittest.mock.patch.object(module.ctypes, "windll", types.SimpleNamespace(user32=user32)):
            for button in module.MOUSE_EVENTS:
                module.send_click(button)
        self.assertEqual(sent, [(2, 0), (4, 0), (8, 0), (16, 0), (32, 0), (64, 0),
                                (128, 1), (256, 1), (128, 2), (256, 2)])

    def test_units_add_up(self):
        def total(*texts):
            return module.parse_delay(dict(zip(module.UNITS, texts)))
        self.assertEqual(total("1", "2", "3", "4"), 3_723_004)
        self.assertEqual(total("", "", "1.5", ""), 1500)
        self.assertEqual(total("24", "0", "0", "0"), 86_400_000)


if __name__ == "__main__":
    unittest.main()
