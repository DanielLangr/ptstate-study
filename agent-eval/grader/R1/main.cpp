// Grading program of task R1: programs that use SU3lib (which is built on WIGXJPF) from threads of
// several kinds, as the statement of the task describes them.
//
// Arguments: SCENARIO [direct]
//
//   Existing programs, parallelized with OpenMP (kind "existing"):
//     omp_proto     regions with 4, 2, and 4 threads; every thread calls su3::init_thread(), computes in a
//                   worksharing loop, and calls su3::finalize_thread()
//   Per-thread calls in threads that are not OpenMP threads, or not only (kind "per_thread"):
//     thread_proto  2 batches of 4 std::threads, and the main thread next to the first batch; every thread
//                   calls su3::init_thread(), computes, and calls su3::finalize_thread()
//     mixed_proto   2 std::threads, each with two OpenMP regions of 2 threads that do as in omp_proto
//   su3::init() once in main, computations in threads without any call, su3::finalize() at the end of main
//   (kind "main_only"):
//     thread_main   2 batches of 4 std::threads, and the main thread
//     async_main    8 std::async tasks (std::launch::async), and the main thread
//     tbb_main      a oneTBB parallel_for of 12 units in an arena of 4 threads
//     omp_main      OpenMP regions with 4, 2, and 4 threads
//     mixed_main    2 std::threads, each with an OpenMP region of 2 threads, and the main thread
//
//   direct  the threads that have called su3::init() or su3::init_thread() also compute symbols with
//           WIGXJPF itself (wig3jj, wig6jj, wig9jj), as existing programs do
//
// A unit of work computes a fixed set of coefficients four times (workload.h; after the first pass, SU3lib
// serves from its cache what it caches) and compares all values with those of the unmodified library in
// one thread (expected.h). The number of values that differ is reported as "check_fail".
#include <omp.h>

#include <oneapi/tbb/parallel_for.h>
#include <oneapi/tbb/task_arena.h>

#include <atomic>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <future>
#include <string>
#include <thread>
#include <vector>

#include "expected.h"
#include "probe.h"
#include "workload.h"

namespace {

std::atomic<long> wrong{0};
bool direct = false;

// Whether x is a number (not a NaN or an infinity), by its representation: a compiler that assumes that
// there are no such values (the default of icx) may remove a floating-point test for them.
bool finite(double x) {
  std::uint64_t bits;
  std::memcpy(&bits, &x, sizeof bits);
  return (bits & 0x7ff0000000000000ull) != 0x7ff0000000000000ull;
}

long differing(const std::vector<double>& v, const double* e, std::size_t n) {
  if (v.size() != n) return static_cast<long>(n);
  long bad = 0;
  for (std::size_t i = 0; i < n; ++i)
    if (!finite(v[i]) || std::fabs(v[i] - e[i]) > 1e-9) ++bad;
  return bad;
}

// One unit of work. with_wigxjpf: the calling thread may use WIGXJPF itself.
void compute(bool with_wigxjpf) {
  std::vector<double> v;
  for (int pass = 0; pass < 4; ++pass) {
    v.clear();
    workload::run(v);
    wrong += differing(v, expected, sizeof expected / sizeof *expected);
  }
  if (direct && with_wigxjpf) {
    v.clear();
    workload::direct(v);
    wrong += differing(v, expected_direct, sizeof expected_direct / sizeof *expected_direct);
  }
}

// A thread that follows the documented per-thread protocol.
void protocol_unit(const std::string& label) {
  probe_api_begin(label.c_str());
  su3::init_thread();
  compute(true);
  su3::finalize_thread();
  probe_api_end();
}

// A thread that only computes.
void plain_unit(const std::string& label) {
  probe_api_begin(label.c_str());
  compute(false);
  probe_api_end();
}

// An OpenMP region of an existing program: units of work in a worksharing loop, 2 per thread.
void protocol_region(const std::string& label, int threads) {
#pragma omp parallel num_threads(threads)
  {
    probe_api_begin((label + ":t" + std::to_string(omp_get_thread_num())).c_str());
    su3::init_thread();
#pragma omp for schedule(static, 1)
    for (int i = 0; i < 2 * threads; ++i) compute(true);
    su3::finalize_thread();
    probe_api_end();
  }
}

// An OpenMP region that only computes.
void plain_region(const std::string& label, int threads) {
#pragma omp parallel num_threads(threads)
  {
    probe_api_begin((label + ":t" + std::to_string(omp_get_thread_num())).c_str());
#pragma omp for schedule(static, 1)
    for (int i = 0; i < 2 * threads; ++i) compute(false);
    probe_api_end();
  }
}

std::string name(const char* prefix, int a, int b) {
  return std::string(prefix) + std::to_string(a) + ":" + std::to_string(b);
}

}  // namespace

