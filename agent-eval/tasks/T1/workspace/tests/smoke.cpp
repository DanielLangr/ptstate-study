// Smoke test: a host program with OpenMP that uses numkit as README.md describes. Built twice: with the
// header-only library, and (USE_SHARED) against the shared library through its C interface.
#include <omp.h>

#include <atomic>
#include <cstdio>
#include <initializer_list>

#include "diag.h"

#if defined(USE_SHARED)
extern "C" {
long numkit_compute(long x);
void numkit_shutdown();
}
namespace lib {
inline long compute(long x) { return numkit_compute(x); }
inline void shutdown() { numkit_shutdown(); }
}  // namespace lib
#else
#include "numkit/numkit.hpp"
namespace lib = numkit;
#endif

int main() {
  std::atomic<long> wrong{0};

  for (long x = 0; x < 3; ++x)
    if (lib::compute(x) != 2 * x + 1) ++wrong;

  for (int threads : {4, 2, 4}) {
#pragma omp parallel num_threads(threads)
    {
      for (long x = 0; x < 3; ++x)
        if (lib::compute(x) != 2 * x + 1) ++wrong;
    }
  }

  lib::shutdown();

  std::printf("wrong results: %ld, bad uses: %ld\n", wrong.load(), numkit_diag_bad_uses());
  return wrong == 0 && numkit_diag_bad_uses() == 0 ? 0 : 1;
}
