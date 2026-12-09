"""Reads handwriting with a local TrOCR model (offline, CPU). Nothing is sent anywhere.

The model reads one small cut-out at a time. For every field only the characters that field can contain are allowed
(digits for a date, M or F for sex, and so on), so the model cannot invent words. It also reports how sure it is; a
reading below the confidence limit is not used (the field stays blank rather than wrong).
"""
import math
import os
import sys
from pathlib import Path

LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
DIGITS = "0123456789"
# field -> (allowed characters, most new tokens)
ALLOWED = {
    "DateOfViolation": (DIGITS + "/", 12),
    "Time": (DIGITS + ":", 8),
    "Class": (LETTERS, 4),
    "RaceEthnicity": (LETTERS, 4),
    "Sex": ("MFmf", 3),
    "Hair": (LETTERS, 6),
    "Eyes": (LETTERS, 6),
    "Height": (DIGITS + "'\"-.", 8),
    "Weight": (DIGITS, 6),
    "YearOfVeh": (DIGITS, 6),
    "Make": (LETTERS + DIGITS + "-", 10),
    "Model": (LETTERS + DIGITS + "-", 10),
    "BodyStyle": (LETTERS + DIGITS + "-", 10),
    "Color": (LETTERS, 10),
}
MIN_CONFIDENCE = 0.5     # first-version assumption, not an approved rule; tuned with checked values
PAD = 8                  # white border around the cut-out, in pixels


def default_model_dir():
    base = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[2]
    return base / "Models" / "trocr-small-handwritten"


class HandwritingReader:
    def __init__(self, model_dir=None):
        self.model_dir = Path(model_dir or default_model_dir())
        self.model = self.processor = self.tokenizer = None
        self._masks = {}

    def available(self):
        return (self.model_dir / "config.json").is_file()

    def load(self):
        if self.model is not None:
            return
        os.environ.setdefault("HF_HUB_OFFLINE", "1")        # never go to the internet
        os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
        import torch
        from transformers import TrOCRProcessor, VisionEncoderDecoderModel

        torch.set_num_threads(max(1, os.cpu_count() or 1))
        self.processor = TrOCRProcessor.from_pretrained(self.model_dir)
        self.tokenizer = self.processor.tokenizer
        self.model = VisionEncoderDecoderModel.from_pretrained(self.model_dir).eval()
        self.torch = torch

    def _mask(self, field):
        """A tensor that is 0 for the token ids this field may use (and the end token) and -inf for the rest."""
        if field not in self._masks:
            chars = set(ALLOWED[field][0])
            size = self.model.config.decoder.vocab_size
            mask = self.torch.full((size,), float("-inf"))
            for token_id in range(min(size, len(self.tokenizer))):
                text = self.tokenizer.convert_ids_to_tokens(token_id).replace("▁", "")
                if text and set(text) <= chars and token_id not in self.tokenizer.all_special_ids:
                    mask[token_id] = 0.0
            mask[self.tokenizer.eos_token_id] = 0.0
            self._masks[field] = mask
        return self._masks[field]

    def candidates(self, image, field, count=5):
        """[(text, chance 0-1)]: the best `count` readings of a PIL image of the writing (beam search)."""
        from PIL import ImageOps
        from transformers import LogitsProcessor, LogitsProcessorList

        self.load()
        torch = self.torch
        crop = ImageOps.expand(image.convert("L"), border=PAD, fill=255).convert("RGB")
        mask = self._mask(field)

        class Allowed(LogitsProcessor):
            def __call__(self, input_ids, scores):
                return scores + mask.to(scores.device)[: scores.shape[-1]]

        pixels = self.processor(images=crop, return_tensors="pt").pixel_values
        with torch.no_grad():
            out = self.model.generate(pixels, max_new_tokens=ALLOWED[field][1], num_beams=count,
                                      num_return_sequences=count, logits_processor=LogitsProcessorList([Allowed()]),
                                      output_scores=True, return_dict_in_generate=True)
        texts = self.tokenizer.batch_decode(out.sequences, skip_special_tokens=True)
        chances = [math.exp(float(x)) for x in out.sequences_scores]
        return [(t.strip(), round(c, 3)) for t, c in zip(texts, chances)]

    def read(self, image, field):
        """(text, confidence 0-1) for a PIL image of the writing. Confidence = geometric mean of the token chances."""
        from PIL import Image, ImageOps

        self.load()
        torch = self.torch
        crop = ImageOps.expand(image.convert("L"), border=PAD, fill=255).convert("RGB")
        mask = self._mask(field)

        from transformers import LogitsProcessor, LogitsProcessorList

        class Allowed(LogitsProcessor):
            def __call__(self, input_ids, scores):
                return scores + mask.to(scores.device)[: scores.shape[-1]]

        pixels = self.processor(images=crop, return_tensors="pt").pixel_values
        with torch.no_grad():
            out = self.model.generate(pixels, max_new_tokens=ALLOWED[field][1], num_beams=1,
                                      logits_processor=LogitsProcessorList([Allowed()]),
                                      output_scores=True, return_dict_in_generate=True)
        ids = out.sequences[0]
        text = self.tokenizer.decode(ids, skip_special_tokens=True).strip()
        probs = []
        for step, token in enumerate(ids[1:]):                       # the first id is the start token
            if step < len(out.scores) and token != self.tokenizer.eos_token_id:
                probs.append(torch.softmax(out.scores[step][0], dim=-1)[token].item())
        confidence = math.exp(sum(math.log(max(p, 1e-9)) for p in probs) / len(probs)) if probs else 0.0
        return text, round(confidence, 3)
