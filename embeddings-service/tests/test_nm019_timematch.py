"""NM-019 time windows, repairs and pair evidence on hand-made cases (no model, no fixtures)."""
from __future__ import annotations

import unittest
from datetime import date

import numpy as np

from embedding_service.experiments.eventtime import EPOCH, EventTime
from embedding_service.experiments.roles import Roles
from embedding_service.experiments.timematch import (ROLE_FEATURES, TIME_FEATURES, firm_conflict, gap, is_preview,
                                                     pair_rows, repair, role_row, time_row, window)


def day(text: str) -> int:
    return (date.fromisoformat(text) - EPOCH).days


def et(occurrence: str, published: str, source: str, refs=()) -> EventTime:
    return EventTime(day(occurrence), source, {("day", day(r)) for r in refs}, day(published))


def row(a, ta, b, tb) -> dict:
    return dict(zip(TIME_FEATURES, time_row(a, b, window(a, ta), window(b, tb))))


class WindowTest(unittest.TestCase):
    def test_defaulted_day_is_open_backwards(self) -> None:
        w = window(et("2026-05-15", "2026-05-15", "publication"), "Reviewers weigh new phone")
        self.assertEqual(w.lo, day("2026-05-12"))
        self.assertEqual(w.hi, day("2026-05-16"))

    def test_defaulted_preview_is_open_forwards(self) -> None:
        w = window(et("2026-06-12", "2026-06-12", "publication"), "Polls tighten ahead of referendum")
        self.assertTrue(w.preview)
        self.assertEqual(w.hi, day("2026-06-15"))

    def test_firm_day_has_one_day_of_slack(self) -> None:
        w = window(et("2026-05-05", "2026-05-05", "weekday"), "Quake strikes")
        self.assertEqual((w.lo, w.hi), (day("2026-05-04"), day("2026-05-06")))

    def test_gap(self) -> None:
        a = window(et("2026-05-05", "2026-05-05", "weekday"), "x")
        b = window(et("2026-05-09", "2026-05-09", "weekday"), "y")
        self.assertEqual(gap(a, b), 2)

    def test_preview_headlines(self) -> None:
        self.assertTrue(is_preview("Swiss to vote on Sunday on rent cap"))
        self.assertTrue(is_preview("Bank nears deal for rival, announcement expected Monday"))
        self.assertFalse(is_preview("Rent cap defeated after Sunday's vote"))


class RepairTest(unittest.TestCase):
    def test_scheduled_weekday_resolves_forward(self) -> None:
        t = et("2026-05-09", "2026-05-14", "weekday")
        fixed = repair(t, "Opposition calls new march for Saturday")
        self.assertEqual(fixed.day, day("2026-05-16"))
        self.assertEqual(fixed.source, "scheduled")

    def test_past_weekday_is_kept(self) -> None:
        t = et("2026-05-09", "2026-05-11", "reference-fallback")
        self.assertEqual(repair(t, "Protest after Saturday's march was largest since 2024"), t)

    def test_future_date_in_a_report_is_not_its_occurrence(self) -> None:
        fixed = repair(et("2026-05-29", "2026-05-12", "explicit"), "Company unveils foldable phone")
        self.assertEqual(fixed.day, day("2026-05-12"))
        self.assertIn(("day", day("2026-05-29")), fixed.references)


