import re
import cv2
import numpy as np
from typing import NamedTuple
from starrail_tools.utils.logger import logger

class TextMatch(NamedTuple):
    text: str
    center_rx: float
    center_ry: float
    confidence: float

class OcrEngine:
    """OCR 识别引擎封装 (采用轻量 ONNX 推理)"""

    _instance = None

    def __init__(self):
        self._engine = None

    def _get_engine(self):
        if self._engine is None:
            try:
                try:
                    from rapidocr_onnxruntime import RapidOCR
                except ImportError:
                    from rapidocr import RapidOCR
                self._engine = RapidOCR(params={"Global.log_level": "error"})
                logger.debug("RapidOCR 引擎初始化完成")
            except ImportError:
                logger.error("请先安装 rapidocr-onnxruntime: pip install rapidocr-onnxruntime")
                raise
        return self._engine

    def recognize_cropped_text(self, cropped_binary_img: np.ndarray) -> str:
        """
        对已二值化的小图仅进行纯文本识别 (跳过耗时的全屏文字检测网络)
        """
        engine = self._get_engine()
        # use_det=False: 直接将裁剪图送入识别网络 SVTR，极速 (10~20ms)
        output, _ = engine(cropped_binary_img, use_det=False, use_cls=False, use_rec=True)
        if not output:
            return ""
        # RapidOCR 返回的是列表，每项为 [box, text, score] 或单个 text
        texts = []
        for item in output:
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                texts.append(str(item[1]))
            elif isinstance(item, str):
                texts.append(item)
        return "".join(texts).strip()

    def read_all(self, img: np.ndarray, confidence_thresh: float = 0.7) -> list[TextMatch]:
        """一次识别整帧，页面判断和按钮定位复用结果。"""
        engine = self._get_engine()
        h, w = img.shape[:2]
        work = img
        if w > 1600:
            work = cv2.resize(img, (1600, round(h * 1600 / w)), interpolation=cv2.INTER_AREA)
        output, _ = engine(work, use_det=True, use_cls=False, use_rec=True)
        if not output:
            return []
        rh, rw = work.shape[:2]
        matches = []
        for item in output:
            if not isinstance(item, (list, tuple)) or len(item) < 3:
                continue
            box, text, score = item[0], item[1], float(item[2])
            if score >= confidence_thresh:
                # box: 4 个顶点坐标 [[x1,y1], [x2,y2], [x3,y3], [x4,y4]]
                box_np = np.array(box)
                center_x = float(np.mean(box_np[:, 0]))
                center_y = float(np.mean(box_np[:, 1]))
                matches.append(TextMatch(
                    text=text,
                    center_rx=center_x / rw,
                    center_ry=center_y / rh,
                    confidence=score
                ))
        return matches

    @staticmethod
    def find_in(matches: list[TextMatch], target: str, *, exact: bool = False,
                region: tuple[float, float, float, float] = (0, 0, 1, 1)) -> TextMatch | None:
        x1, y1, x2, y2 = region
        return next((m for m in matches
                     if x1 <= m.center_rx <= x2 and y1 <= m.center_ry <= y2
                     and (m.text.strip() == target if exact else target in m.text)), None)

    def find_text(self, img: np.ndarray, target: str, confidence_thresh: float = 0.7) -> TextMatch | None:
        return self.find_in(self.read_all(img, confidence_thresh), target)

    @staticmethod
    def extract_stamina_ratio(text: str) -> tuple[int, int] | None:
        """
        从 OCR 文本中提取当前开拓力与上限 (例如 '180/240' -> (180, 240))
        """
        # 清理常见 OCR 杂质符号
        cleaned = text.replace('十', '+').replace('满', '').strip()
        match = re.search(r'(\d+)\s*/\s*(\d+)', cleaned)
        if match:
            return int(match.group(1)), int(match.group(2))
        return None
