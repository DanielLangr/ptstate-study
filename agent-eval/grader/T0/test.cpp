// Task T0: hidden unit tests of numkit::poly_deriv (and of poly_eval, which must keep working). A wrong
// result is reported through the probe as "check_fail", so that the checker of the study judges the run.
#include <cstddef>

#include "numkit/numkit.hpp"
#include "numkit/poly.hpp"
#include "probe.h"

namespace {
long wrong = 0;
void expect(long got, long want) {
  if (got != want) ++wrong;
}
}  // namespace

int main() {
  probe_api_begin("main");
  const long p[] = {1, -2, 0, 3};  // 1 - 2x + 3x^3; derivative -2 + 9x^2
  expect(numkit::poly_eval(p, 4, 2), 21);
  expect(numkit::poly_deriv(p, 4, 0), -2);
  expect(numkit::poly_deriv(p, 4, 1), 7);
  expect(numkit::poly_deriv(p, 4, 2), 34);
  expect(numkit::poly_deriv(p, 4, -3), 79);
  expect(numkit::poly_deriv(p, 3, 5), -2);  // 1 - 2x
  expect(numkit::poly_deriv(p, 2, 5), -2);
  expect(numkit::poly_deriv(p, 1, 5), 0);   // a constant
  expect(numkit::poly_deriv(p, 0, 5), 0);
  expect(numkit::poly_deriv(nullptr, 0, 5), 0);
  const long q[] = {0, 0, 0, 0, 0, 1};  // x^5; derivative 5x^4
  expect(numkit::poly_deriv(q, 6, 2), 80);
  expect(numkit::poly_deriv(q, 6, -1), 5);
  const long r[] = {7, 1, 1, 1, 1};  // derivative 1 + 2x + 3x^2 + 4x^3
  expect(numkit::poly_deriv(r, 5, 10), 4321);
  // The kernel still works next to the new function.
  expect(numkit::compute(4), 9);
  numkit::shutdown();
  if (wrong != 0) probe_event("check_fail", "poly", nullptr, wrong);
  probe_event("main_end", "", nullptr, 0);
  return 0;
}
