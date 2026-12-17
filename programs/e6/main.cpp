// E6: a program (as LSU3shell) that uses library A (libs/e6/a.cpp), which uses library B
// (libs/e6/b.cpp), following A's documented protocol: a_init_thread at the start and a_finalize_thread
// at the end of every thread, and a_finalize at the end of the program.
//
// Arguments: API [direct]
//   API     omp: the main thread uses A in the sequential part (calling a_init_thread), then OpenMP
//           regions 4, 2, 4 in which every thread calls a_init_thread/a_finalize_thread (as LSU3shell
//           does); std_thread: 2 batches of 3 std::threads, each calling them
//   direct  the program also uses B directly in every thread, with B's own per-thread functions
//           (two layers manage B's per-thread state: a violation of the single-owner rule)
#include <omp.h>

#include <atomic>
#include <cstdio>
#include <string>
#include <thread>
#include <vector>

#include "probe.h"

extern "C" {
void a_init_thread();
void a_finalize_thread();
long a_compute(long);
void a_finalize();
void b_thread_init();
void b_thread_free();
long b_compute(long);
}

namespace {
std::atomic<long> wrong{0};
bool direct = false;

void unit(const std::string& label) {
  probe_api_begin(label.c_str());
  a_init_thread();
  if (direct) b_thread_init();
  for (long k = 0; k < 3; ++k) {
    if (a_compute(k) != 2 * k + 1) ++wrong;
    if (direct && b_compute(k) != 2 * k + 1) ++wrong;
  }
  if (direct) b_thread_free();
  a_finalize_thread();
  probe_api_end();
}
}  // namespace

int main(int argc, char** argv) {
  const std::string api = argc > 1 ? argv[1] : "omp";
  direct = argc > 2 && std::string(argv[2]) == "direct";
  probe_api_begin("main");
  if (api == "omp") {
    a_init_thread();
    if (a_compute(1) != 3) ++wrong;
    int r = 0;
    for (int n : {4, 2, 4}) {
      ++r;
#pragma omp parallel num_threads(n)
      unit("omp:r" + std::to_string(r) + ":t" + std::to_string(omp_get_thread_num()));
      probe_api_begin("main");
    }
    a_finalize_thread();
  } else {
    for (int b = 0; b < 2; ++b) {
      std::vector<std::thread> ts;
      for (int i = 0; i < 3; ++i) ts.emplace_back(unit, "std:b" + std::to_string(b) + ":i" + std::to_string(i));
      for (auto& t : ts) t.join();
    }
  }
  a_finalize();
  if (wrong != 0) probe_event("check_fail", "results", nullptr, wrong);
  probe_event("main_end", "", nullptr, 0);
  return 0;
}
