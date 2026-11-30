def find_gaps(word_count, ranges):
    gaps = []
    covered_until = 0
    for start, end in sorted(ranges):
        if start > covered_until:
            gaps.append([covered_until, start])
        covered_until = max(covered_until, end)
    if covered_until < word_count:
        gaps.append([covered_until, word_count])
    return gaps
