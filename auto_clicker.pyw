"""Auto clicker for Windows. A hotkey (F6 unless changed) starts and stops clicking at the mouse pointer."""
import ctypes
import time
import tkinter as tk
from tkinter import ttk

VK_F6 = 0x75
VK_ESCAPE = 0x1B
# Keys used to type a time: 0-9, number pad 0-9 and dot, dot, Backspace, Delete, Tab.
TYPING_KEYS = {*range(0x30, 0x3A), *range(0x60, 0x6A), 0x6E, 0xBE, 0x08, 0x2E, 0x09}
# Button down, button up, extra data. Windows has no clicks for a sixth button or beyond.
MOUSE_EVENTS = {
    "Left": (0x0002, 0x0004, 0),
    "Right": (0x0008, 0x0010, 0),
    "Middle (wheel)": (0x0020, 0x0040, 0),
    "Back (side)": (0x0080, 0x0100, 1),
    "Forward (side)": (0x0080, 0x0100, 2),
}
SM_CMOUSEBUTTONS = 43
UNITS = {"Hours": 3_600_000, "Minutes": 60_000, "Seconds": 1000, "Milliseconds": 1}
MIN_MS, MAX_MS = 15, 24 * 3_600_000


def send_click(button):
    down, up, data = MOUSE_EVENTS[button]
    ctypes.windll.user32.mouse_event(down, 0, 0, data, 0)
    ctypes.windll.user32.mouse_event(up, 0, 0, data, 0)


def mouse_buttons():
    """Names of the buttons on the mouse that is plugged in now, always at least left and right."""
    count = ctypes.windll.user32.GetSystemMetrics(SM_CMOUSEBUTTONS)
    return list(MOUSE_EVENTS)[:max(2, count)]


def key_is_down(key):
    return bool(ctypes.windll.user32.GetAsyncKeyState(key) & 0x8000)


def parse_delay(texts):
    """Add up {unit: text} and return milliseconds, or None if it is not a valid delay. Blank is 0."""
    try:
        amounts = {unit: float(text.strip() or 0) for unit, text in texts.items()}
    except ValueError:
        return None
    if not all(amount >= 0 for amount in amounts.values()):
        return None
    total = sum(amount * UNITS[unit] for unit, amount in amounts.items())
    return int(total) if MIN_MS <= total <= MAX_MS else None


class AutoClicker:
    def __init__(self, root, click=send_click, key_down=key_is_down, buttons=mouse_buttons):
        self.root, self.click, self.key_down, self.buttons = root, click, key_down, buttons
        self.running = False
        self.key_was_down = False
        self.choosing_key = False
        self.old_time = True  # the next edit starts a new time, so the other boxes go to 0
        self.hotkey = VK_F6
        self.count = 0

        root.title("Auto Clicker")
        root.resizable(False, False)
        root.attributes("-topmost", True)
        frame = ttk.Frame(root, padding=16)
        frame.grid()

        self.delay = {unit: tk.StringVar(value="1" if unit == "Seconds" else "0") for unit in UNITS}
        self.button = tk.StringVar(value="Left")
        self.status = tk.StringVar(value="Stopped")
        self.hint = tk.StringVar(value="Press F6 to start or stop")

        ttk.Label(frame, text="Time between clicks").grid(row=0, column=0, columnspan=4, sticky="w")
        for column, (unit, value) in enumerate(self.delay.items()):
            ttk.Label(frame, text=unit).grid(row=1, column=column, padx=4, pady=(8, 2))
            entry = ttk.Entry(frame, textvariable=value, width=8, justify="center")
            entry.grid(row=2, column=column, padx=4)
            entry.bind("<FocusOut>", lambda event, value=value: self.fill_blank(value))
            value.trace_add("write", lambda *args, value=value: self.time_edited(value))
        ttk.Label(frame, text="Mouse button").grid(row=3, column=0, columnspan=2, sticky="w", pady=(14, 4))
        self.button_list = ttk.Combobox(frame, textvariable=self.button, values=buttons(), width=15,
                                        state="readonly", postcommand=self.refresh_buttons)
        self.button_list.grid(row=3, column=2, columnspan=2, sticky="e", pady=(14, 4))
        ttk.Label(frame, textvariable=self.hint, font=("Segoe UI", 12, "bold")).grid(
            row=4, column=0, columnspan=4, pady=(12, 4))
        ttk.Label(frame, textvariable=self.status).grid(row=5, column=0, columnspan=4)
        ttk.Button(frame, text="Change hotkey", command=self.choose_key).grid(
            row=6, column=0, columnspan=4, pady=(12, 0))
        root.bind("<KeyPress>", self.key_chosen)

        self.watch_key()

    def refresh_buttons(self):
        """Runs when the list is opened, so it matches a mouse plugged in later."""
        self.button_list["values"] = self.buttons()
        if self.button.get() not in self.button_list["values"]:
            self.button.set("Left")

    def time_edited(self, edited):
        if self.old_time:
            self.old_time = False
            for value in self.delay.values():
                if value is not edited:
                    value.set("0")

    def fill_blank(self, value):
        if not value.get().strip():
            old_time, self.old_time = self.old_time, False  # filling in a 0 is not a new time
            value.set("0")
            self.old_time = old_time

    def choose_key(self):
        if self.running:  # the clicker may have clicked this button itself
            return
        self.choosing_key = True
        self.root.focus_set()  # so the key is not typed into a box
        self.status.set("Press the key you want, or Esc to cancel")

    def key_chosen(self, event):
        if not self.choosing_key:
            return
        if event.keycode in TYPING_KEYS:
            self.status.set("That key is needed for typing times. Press another one")
            return
        self.choosing_key = False
        self.key_was_down = True  # this press only chooses the key, it must not start clicking
        if event.keycode != VK_ESCAPE:
            self.hotkey = event.keycode
            name = event.keysym.upper() if len(event.keysym) == 1 else event.keysym
            self.hint.set(f"Press {name} to start or stop")
        self.status.set("Stopped")

    def watch_key(self):
        down = self.key_down(self.hotkey)
        if down and not self.key_was_down and not self.choosing_key:
            self.toggle()
        self.key_was_down = down
        self.root.after(20, self.watch_key)

    def toggle(self):
        if self.running:
            self.running = False
            self.root.after_cancel(self.next_click)
            self.status.set(f"Stopped after {self.count} clicks")
            return
        delay_ms = parse_delay({unit: value.get() for unit, value in self.delay.items()})
        if delay_ms is None:
            self.status.set(f"Use numbers only, from {MIN_MS} milliseconds to 24 hours in total")
            return
        # Settings are read once here, so changes apply the next time it starts.
        self.running = True
        self.old_time = True
        self.count = 0
        self.due = time.monotonic()
        self.click_loop(delay_ms, self.button.get())

    def click_loop(self, delay_ms, button):
        self.click(button)
        self.count += 1
        self.status.set(f"Clicking: {self.count}")
        # Aim for the planned time, so late timers do not add up. Missed clicks are not made up in a burst.
        now = time.monotonic()
        self.due = max(self.due + delay_ms / 1000, now)
        wait_ms = max(1, round((self.due - now) * 1000))
        self.next_click = self.root.after(wait_ms, self.click_loop, delay_ms, button)


if __name__ == "__main__":
    window = tk.Tk()
    AutoClicker(window)
    window.mainloop()
