"""Season -> split. The season label is the football-data file's start year (2014 = 2014/15)."""

from typing import Literal

Split = Literal["warmup", "train", "calibration", "development", "test"]
SCORED: tuple[Split, ...] = ("development", "test")  # the splits a Run predicts


def split_of(season: int) -> Split:
    if season == 2014:
        return "warmup"
    if 2015 <= season <= 2022:
        return "train"
    if season == 2023:
        return "calibration"
    if season == 2024:
        return "development"
    if season == 2025:
        return "test"
    raise ValueError(f"season {season} is outside the frozen dataset (2014/15–2025/26)")


def seasons_of(split: Split) -> tuple[int, ...]:
    return tuple(s for s in range(2014, 2026) if split_of(s) == split)
