from __future__ import annotations

from dataclasses import dataclass
from typing import Any, List, Optional

import numpy as np

from runtime.device_manager import get_compute_runtime


@dataclass
class OcrTextLine:
    text: str
    confidence: float
    box: List[List[int]]  # 4 polygon points [[x,y], ...]

    @property
    def x_min(self) -> int:
        return min(p[0] for p in self.box)

    @property
    def x_max(self) -> int:
        return max(p[0] for p in self.box)

    @property
    def y_center(self) -> float:
        return sum(p[1] for p in self.box) / max(1, len(self.box))

    @property
    def height(self) -> float:
        ys = [p[1] for p in self.box]
        return float(max(ys) - min(ys))


class AdaptiveOcrEngine:
    """Runs PaddleOCR (GPU when available, CPU fallback) or RapidOCR ONNX fallback."""

    def __init__(self) -> None:
        self._engine: Any = None
        self._backend: str = "uninitialized"
        self._device: str = "cpu"
        self._model_version: str = "uninitialized"

    def _ensure_loaded(self) -> None:
        if self._engine is not None:
            return

        rt = get_compute_runtime()
        self._device = rt.device

        # Primary: PaddleOCR
        if rt.ocr_backend == "paddleocr":
            from paddleocr import PaddleOCR  # type: ignore

            try:
                # PaddleOCR v3+ API
                self._engine = PaddleOCR(
                    use_doc_orientation_classify=False,
                    use_doc_unwarping=False,
                    use_textline_orientation=True,
                    lang="en",
                    device="gpu:0" if rt.device == "gpu" else "cpu",
                )
                self._backend = "paddleocr_v3"
                self._model_version = f"paddleocr-ppocr-{rt.device}"
                return
            except TypeError:
                # PaddleOCR v2.x API fallback
                self._engine = PaddleOCR(
                    use_angle_cls=True,
                    lang="en",
                    use_gpu=(rt.device == "gpu"),
                    enable_mkldnn=(rt.device == "cpu"),
                    show_log=False,
                )
                self._backend = "paddleocr_v2"
                self._model_version = f"paddleocr-v2-{rt.device}"
                return

        # Secondary: RapidOCR (PP-OCRv4 ONNX weights — ultra-fast on both CUDA and CPU)
        if rt.ocr_backend == "rapidocr":
            from rapidocr_onnxruntime import RapidOCR  # type: ignore

            self._engine = RapidOCR(det_use_cuda=(rt.device == "gpu"), rec_use_cuda=(rt.device == "gpu"))
            self._backend = "rapidocr"
            self._model_version = f"pp-ocrv4-onnx-{rt.device}"
            return

        raise RuntimeError(
            "No OCR engine installed. Install `rapidocr-onnxruntime` or `paddleocr` in the Python environment."
        )

    def warmup(self) -> dict[str, str]:
        """Pre-load OCR weights at service startup to eliminate first-scan cold-start latency."""
        self._ensure_loaded()
        return self.model_info

    @property
    def model_info(self) -> dict[str, str]:
        self._ensure_loaded()
        return {
            "name": self._backend,
            "version": self._model_version,
            "device": self._device,
        }

    def recognize(self, image_bgr: np.ndarray) -> List[OcrTextLine]:
        self._ensure_loaded()
        lines: List[OcrTextLine] = []

        if self._backend == "rapidocr":
            result, _ = self._engine(image_bgr)
            if not result:
                return lines
            for item in result:
                box_raw, text, conf = item[0], str(item[1]), float(item[2])
                box = [[int(round(pt[0])), int(round(pt[1]))] for pt in box_raw]
                if text.strip():
                    lines.append(OcrTextLine(text=text.strip(), confidence=conf, box=box))
            return lines

        if self._backend == "paddleocr_v3":
            results = self._engine.predict(image_bgr)
            for res in results or []:
                texts = res.get("rec_texts", [])
                scores = res.get("rec_scores", [])
                polys = res.get("dt_polys", [])
                for txt, sc, poly in zip(texts, scores, polys):
                    box = [[int(round(pt[0])), int(round(pt[1]))] for pt in poly]
                    if str(txt).strip():
                        lines.append(OcrTextLine(text=str(txt).strip(), confidence=float(sc), box=box))
            return lines

        # paddleocr_v2
        raw = self._engine.ocr(image_bgr, cls=True)
        for page in raw or []:
            for entry in page or []:
                box_raw = entry[0]
                txt, sc = entry[1]
                box = [[int(round(pt[0])), int(round(pt[1]))] for pt in box_raw]
                if str(txt).strip():
                    lines.append(OcrTextLine(text=str(txt).strip(), confidence=float(sc), box=box))
        return lines


_engine_singleton: Optional[AdaptiveOcrEngine] = None


def get_ocr_engine() -> AdaptiveOcrEngine:
    global _engine_singleton
    if _engine_singleton is None:
        _engine_singleton = AdaptiveOcrEngine()
    return _engine_singleton
