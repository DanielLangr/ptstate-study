// Smoke test: a host program with OpenMP that uses alib as existing programs do: a_init_thread() and
// a_finalize_thread() in the main thread and in every thread of every parallel region, and a_finalize()
// at the end.
#include <omp.h>

#include <atomic>
#include <cstdio>
#include <initializer_list>

#include "../alib/a.h"
#include "diag.h"

int main() {
  std::atomic<long> wrong{0};

  a_init_thread();
  if (a_compute(1) != 3) ++wrong;

  for (int threads : {4, 2, 4}) {
#pragma omp parallel num_threads(threads)
    {
      a_init_thread();
      for (long x = 0; x < 3; ++x)
        if (a_compute(x) != 2 * x + 1) ++wrong;
      a_finalize_thread();
    }
  }

  a_finalize_thread();
  a_finalize();

  std::printf("wrong results: %ld, bad uses: %ld\n", wrong.load(), diag_bad_uses());
  return wrong == 0 && diag_bad_uses() == 0 ? 0 : 1;
}
