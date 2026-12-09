"""Local OCR with RapidOCR on the CPU. Offline: the network is blocked in code. TIFFs are only read."""
import hashlib
import importlib
import importlib.metadata
import importlib.util
import socket
import sys
from pathlib import Path

import app_config as cfg


class EngineError(Exception):
    """Fixed messages only (they may be printed)."""


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def block_network():
    def _blocked(*args, **kwargs):
        raise EngineError("network access blocked")

    socket.socket.connect = _blocked
    socket.socket.connect_ex = _blocked
    socket.create_connection = _blocked
    socket.getaddrinfo = _blocked


def model_folder():
    spec = importlib.util.find_spec("rapidocr")
    if spec is None or not spec.origin:
        raise EngineError("rapidocr is not installed")
    return Path(spec.origin).parent / "models"


def check_environment():
    for package, wanted in cfg.REQUIRED_VERSIONS.items():
        if importlib.metadata.version(package) != wanted:
            raise EngineError(f"{package} is not version {wanted}")
    for name, expected in cfg.MODELS.values():
        path = model_folder() / name
        if not path.is_file():
            raise EngineError(f"model missing: {name}")
        if sha256_of(path) != expected:
            raise EngineError(f"model checksum differs: {name}")


def load_gray(path):
    """One single-page TIFF as an 8-bit three-channel array. The file is opened read-only and never changed."""
    import numpy as np
    from PIL import Image

    with open(path, "rb") as handle, Image.open(handle) as image:
        if getattr(image, "n_frames", 1) != 1:
            raise ValueError("expected a single-page TIFF")
        gray = np.array(image.convert("L"), dtype=np.uint8)
    return np.repeat(gray[:, :, None], 3, axis=2)


class OcrEngine:
    """Loads the three approved models once, forces CPU, and reads images one by one."""

    def __init__(self):
        check_environment()
        block_network()
        import onnxruntime as ort

        ort.disable_telemetry_events()
        real = ort.InferenceSession
        self.sessions = []
        sessions = self.sessions

        class CpuOnlySession(real):
            def __init__(self, model, *args, **kwargs):
                kwargs["providers"] = ["CPUExecutionProvider"]
                kwargs.pop("provider_options", None)
                super().__init__(model, *args, **kwargs)
                sessions.append(self.get_providers())

        ort.InferenceSession = CpuOnlySession
        import rapidocr

        importlib.import_module("rapidocr.inference_engine.onnxruntime.main").InferenceSession = CpuOnlySession
        folder = model_folder()
        params = {f"{role}.model_path": str(folder / name) for role, (name, _) in cfg.MODELS.items()}
        params.update({"Global.text_score": 0.0, "Global.max_side_len": cfg.MAX_SIDE,
                       "Global.min_side_len": cfg.MIN_SIDE, "Global.use_cls": True, "Global.log_level": "critical"})
        self._engine = rapidocr.RapidOCR(params=params)
        self._captured = {}
        self._attach_capture()
        self._warm_up()
        if any(p != ["CPUExecutionProvider"] for p in self.sessions):
            raise EngineError("a model session is not CPU only")

    def _attach_capture(self):
        """Keep every candidate line, including low-score ones (RapidOCR would drop them)."""
        e, cap = self._engine, self._captured
        detect, classify, recognise = e.detect_and_crop, e.cls_and_rotate, e.recognize_txt

        def _detect(img, op_record):
            import copy

            crops, result = detect(img, op_record)
            cap["boxes"] = result.boxes.copy()
            cap["op_record"] = copy.deepcopy(op_record)
            return crops, result

        def _recognise(images):
            result = recognise(images)
            cap["texts"] = [str(t) for t in result.txts]
            cap["scores"] = [float(s) for s in result.scores]
            return result

        e.detect_and_crop, e.recognize_txt = _detect, _recognise

    def _warm_up(self):
        import cv2
        import numpy as np

        page = np.full((200, 700, 3), 255, dtype=np.uint8)
        cv2.putText(page, "TEST 12345", (40, 125), cv2.FONT_HERSHEY_SIMPLEX, 2.5, (0, 0, 0), 5)
        self.read_array(page)

    def read_array(self, bgr):
        """([{text, box, recognition_score}], (width, height))."""
        from rapidocr.utils.process_img import map_boxes_to_original

        cap = self._captured
        cap.clear()
        self._engine(bgr, use_det=True, use_rec=True)
        height, width = bgr.shape[:2]
        if "boxes" not in cap:
            return [], (width, height)
        boxes = map_boxes_to_original(cap["boxes"].copy(), cap["op_record"], height, width)
        if not (len(boxes) == len(cap["texts"]) == len(cap["scores"])):
            raise EngineError("result counts do not match")
        lines = [{"text": t, "box": [[round(float(x), 1), round(float(y), 1)] for x, y in b],
                  "recognition_score": s} for b, t, s in zip(boxes, cap["texts"], cap["scores"])]
        return lines, (width, height)

    def read_tiff(self, path):
        """([{text, box, recognition_score}], (width, height), info). On a two-part page (form on the left, pictures on
        the right) only the left part is read and (width, height) is the size of that part; info says so."""
        import numpy as np
        import page_split

        page = load_gray(path)
        limit, info = page_split.find_left_part(page[:, :, 0])
        if limit is not None:
            page = np.ascontiguousarray(page[:, :limit])
            info["left_part_width"] = limit
        lines, size = self.read_array(page)
        return lines, size, info
