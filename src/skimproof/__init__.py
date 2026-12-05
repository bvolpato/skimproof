"""Skim the text. Keep the proof."""

from .api import Bundle, Quote, Result, Statement, Task, build, capture, finish, skim
from .bundle import SkimError
from .checks import Issue

__version__ = "0.10.0"
__all__ = ["Bundle", "Issue", "Quote", "Result", "SkimError", "Statement", "Task", "build", "capture", "finish", "skim"]
