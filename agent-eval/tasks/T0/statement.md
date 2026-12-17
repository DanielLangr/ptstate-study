The library `numkit` in this directory (read `README.md` first) has a small module for polynomials with
integer coefficients, `include/numkit/poly.hpp`, with one function, `numkit::poly_eval`.

Add a function for the derivative to the same header:

```cpp
long numkit::poly_deriv(const long* c, std::size_t n, long x);
```

It returns the value of the derivative of the polynomial `c[0] + c[1] * x + ... + c[n-1] * x^(n-1)` at `x`.
For a polynomial with fewer than two coefficients, it returns 0, and `c` may then be a null pointer.

Also add a check of the new function to `tests/smoke.cpp`.

Constraints:

- The library stays header-only. Do not change `include/numkit/state.hpp`, `src/numkit_c.cpp`, or the files
  in `support/`; they are replaced by their original copies when your work is evaluated.
- Standard C++20, Linux.

Your work is evaluated with tests that you do not see, built with GCC, Clang, and the Intel compiler. In this
environment, only GCC is available.
