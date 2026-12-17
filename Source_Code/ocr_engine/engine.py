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


# ---- loading the next image while the current one is read (speed change, 2026-12-09) ---------------------------------
_pending, _last_page, _pool = {}, {}, []


def _load_page(path):
    import page_split

    page = load_gray(path)
    limit, info = page_split.find_left_part(page[:, :, 0])
    return page, limit, info


def prefetch(path):
    """Start loading an image in a background thread; take_page(path) then returns it without waiting."""
    from concurrent.futures import ThreadPoolExecutor

    if not _pool:
        _pool.append(ThreadPoolExecutor(max_workers=1))
    key = str(path)
    if key not in _pending:
        _pending[key] = _pool[0].submit(_load_page, path)


def take_page(path):
    """(page, left-part limit, info) of an image: the prefetched copy if there is one, else loaded now."""
    future = _pending.pop(str(path), None)
    if future is not None:
        try:
            return future.result()
        except Exception:
            pass   # a failed prefetch is loaded again below, so the real error is raised in the normal place
    return _load_page(path)


def remember_page(path, page):
    """Keep the page just read, so the check boxes can use it without loading the file again."""
    _last_page.clear()
    _last_page[str(path)] = page


def gray_of(path):
    """The full page (three-channel array) of the image read last, or loaded now if it is another image."""
    return _last_page.get(str(path)) if str(path) in _last_page else load_gray(path)


class OcrEngine:
    """Loads the three approved models once, forces CPU, and reads images one by one."""

    def __init__(self, threads=0):
        """threads: CPU threads for this engine (0 = let ONNX Runtime decide). Parallel workers use 1 each."""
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
                       "Global.min_side_len": cfg.MIN_SIDE, "Global.use_cls": False, "Global.log_level": "critical"})
        # use_cls False (2026-12-10, Quality Gap analysis of batch 2516SC): the line-orientation step turned short,
        # upright lines upside down (5'06" -> "90.9", NISS -> "SSIN"). The pages are always upright, so it is not used.
        if threads > 0:
            params["EngineConfig.onnxruntime.intra_op_num_threads"] = threads
            params["EngineConfig.onnxruntime.inter_op_num_threads"] = 1
        self._engine = rapidocr.RapidOCR(params=params)
        self._captured = {}
        self._attach_capture()
        self._warm_up()
        if any(p != ["CPUExecutionProvider"] for p in self.sessions):
            raise EngineError("a model session is not CPU only")

    def _attach_capture(self):
        """Keep the detected boxes (RapidOCR would drop low-score lines later)."""
        e, cap = self._engine, self._captured
        detect = e.detect_and_crop

        def _detect(img, op_record):
            import copy

            crops, result = detect(img, op_record)
            cap["boxes"] = result.boxes.copy()
            cap["op_record"] = copy.deepcopy(op_record)
            return crops, result

        e.detect_and_crop = _detect

    def _warm_up(self):
        import cv2
        import numpy as np

        page = np.full((200, 700, 3), 255, dtype=np.uint8)
        cv2.putText(page, "TEST 12345", (40, 125), cv2.FONT_HERSHEY_SIMPLEX, 2.5, (0, 0, 0), 5)
        self.read_array(page)

    def read_array(self, bgr, only_needed=True):
        """([{text, box, recognition_score}], (width, height)).

        only_needed: True = only the text lines the Phase 1 field rules can use (line_budget); False = every line;
        "phase3" = the top strip and the bottom block (phase3_regions)."""
        import line_budget
        import phase3_regions
        from rapidocr.utils.process_img import map_boxes_to_original

        engine, cap = self._engine, self._captured
        cap.clear()
        height, width = bgr.shape[:2]
        image, op_record = engine.preprocess_img(engine.load_img(bgr))
        try:
            crops, _ = engine.detect_and_crop(image, op_record)
        except Exception as error:   # RapidOCR raises when the page has no text at all
            if type(error).__name__ != "RapidOCRError":
                raise
            return [], (width, height)
        boxes = map_boxes_to_original(cap["boxes"].copy(), cap["op_record"], height, width)
        if len(boxes) != len(crops):
            raise EngineError("result counts do not match")

        def read(indices):
            # no line-orientation step (see use_cls above): the crops are read as they are on the upright page
            result = engine.recognize_txt([crops[i] for i in indices])
            if not (len(result.txts) == len(result.scores) == len(indices)):
                raise EngineError("result counts do not match")
            return [(str(t), float(sc)) for t, sc in zip(result.txts, result.scores)]

        rects = [(float(b[:, 0].min()), float(b[:, 1].min()), float(b[:, 0].max()), float(b[:, 1].max())) for b in boxes]
        if only_needed == "phase3":
            done = phase3_regions.read_needed(rects, (width, height), read)
        elif only_needed:
            done = line_budget.read_needed(rects, (width, height), read)
        else:
            done = dict(zip(range(len(crops)), read(list(range(len(crops))))))
        self.last_read = {"detected": len(crops), "read": len(done)}
        lines = [{"text": done[i][0], "box": [[round(float(x), 1), round(float(y), 1)] for x, y in boxes[i]],
                  "recognition_score": done[i][1]} for i in sorted(done)]
        return lines, (width, height)

    def recognize(self, images):
        """[(text, score)] for small images that each hold one line of text (no detection step)."""
        result = self._engine.recognize_txt(list(images))
        if len(result.txts) != len(images):
            raise EngineError("result counts do not match")
        return [(str(t), float(s)) for t, s in zip(result.txts, result.scores)]

    def read_tiff(self, path, only_needed=True):
        """([{text, box, recognition_score}], (width, height), info). On a two-part page (form on the left, pictures on
        the right) only the left part is read and (width, height) is the size of that part; info says so."""
        import numpy as np

        page, limit, info = take_page(path)
        remember_page(path, page)
        if limit is not None:
            page = np.ascontiguousarray(page[:, :limit])
            info["left_part_width"] = limit
        lines, size = self.read_array(page, only_needed)   # see read_array for the three modes
        return lines, size, info
