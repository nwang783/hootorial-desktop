"""Local analysis of the original paper and validation of tutor drawings."""

from .frames import analyze
from .svg import validate_svg

__all__ = ["analyze", "validate_svg"]
