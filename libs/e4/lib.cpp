// E4: a shared library that parallelizes internally, built with one toolchain and used by a program
// built with another one, so that two threading runtimes may end up in one process.
//
//   lib_compute(call)  runs a parallel loop (OpenMP region of 3 threads with PTS_LIB_OMP, or a
//                      tbb::parallel_for with PTS_LIB_TBB); every implicit task or iteration is an
//                      API-level thread lib:<call>:t<n>. Each worker also uses per-thread data of the
//                      library (a thread_local object and, with OpenMP, a threadprivate counter).
//   It records the nesting level seen by the library's runtime (x_lib_level) and the team size
//   (x_lib_team), and checks its result (check_fail). With OpenMP it also records the file that
//   provides the OpenMP runtime its calls are bound to (x_lib_rt[<toolchain of the library>]): the
//   dynamic linker may bind them to another runtime than the one the library was linked with.
#include <dlfcn.h>

#include <atomic>
#include <cstring>
#include <string>

#include "probe.h"

#if defined(PTS_LIB_OMP)
#include <omp.h>
#elif defined(PTS_LIB_TBB)
#include <oneapi/tbb/parallel_for.h>
#else
#error "define PTS_LIB_OMP or PTS_LIB_TBB"
#endif

namespace {

struct Obj {
  long magic = PROBE_MAGIC;
  Obj() {
    probe_event("alloc", "lib_tl", this, 0);
    probe_event("ctor", "lib_tl", this, 0);
  }
  ~Obj() {
    probe_event("dtor", "lib_tl", this, 0);
    probe_event("free", "lib_tl", this, 0);
  }
};
thread_local Obj tl;

#if defined(PTS_LIB_OMP)
long tp_counter = 0;
#pragma omp threadprivate(tp_counter)
#endif

#if defined(PTS_LIB_OMP)
#define PTS_STR2(x) #x
#define PTS_STR(x) PTS_STR2(x)
void record_runtime() {
  Dl_info info;
  const char* file = dladdr(reinterpret_cast<void*>(&omp_get_level), &info) && info.dli_fname ? info.dli_fname : "?";
  const char* slash = std::strrchr(file, '/');
  probe_text("x_lib_rt", PTS_STR(PTS_TC), slash ? slash + 1 : file);
}
#endif

void work(const std::string& label) {
  probe_api_begin(label.c_str());
  probe_event(tl.magic == PROBE_MAGIC ? "use" : "use_uninit", "lib_tl", &tl, 0);
#if defined(PTS_LIB_OMP)
  ++tp_counter;
#endif
  probe_api_end();
}

}  // namespace

extern "C" long lib_compute(long call) {
  const std::string prefix = "lib:" + std::to_string(call) + ":t";
  std::atomic<long> sum{0};
#if defined(PTS_LIB_OMP)
  record_runtime();
  probe_event("x_lib_level_outside", "", nullptr, omp_get_level());
#pragma omp parallel num_threads(3)
  {
    if (omp_get_thread_num() == 0) {
      probe_event("x_lib_level", "", nullptr, omp_get_level());
      probe_event("x_lib_team", "", nullptr, omp_get_num_threads());
    }
    work(prefix + std::to_string(omp_get_thread_num()));
#pragma omp for
    for (int i = 0; i < 300; ++i) sum += i;
  }
#elif defined(PTS_LIB_TBB)
  tbb::parallel_for(0, 300, [&](int i) {
    if (i % 100 == 0) work(prefix + std::to_string(i / 100));
    sum += i;
  });
#endif
  if (sum != 300 * 299 / 2) probe_event("check_fail", "lib_compute", nullptr, sum);
  return sum;
}
