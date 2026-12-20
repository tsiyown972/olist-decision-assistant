import itertools, math


def decomp(a, b):
    out = [0.0] * 3
    for p in itertools.permutations(range(3)):
        x = list(a)
        for i in p:
            v = math.prod(x)
            x[i] = b[i]
            out[i] += (math.prod(x) - v) / 6
    return out


def repeat(gaps, n):
    return int(any(0 < g <= n for g in gaps))
