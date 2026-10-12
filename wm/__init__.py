"""Keyed word-level text watermarking: detector, watermarker and Milestone 1 pipeline."""

from .detector import Detection, detect
from .keys import word_color
from .textproc import EmptyInputError, RULES_VERSION, normalized_words

__all__ = ["Detection", "detect", "word_color", "EmptyInputError", "RULES_VERSION", "normalized_words"]
