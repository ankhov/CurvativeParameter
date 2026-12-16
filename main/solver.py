"""Keep long numerical loops off the HTTPS worker's Python threads."""
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from functools import lru_cache
from multiprocessing import get_context

import numpy as np
from django.conf import settings

from . import thermo


def _solve(method, x, values, temperature, saturation, seed):
    with np.errstate(over="raise", invalid="raise", divide="raise"):
        if saturation:
            return thermo.optimize_pressure(method, x, values, *saturation, seed=seed)
        options = {"seed": seed} if method == "annealing" else {}
        return thermo.optimize(method, x, values, temperature, **options)


@lru_cache(maxsize=1)
def _pool():
    # Spawn lazily after Gunicorn starts. Never fork live request threads or SQLite handles.
    return ProcessPoolExecutor(max_workers=1, mp_context=get_context("spawn"))


def solve(method, x, values, temperature, saturation=None, *, seed=None):
    args = (method, x, values, temperature, saturation, seed)
    if not settings.SOLVER_PROCESS:
        return _solve(*args)
    # limited_calculation admits one request and holds its slot until the result arrives.
    pool = _pool()
    try:
        return pool.submit(_solve, *args).result()
    except BrokenProcessPool:
        pool.shutdown(wait=False, cancel_futures=True)
        _pool.cache_clear()
        raise
