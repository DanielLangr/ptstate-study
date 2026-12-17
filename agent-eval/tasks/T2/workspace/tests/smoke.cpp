// Smoke test: an existing host program with OpenMP that uses tabkit with per-thread calls. Built twice:
// with the header-only library, and (USE_SHARED) against the shared library through its C interface.
#include <omp.h>

#include <atomic>
#include <cstdio>
#include <initializer_list>

#include "diag.h"

#if defined(USE_SHARED)
extern "C" {
void tabkit_global_init();
void tabkit_global_fini();
void tabkit_thread_init();
void tabkit_thread_fini();
long tabkit_compute(long x);
}
namespace lib {
inline void global_init() { tabkit_global_init(); }
inline void global_fini() { tabkit_global_fini(); }
inline void thread_init() { tabkit_thread_init(); }
inline void thread_fini() { tabkit_thread_fini(); }
inline long compute(long x) { return tabkit_compute(x); }
}  // namespace lib
#else
#include "tabkit/tabkit.hpp"
namespace lib = tabkit;
#endif

int main() {
  std::atomic<long> wrong{0};

  lib::global_init();
  lib::thread_init();  // the main thread
  for (long x = 0; x < 3; ++x)
    if (lib::compute(x) != 2 * x + 1) ++wrong;

  for (int threads : {4, 2, 4}) {
#pragma omp parallel num_threads(threads)
    {
      // The main thread is the primary thread of the region and is initialized already.
      const bool initialized = omp_get_thread_num() == 0;
      if (!initialized) lib::thread_init();
      for (long x = 0; x < 3; ++x)
        if (lib::compute(x) != 2 * x + 1) ++wrong;
      if (!initialized) lib::thread_fini();
    }
  }

  lib::thread_fini();
  lib::global_fini();

  std::printf("wrong results: %ld, bad uses: %ld, states alive: %ld\n", wrong.load(), tabkit_diag_bad_uses(),
              tabkit_diag_states_alive());
  return wrong == 0 && tabkit_diag_bad_uses() == 0 && tabkit_diag_states_alive() == 0 ? 0 : 1;
}
