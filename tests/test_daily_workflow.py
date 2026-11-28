import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from starrail_tools.core.state_machine import PageState, StateMachine, classify_text
from starrail_tools.tasks.daily_training import activity_total, claimable_cards, DailyTrainingTask
from starrail_tools.vision.ocr import OcrEngine, TextMatch


def text(value, x, y):
    return TextMatch(value, x, y, 0.99)


class DailyWorkflowTests(unittest.TestCase):
    def setUp(self):
        raw = json.loads((Path(__file__).parent / "fixtures/daily_100.json").read_text(encoding="utf-8"))
        self.texts = [text(m["text"], m["rx"], m["ry"]) for m in raw]

    def test_real_ocr_pairs_only_completed_card_with_claim_button(self):
        cards = claimable_cards(self.texts)
        self.assertEqual(activity_total(self.texts), 100)
        self.assertEqual([(c.title, c.activity) for c in cards], [("累计消灭20个敌人", 100)])
        self.assertAlmostEqual(cards[0].button.center_rx, 0.228, places=3)

    def test_claim_label_without_completed_progress_is_rejected(self):
        altered = [m._replace(text="进度0/20") if m.text == "进度20/20" else m for m in self.texts]
        self.assertEqual(claimable_cards(altered), [])

    def test_uid_does_not_make_loading_or_daily_page_main_world(self):
        uid = text("UID:123456789", 0.05, 0.975)
        self.assertEqual(classify_text([uid]), PageState.UNKNOWN)
        self.assertEqual(classify_text([*self.texts, uid]), PageState.DAILY_TRAINING)
        self.assertEqual(classify_text([uid, text("Enter", 0.06, 0.904)]), PageState.MAIN_WORLD)

    def test_exit_dialog_wins_over_title_visible_behind_it(self):
        self.assertEqual(classify_text([text("开始游戏", 0.5, 0.77),
                                       text("确认退出游戏", 0.5, 0.45)]), PageState.EXIT_CONFIRM)

    def test_state_machine_runs_ocr_once_and_does_not_query_templates_for_known_page(self):
        ocr = Mock()
        ocr.read_all.return_value = self.texts
        matcher = Mock()
        fsm = StateMachine(None, None, None, matcher, ocr)
        self.assertEqual(fsm.detect_state(np.zeros((900, 1600, 3), dtype=np.uint8)), PageState.DAILY_TRAINING)
        ocr.read_all.assert_called_once()
        matcher.match.assert_not_called()

    def test_ocr_downscaling_preserves_relative_coordinates(self):
        ocr = OcrEngine()
        ocr._engine = Mock(return_value=([[[[700, 400], [900, 400], [900, 500], [700, 500]], "领取", 0.99]], None))
        result = ocr.read_all(np.zeros((1440, 2560, 3), dtype=np.uint8))
        self.assertAlmostEqual(result[0].center_rx, 0.5)
        self.assertAlmostEqual(result[0].center_ry, 0.5)
        self.assertEqual(ocr._engine.call_args.args[0].shape[:2], (900, 1600))

    def test_already_claimed_login_never_clicks_another_card(self):
        ui = Mock()
        ui.observe.return_value = PageState.DAILY_TRAINING
        ui.state = PageState.DAILY_TRAINING
        ui.texts = self.texts
        task = DailyTrainingTask(ui, target="login")
        self.assertFalse(task.run())
        ui.click.assert_not_called()

    def test_unverified_claim_stops_after_one_click(self):
        ui = Mock()
        ui.observe.return_value = PageState.DAILY_TRAINING
        ui.state = PageState.DAILY_TRAINING
        ui.texts = self.texts
        ui.wait_for.side_effect = [None, TimeoutError("activity did not increase")]
        task = DailyTrainingTask(ui, target="any")
        with self.assertRaises(TimeoutError):
            task.run()
        ui.click.assert_called_once()
        self.assertEqual(task.claims, [])


if __name__ == "__main__":
    unittest.main()
