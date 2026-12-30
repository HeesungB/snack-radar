import datetime as dt
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from collect import KST
from due import due


def at(day, hour, minute=0):
    return dt.datetime(2026, 12, day, hour, minute, tzinfo=KST)


def checked(*times):
    return {f"곳{n}": {"ok": True, "checked": t.isoformat(timespec="minutes")} for n, t in enumerate(times)}


class Due(unittest.TestCase):
    def test_first_run_of_the_day_goes(self):
        self.assertTrue(due(checked(at(29, 20, 36)), at(30, 1, 40)))
        self.assertTrue(due({}, at(30, 1, 40)))

    def test_later_morning_runs_are_skipped(self):
        self.assertFalse(due(checked(at(30, 5, 30)), at(30, 6, 50)))
        self.assertFalse(due(checked(at(30, 5, 30)), at(30, 11, 59)))

    def test_one_more_run_after_noon(self):
        self.assertTrue(due(checked(at(30, 5, 30)), at(30, 15, 10)))
        self.assertFalse(due(checked(at(30, 5, 30), at(30, 15, 10)), at(30, 20, 0)))

    def test_no_second_run_right_after_a_late_first_run(self):
        self.assertFalse(due(checked(at(30, 11, 50)), at(30, 12, 40)))
        self.assertTrue(due(checked(at(30, 11, 50)), at(30, 15, 10)))

    def test_first_run_after_noon_is_the_only_one(self):
        self.assertFalse(due(checked(at(30, 12, 42)), at(30, 20, 36)))

    def test_time_written_in_another_zone_is_read_as_korean_time(self):
        utc = dt.datetime(2026, 12, 29, 20, 30, tzinfo=dt.timezone.utc)  # 한국 시간 30일 5시 30분
        self.assertFalse(due({"곳": {"checked": utc.isoformat()}}, at(30, 9, 0)))

    def test_unreadable_time_does_not_stop_the_refresh(self):
        self.assertTrue(due({"곳": {"checked": "모름"}, "또": {}}, at(30, 9, 0)))


class Schedule(unittest.TestCase):
    """예약 시각을 바꿀 때 두 번의 갱신이 모두 걸려 있는지 본다."""

    def hours(self):
        text = (ROOT / ".github/workflows/daily.yml").read_text("utf-8")
        found = re.findall(r'cron: "(\d+) (\d+) \* \* \*"', text)
        return sorted(((int(h) + 9) % 24, int(m)) for m, h in found)

    def test_early_slots_start_long_before_eight(self):
        self.assertGreaterEqual(sum(1 for h, _ in self.hours() if h < 3), 2)

    def test_a_slot_starts_after_noon_even_when_github_is_on_time(self):
        self.assertTrue(any(h >= 12 for h, _ in self.hours()))


if __name__ == "__main__":
    unittest.main()
