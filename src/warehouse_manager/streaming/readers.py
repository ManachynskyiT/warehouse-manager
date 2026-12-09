"""Streaming readers: files are read line by line, never loaded into memory as a whole."""

import random
from collections.abc import Iterable, Iterator
from itertools import chain, islice
from pathlib import Path

HEADER = "code,name,quantity,price,category"
CATEGORIES: tuple[str, ...] = ("electronics", "accessories", "office", "furniture", "network")


def read_lines(path: Path) -> Iterator[str]:
    """Generator: yields lines of a text file one by one."""
    with path.open(encoding="utf-8", newline="") as file:
        yield from file


def read_many(paths: Iterable[Path]) -> Iterator[str]:
    """Read several files as one stream; the header of every file is skipped."""
    return chain.from_iterable(islice(read_lines(path), 1, None) for path in paths)


def clean_lines(lines: Iterable[str]) -> Iterator[str]:
    """Cleaning stage: strip whitespace, skip empty lines and # comments."""
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            yield stripped


def write_dataset(path: Path, count: int, invalid_every: int = 0, seed: int = 42) -> Path:
    """Write a synthetic CSV dataset in streaming mode (the rows are generated lazily)."""
    rng = random.Random(seed)

    def rows() -> Iterator[str]:
        yield HEADER
        for index in range(1, count + 1):
            if invalid_every and index % invalid_every == 0:
                yield f"P-{index:07d},Broken product {index},-{index},abc,electronics"
                continue
            quantity = rng.randint(0, 500)
            price = round(rng.uniform(10, 50_000), 2)
            category = rng.choice(CATEGORIES)
            yield f"P-{index:07d},Product {index},{quantity},{price},{category}"

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as file:
        file.writelines(f"{row}\n" for row in rows())
    return path
