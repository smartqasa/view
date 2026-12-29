"""Home-wide recognition timings shared by the options form and live sessions."""

from typing import NamedTuple


class Timing(NamedTuple):
    key: str
    default: int
    minimum: int
    maximum: int
    unit: str = "s"

    def value(self, options) -> int:
        """Older entries have no timings. Never send an invalid interval to a camera."""
        value = options.get(self.key)
        if type(value) is int and self.minimum <= value <= self.maximum:
            return value
        return self.default


POWERED = Timing("recognition_powered_seconds", 2, 2, 30)
BATTERY = Timing("recognition_battery_seconds", 15, 5, 45)
REPEAT = Timing("recognition_repeat_seconds", 60, 5, 300)
RETURN = Timing("recognition_return_minutes", 30, 1, 120, "min")
