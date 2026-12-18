from __future__ import annotations

import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Optional


@dataclass
class ComputeRuntime:
    device: str            # "gpu" | "cpu"
    gpu_name: Optional[str]
    cuda_available: bool
    max_workers: int
    ocr_backend: str       # "paddleocr" | "rapidocr" | "unavailable"


_runtime_singleton: Optional[ComputeRuntime] = None
_executor_singleton: Optional[ThreadPoolExecutor] = None


def _detect_nvidia_gpu() -> Optional[str]:
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
            stderr=subprocess.DEVNULL,
            timeout=3,
            text=True,
        ).strip()
        if out:
            return out.splitlines()[0].strip()
    except Exception:
        pass
    return None


def _detect_paddle_cuda() -> bool:
    try:
        import paddle  # type: ignore

        return bool(paddle.device.is_compiled_with_cuda() and paddle.device.cuda.device_count() > 0)
    except Exception:
        return False


def _detect_onnx_cuda() -> bool:
    try:
        import onnxruntime as ort  # type: ignore

        return "CUDAExecutionProvider" in ort.get_available_providers()
    except Exception:
        return False


def _detect_ocr_backend() -> str:
    try:
        import paddleocr  # type: ignore # noqa: F401
        return "paddleocr"
    except Exception:
        pass
    try:
        import rapidocr_onnxruntime  # type: ignore # noqa: F401
        return "rapidocr"
    except Exception:
        pass
    return "unavailable"


def get_compute_runtime(force_reload: bool = False) -> ComputeRuntime:
    """Auto-detect CUDA GPU for parallel processing, falling back cleanly to CPU."""
    global _runtime_singleton
    if _runtime_singleton is not None and not force_reload:
        return _runtime_singleton

    requested = os.getenv("MEDI_ID_DEVICE", "auto").strip().lower()
    env_workers = int(os.getenv("OCR_MAX_WORKERS", "0") or 0)
    cpu_count = os.cpu_count() or 2

    gpu_name = _detect_nvidia_gpu()
    backend = _detect_ocr_backend()
    cuda_ready = False
    if backend == "paddleocr":
        cuda_ready = _detect_paddle_cuda()
    elif backend == "rapidocr":
        cuda_ready = _detect_onnx_cuda()

    if requested == "cpu":
        device = "cpu"
        workers = env_workers or max(1, min(4, cpu_count // 2))
    elif requested == "gpu":
        device = "gpu" if cuda_ready else "cpu"
        workers = env_workers or (4 if device == "gpu" else max(1, min(4, cpu_count // 2)))
    else:  # auto
        if cuda_ready:
            device = "gpu"
            workers = env_workers or 4
        else:
            device = "cpu"
            workers = env_workers or max(1, min(4, cpu_count // 2))

    _runtime_singleton = ComputeRuntime(
        device=device,
        gpu_name=gpu_name,
        cuda_available=cuda_ready,
        max_workers=workers,
        ocr_backend=backend,
    )
    return _runtime_singleton


def get_worker_pool() -> ThreadPoolExecutor:
    global _executor_singleton
    if _executor_singleton is None:
        rt = get_compute_runtime()
        _executor_singleton = ThreadPoolExecutor(
            max_workers=rt.max_workers,
            thread_name_prefix=f"medi-id-ocr-{rt.device}",
        )
    return _executor_singleton
