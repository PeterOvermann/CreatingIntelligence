"""
Copyright (c) 2026 Peter Overmann

SPDX-License-Identifier: MIT

This file is part of the "Creating Intelligence" project. It is licensed
under the MIT License. You may obtain a copy of the License in the LICENSE
file in the root directory of this repository.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT.
"""

"""
Second-order memory with the interface of memory_python.py.

Each input element i (rather than each element pair) addresses a memory set
M_i: the memory is the binary N_A x N_B matrix of the Willshaw model.
Retrieval is kWTA with cutoff T: a matching subset of T elements casts T
votes for each of its output elements, so the selection is rejected if the
P_B-th strongest output element has fewer than T votes. By default, a
refinement step follows (see retrieve); config "refine": False gives raw
retrieval, a single kWTA selection.

Configuration (all keys of memory_python.py, plus two optional keys):
  "A_parameters": (N_A, P_A)
  "B_parameters": (N_B, P_B)
  "threshold":    user-defined threshold in multiples of P_A (optional)
  "residual":     as in memory_python.py (optional)
  "load":         expected number of stored associations, used for the
                  default threshold (optional; default: retrieval capacity)
  "refine":       True (default) or False

Default pattern matching threshold
----------------------------------
Notation: V storage bits, L information-carrying bits set by one write.
  Heteroassociations: V = N_A N_B,       L = P_A P_B
  Autoassociations (N_A = N_B, P_A = P_B, as in memory_python.py):
                      V = N (N - 1),     L = P (P - 1)
  (each memory set M_i of an autoassociation contains its own element i,
  a clamped bit that carries no information).

After C random writes, a storage bit is set with probability
  rho(C) = 1 - (1 - L/V)^C ~ 1 - exp(-C L / V),
and the number of writes that yields density rho is
  C(rho) = ln(1 / (1 - rho)) V / L.

The threshold T is the smallest value (minimum 3, as in memory_python.py)
that satisfies two conditions, evaluated at the expected load C and its
density rho = rho(C):

(1) Overlap condition, as in the third-order memory:
        C^2 p(T) < 1,
    with p(T) the hypergeometric probability that two random input sets of
    size P_A share T elements. Otherwise, an unknown query would share T
    elements with some stored input.

(2) Chance-match condition:
        N_B binom(P_A, T) rho^T < 1.
    An unknown query of P_A elements contains binom(P_A, T) subsets of T
    elements. An output element receives all T votes of a given subset with
    probability rho^T. The kWTA cutoff rejects the query only if fewer than
    P_B output elements reach T votes; the condition keeps the expected
    number of such chance winners below one. For T = P_A, it is the
    condition of Willshaw et al. (1969) for a complete cue; it also implies
    (N_B - P_B) rho^T < 1, fewer than one spurious output element per
    matching subset of T elements. In the third-order memory the exponent is
    T(T-1)/2, and this condition is negligible at nominal capacity.

In a lightly loaded memory, condition (1) sets the threshold; near the
retrieval capacity, condition (2) does. If no T < P_A satisfies both, T = P_A.

The load C is config["load"] if given. Otherwise it is the retrieval
capacity C_ret: the number of random associations at which retrieval of all
stored items from complete queries remains exact in expectation. A complete
query casts P_A votes for each element of its stored output; an output
element outside it receives all P_A votes with probability rho^P_A, so
C_ret = C(rho_ret) with rho_ret the solution of
        C(rho) (N_B - P_B) rho^P_A = 1,
solved numerically by bisection. Unlike the third-order memory, the
second-order memory is not robust at nominal capacity (density 0.5), so the
default threshold is evaluated at C_ret rather than at nominal capacity.

Examples (P = 10). With N_A = N_B and P_A = P_B, the autoassociative
convention applies, as in memory_python.py:
  N = 1,000:  C_ret = 2,850,      default T = 8
  N = 50,000: C_ret = 2,268,998,  default T = 7
              load 200,000:       T = 4
For heteroassociations (V = N_A N_B), N = 1,000 gives C_ret = 2,597 and T = 8.
"""

import math
import numbers
import numpy as np


def _storage(NA, PA, NB, PB):
    """Storage bits V and information-carrying bits L per write."""
    if NA == NB and PA == PB:
        return NA * (NA - 1), PA * (PA - 1)
    return NA * NB, PA * PB


def _density(C, V, L):
    return 1.0 - math.exp(-C * L / V)


def _retrieval_capacity(NA, PA, NB, PB):
    """C_ret = C(rho_ret), with C(rho) (N_B - P_B) rho^P_A = 1."""
    V, L = _storage(NA, PA, NB, PB)

    def f(rho):   # logarithm of the left-hand side; increasing in rho
        return (math.log(-math.log(1.0 - rho) * V / L)
                + math.log(NB - PB) + PA * math.log(rho))

    lo, hi = 1e-12, 1.0 - 1e-12
    if f(hi) < 0:
        return -math.log(1.0 - hi) * V / L
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        lo, hi = (mid, hi) if f(mid) < 0 else (lo, mid)
    return -math.log(1.0 - lo) * V / L


