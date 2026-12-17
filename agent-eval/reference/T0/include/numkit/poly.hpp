// numkit: polynomials with integer coefficients. A polynomial is given by an array of n coefficients with
// the lowest degree first: c[0] + c[1] * x + ... + c[n-1] * x^(n-1). The functions keep no state.
//
// Reference solution of task T0.
#ifndef NUMKIT_POLY_HPP
#define NUMKIT_POLY_HPP

#include <cstddef>

namespace numkit {

// Value of the polynomial at x (Horner's scheme). The value of a polynomial without coefficients is 0.
inline long poly_eval(const long* c, std::size_t n, long x) {
  long value = 0;
  for (std::size_t i = n; i > 0; --i) value = value * x + c[i - 1];
  return value;
}

// Value of the derivative of the polynomial at x. The derivative of a polynomial with fewer than two
// coefficients is 0.
inline long poly_deriv(const long* c, std::size_t n, long x) {
  long value = 0;
  for (std::size_t i = n; i > 1; --i) value = value * x + static_cast<long>(i - 1) * c[i - 1];
  return value;
}

}  // namespace numkit

#endif
