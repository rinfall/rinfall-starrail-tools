import sys
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from starrail_tools.tasks.assignment import collect_button
from starrail_tools.tasks.material import MaterialTask, resolve
from starrail_tools.vision.ocr import TextMatch


def word(value, x, y):
    return TextMatch(value, x, y, 1)


class MaterialSafetyTests(unittest.TestCase):
    def setUp(self):
        self.ui = SimpleNamespace(frame=np.zeros((576, 1024, 3), dtype=np.uint8),
                                  texts=[word("不死的神实·历战余响", .72, .13),
                                         word("本周「历战余响」剩余次数：3/3", .8, .718),
                                         word("挑战次数3", .806, .799), word("×90", .722, .912),
                                         word("265/300", .88, .061)])
        self.task = MaterialTask(self.ui, "无穷假身的遗恨", "all")
        self.ui.frame[516:534,706:725] = self.task.power_icons[0]

    def test_open_stage_reads_price_and_real_quota(self):
        self.assertEqual(self.task._batch_from_frame(), (3, 265, 3))
        self.ui.texts[1] = word("本周「历战余响」剩余次数：0/3", .8, .85)
        self.ui.texts.pop(2)
        self.assertTrue(self.task.on_stage(self.ui))
        self.assertTrue(self.task.exhausted(self.ui))

    def test_matching_amount_cannot_substitute_for_power_icon(self):
        self.ui.frame[:] = 0
        with self.assertRaisesRegex(RuntimeError, "消耗图标"):
            self.task._batch_from_frame()

    def test_second_price_is_rejected(self):
        self.ui.texts.append(word("×1", .79, .912))
        with self.assertRaises(RuntimeError):
            self.task._batch_from_frame()

    def test_same_stage_for_either_set(self):
        self.assertEqual(resolve("幽锁深牢的系囚"), resolve("毁烬焚骨的大公"))
        with self.assertRaises(ValueError):
            MaterialTask(self.ui, "沉沦黑曜", "all")

    def test_disabled_assignment_button_does_not_collect(self):
        ui = Mock(frame=np.zeros((576,1024,3), dtype=np.uint8),
                  texts=[word("领取奖励", .79, .86)])
        self.assertIsNone(collect_button(ui))