def default_threshold(NA, PA, NB, PB, load=None):
    """Default pattern matching threshold (see module documentation)."""
    V, L = _storage(NA, PA, NB, PB)
    C = load if load is not None else _retrieval_capacity(NA, PA, NB, PB)
    C = max(C, 1.0)
    rho = _density(C, V, L)

    def overlap(T):       # condition (1): C^2 p(T)
        return (C**2 * math.comb(PA, T) * math.comb(NA - PA, PA - T)
                / math.comb(NA, PA))

    def chance(T):        # condition (2): N_B binom(P_A, T) rho^T
        return NB * math.comb(PA, T) * rho**T

    T = 3
    while T < PA and (overlap(T) >= 1 or chance(T) >= 1):
        T += 1
    return T


def Memory(config: dict) -> dict:
    # Extract hyperparameters
    NA, PA = config["A_parameters"]
    NB, PB = config["B_parameters"]

    # Default pattern matching threshold (minimum 3), see module documentation
    T = default_threshold(NA, PA, NB, PB, config.get("load"))

    # User-defined (scaled) threshold via get()
    if config.get("threshold") is not None:
        T = round(config["threshold"] * PA)

    T = max(3, T)

    # Refinement after the kWTA selection (default) or raw retrieval
    refine = config.get("refine", True) is not False

    # Optional residual: the number of non-matching query elements that may
    # be absorbed as noise, in multiples of PA. NA means unlimited (the default).
    r = config.get("residual")
    if isinstance(r, numbers.Real) and not isinstance(r, bool) and r >= 0:
        residual = math.floor(r * PA + 1e-9)
    else:
        residual = NA

    # Initialize enclosed memory dictionary and zero array
    mem = {}
    zero = np.zeros(NB + 1, dtype=np.int8)

    # Matching elements from the last retrieval. Empty upon initialization
    # and after a failed retrieval.
    last_matching = []

    def store(A, B=None):
        if B is None:
            B = A

        # Empty patterns store nothing
        if not A or not B:
            return

        v = zero.copy()
        v[B] = 1

        # Addressing: one memory set per input element (no expansion)
        for key in A:
            if key not in mem:
                mem[key] = v.copy()
            else:
                mem[key] = np.bitwise_or(mem[key], v)

    def retrieve(A):
        nonlocal last_matching
        last_matching = []

        X = A

        # Per-query threshold: at least T, and at most residual query
        # elements may be discarded as noise
        Tquery = max(T, len(A) - residual)

        while True:
            P = len(X)
            if P < Tquery:
                return []

            # Per-element contribution R_i = M_i
            Ri = np.zeros((P, NB + 1), dtype=np.int32)

            for i in range(P):
                Ri[i] = mem.get(X[i], zero)

            # Overall response R = sum of the M_i
            R = np.sum(Ri, axis=0)

            R_valid = R[1:]
            sorted_R = np.sort(R_valid)

            t_val = sorted_R[-PB] if PB <= len(sorted_R) else sorted_R[0]
            t = max(1, t_val)

            # kWTA cutoff: a matching subset of Tquery elements casts
            # Tquery votes for each of its output elements
            if t < Tquery:
                return []

            # Hard kWTA: the PB strongest output elements and all ties
            Y = [i for i in range(1, NB + 1) if R[i] >= t]

            # Per-element support: an element supports Y on its own if
            # Y is contained in its memory set, w_i = |M_i & Y| = |Y|
            w = np.sum(Ri[:, Y], axis=1)
            new_X = [X[i] for i in range(P) if w[i] == len(Y)]

            # Raw retrieval: a single kWTA selection. The matching elements
            # are those that fully support Y.
            if not refine:
                last_matching = new_X
                return Y

            # Refinement keeps the fully supporting elements. The next pass
            # returns the intersection of their memory sets, which contains
            # Y and is fully supported by all of them, so retrieval ends
            # after at most one refinement step (two passes).
            if len(new_X) == P:
                last_matching = list(new_X)
                return Y

            X = new_X

    def matching():
        return list(last_matching)

    def memorycount():
        return sum(np.sum(v) for v in mem.values())

    def clear():
        # Reset to the initial state.
        nonlocal last_matching
        mem.clear()
        last_matching = []

    return {
        "A_parameters": (NA, PA),
        "B_parameters": (NB, PB),
        "T": T,
        "residual": residual,
        "store": store,
        "retrieve": retrieve,
        "matching": matching,
        "clear": clear,
        "memorycount": memorycount,
        "backend": "python-second-order"
    }