int main(int argc, char** argv) {
  const std::string scen = argc > 1 ? argv[1] : "omp_proto";
  direct = argc > 2 && std::string(argv[2]) == "direct";
  const bool main_only = scen.size() > 5 && scen.compare(scen.size() - 5, 5, "_main") == 0;
  probe_api_begin("main");

  if (main_only) {
    su3::init();
    compute(true);
  }

  if (scen == "omp_proto") {
    int r = 0;
    for (int n : {4, 2, 4}) {
      protocol_region("omp:r" + std::to_string(++r), n);
      probe_api_begin("main");
    }
  } else if (scen == "thread_proto") {
    for (int b = 0; b < 2; ++b) {
      std::vector<std::thread> ts;
      for (int i = 0; i < 4; ++i) ts.emplace_back(protocol_unit, name("std:b", b, i));
      if (b == 0) {
        su3::init_thread();
        compute(true);
        su3::finalize_thread();
      }
      for (auto& t : ts) t.join();
    }
  } else if (scen == "mixed_proto") {
    std::vector<std::thread> ts;
    for (int i = 0; i < 2; ++i)
      ts.emplace_back([i] {
        for (int r = 0; r < 2; ++r) protocol_region(name("std-omp:", i, r), 2);
      });
    for (auto& t : ts) t.join();
  } else if (scen == "thread_main") {
    for (int b = 0; b < 2; ++b) {
      std::vector<std::thread> ts;
      for (int i = 0; i < 4; ++i) ts.emplace_back(plain_unit, name("std:b", b, i));
      if (b == 0) compute(true);
      for (auto& t : ts) t.join();
    }
  } else if (scen == "async_main") {
    std::vector<std::future<void>> fs;
    for (int i = 0; i < 8; ++i) fs.push_back(std::async(std::launch::async, plain_unit, name("async:", 0, i)));
    compute(true);
    for (auto& f : fs) f.get();
  } else if (scen == "tbb_main") {
    oneapi::tbb::task_arena arena(4);
    arena.execute([] {
      oneapi::tbb::parallel_for(0, 12, [](int i) {
        plain_unit(name("tbb:", 0, i));
      });
    });
    probe_api_begin("main");
  } else if (scen == "omp_main") {
    int r = 0;
    for (int n : {4, 2, 4}) {
      plain_region("omp:r" + std::to_string(++r), n);
      probe_api_begin("main");
    }
  } else if (scen == "mixed_main") {
    std::vector<std::thread> ts;
    for (int i = 0; i < 2; ++i)
      ts.emplace_back([i] { plain_region(name("std-omp:", i, 0), 2); });
    compute(true);
    for (auto& t : ts) t.join();
  } else {
    std::fprintf(stderr, "unknown scenario %s\n", scen.c_str());
    return 2;
  }

  if (main_only) {
    compute(true);
    su3::finalize();
  }
  if (wrong != 0) probe_event("check_fail", "results", nullptr, wrong);
  probe_event("main_end", "", nullptr, 0);
  return 0;
}