class PairEvidenceTest(unittest.TestCase):
    def test_late_report_without_a_stated_day(self) -> None:
        r = row(et("2026-06-05", "2026-06-05", "weekday"), "Express derails",
                et("2026-06-08", "2026-06-08", "publication"), "Survivors recount derailment")
        self.assertEqual(r["t_late_report"], 1.0)
        self.assertEqual(r["t_within"], 1.0)
        self.assertEqual(r["t_firm_conflict"], 0.0)

    def test_silent_report_beyond_the_window_is_not_late(self) -> None:
        r = row(et("2026-06-05", "2026-06-05", "weekday"), "Express derails",
                et("2026-06-10", "2026-06-10", "publication"), "Survivors recount derailment")
        self.assertEqual(r["t_late_report"], 0.0)

    def test_silent_report_the_next_day_is_left_to_nm018(self) -> None:
        r = row(et("2026-06-05", "2026-06-05", "weekday"), "Express derails",
                et("2026-06-06", "2026-06-06", "publication"), "Toll rises")
        self.assertEqual(r["t_late_report"], 0.0)

    def test_late_report_with_a_possessive(self) -> None:
        r = row(et("2026-06-04", "2026-06-04", "weekday"), "Controllers walk out",
                et("2026-06-04", "2026-06-05", "reference-fallback"), "Thursday's strike cost airlines")
        self.assertEqual(r["t_late_report"], 1.0)

    def test_order_does_not_matter(self) -> None:
        a, b = et("2026-06-05", "2026-06-05", "weekday"), et("2026-06-09", "2026-06-09", "publication")
        self.assertEqual(time_row(a, b, window(a, "x"), window(b, "y")), time_row(b, a, window(b, "y"), window(a, "x")))

    def test_preview_matches_its_day(self) -> None:
        r = row(et("2026-06-04", "2026-06-01", "scheduled"), "Controllers to strike on Thursday",
                et("2026-06-04", "2026-06-04", "weekday"), "Flights grounded as controllers walk out")
        self.assertEqual(r["t_preview"], 1.0)
        self.assertEqual(r["t_firm_conflict"], 0.0)

    def test_repeat_a_week_later_is_a_firm_conflict_and_follow_on(self) -> None:
        r = row(et("2026-06-04", "2026-06-04", "weekday"), "Controllers walk out",
                et("2026-06-11", "2026-06-11", "weekday"), "Controllers stage second walkout")
        self.assertEqual(r["t_firm_conflict"], 1.0)
        self.assertEqual(r["t_follow_on"], 1.0)
        self.assertEqual(r["t_late_report"], 0.0)

    def test_firm_conflict_vector(self) -> None:
        times = [et("2026-06-04", "2026-06-04", "weekday"), et("2026-06-11", "2026-06-11", "weekday"),
                 et("2026-06-04", "2026-06-05", "reference-fallback")]
        titles = ["Strike", "Second strike", "Thursday's strike cost airlines"]
        got = firm_conflict(times, titles, np.array([(0, 1), (0, 2)]))
        self.assertEqual(got.tolist(), [True, False])


class RoleTest(unittest.TestCase):
    def test_reversed_paraphrase_shares_participants(self) -> None:
        r = dict(zip(ROLE_FEATURES, role_row(Roles({"pakistan"}, {"england"}), Roles({"england"}, set()),
                                             {"Pakistan", "England"}, {"England", "Pakistan"})))
        self.assertEqual(r["r_participants"], 1.0)
        self.assertEqual(r["r_named_conflict"], 0.0)

    def test_true_swap(self) -> None:
        r = dict(zip(ROLE_FEATURES, role_row(Roles({"chile"}, {"peru"}), Roles({"peru"}, {"chile"}), set(), set())))
        self.assertEqual(r["r_true_swap"], 1.0)

    def test_named_conflict_needs_named_agents_on_both_sides(self) -> None:
        r = dict(zip(ROLE_FEATURES, role_row(Roles({"hungary"}, set()), Roles({"romania"}, set()),
                                             {"Hungary"}, {"Romania"})))
        self.assertEqual(r["r_named_conflict"], 1.0)
        r = dict(zip(ROLE_FEATURES, role_row(Roles({"rescuers"}, set()), Roles({"avalanche"}, set()), set(), set())))
        self.assertEqual(r["r_named_conflict"], 0.0)

    def test_pair_rows_shape(self) -> None:
        times = [et("2026-06-04", "2026-06-04", "weekday")] * 2
        rows = pair_rows(times, [Roles(set(), set())] * 2, ["a", "b"], [set(), set()], np.array([(0, 1)]))
        self.assertEqual(rows.shape, (1, len(TIME_FEATURES) + len(ROLE_FEATURES)))


if __name__ == "__main__":
    unittest.main()
