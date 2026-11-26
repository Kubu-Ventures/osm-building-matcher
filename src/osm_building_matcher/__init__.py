"""Match GPS points to OpenStreetMap building footprints."""

from .matcher import Match, Matcher, load_buildings, load_points

__all__ = ["Match", "Matcher", "load_buildings", "load_points"]
__version__ = "0.1.0"
