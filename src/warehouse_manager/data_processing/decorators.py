"""Decorators used by the data processing module."""

from collections.abc import Callable
from functools import wraps
from time import perf_counter
from typing import Any, ParamSpec, TypeVar

P = ParamSpec("P")
R = TypeVar("R")

timings: dict[str, float] = {}
"""Last measured execution time of every function decorated with @measure_time."""


def measure_time(func: Callable[P, R]) -> Callable[P, R]:
    """Measure execution time of the function and store it in `timings`."""

    @wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        start = perf_counter()
        result = func(*args, **kwargs)
        timings[func.__name__] = perf_counter() - start
        return result

    return wrapper


def log_call(prefix: str = "CALL") -> Callable[[Callable[P, R]], Callable[P, R]]:
    """Parameterized decorator: print the function name and arguments before the call."""

    def decorator(func: Callable[P, R]) -> Callable[P, R]:
        @wraps(func)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            shown_args = ", ".join(_short(arg) for arg in args)
            shown_kwargs = ", ".join(f"{key}={_short(value)}" for key, value in kwargs.items())
            print(
                f"[{prefix}] {func.__name__}({', '.join(filter(None, [shown_args, shown_kwargs]))})"
            )
            return func(*args, **kwargs)

        return wrapper

    return decorator


def _short(value: Any) -> str:
    if isinstance(value, list):
        return f"<list of {len(value)}>"
    return repr(value)
