from math import fsum, hypot


def unit_vector(vector: tuple[float, ...]) -> tuple[float, ...]:
    scale = max(abs(value) for value in vector)
    scaled = tuple(value / scale for value in vector)
    norm = hypot(*scaled)
    return tuple(value / norm for value in scaled)


def cosine_of_unit_vectors(
    left: tuple[float, ...],
    right: tuple[float, ...],
) -> float:
    score = fsum(a * b for a, b in zip(left, right, strict=True))
    return max(-1.0, min(1.0, score))