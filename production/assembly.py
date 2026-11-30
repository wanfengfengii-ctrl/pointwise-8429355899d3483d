from collections import Counter
from dataclasses import dataclass

from production.selections import Selection
from review.gaps import find_gaps
from review.reuse import AvailableTake


@dataclass(frozen=True, slots=True)
class Assembly:
    lines: tuple[AvailableTake, ...]
    missing: list[list[int]]
    overlaps: list[list[int]]
    unavailable: tuple[dict, ...]

    def problems(self):
        return {'missing': self.missing, 'overlaps': self.overlaps, 'unavailable': list(self.unavailable)}


def find_overlaps(ranges):
    changes = Counter()
    for start, end in ranges:
        changes[start] += 1
        changes[end] -= 1
    boundaries = sorted(changes)
    overlaps = []
    active = 0
    for left, right in zip(boundaries, boundaries[1:]):
        active += changes[left]
        if active < 2:
            continue
        if overlaps and overlaps[-1][1] == left:
            overlaps[-1][1] = right
        else:
            overlaps.append([left, right])
    return overlaps


def assemble_sheet(word_count, selection: Selection):
    lines = tuple(sorted(selection.usable, key=AvailableTake.sort_key))
    ranges = [(take.start, take.end) for take in lines]
    return Assembly(lines, find_gaps(word_count, ranges), find_overlaps(ranges), selection.unavailable)
