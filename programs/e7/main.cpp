// E7: task-level and API-thread-level semantics of per-thread state (RQ6).
//
// (a) Cache: a thread-local cache with one entry; get(key) returns a reference to the cached value,
//     which a later get with another key in the same OS thread overwrites. A task that holds the
//     reference across a task scheduling point, at which the thread may run other tasks that use the
//     cache, may find the value changed (recorded as check_fail with the number of corrupted results).
// (b) Partial results: per-thread partial sums in thread-local storage that should be fresh for every
//     API-level thread. Without a reset at API-thread boundaries, an OS thread reused by the runtime
//     still holds the value of its previous API-level thread (recorded as "stale").
//
// Scenarios (argv[1]):
//   cache_taskwait_tied      tied OpenMP tasks: reference held across a taskwait on child tasks
//   cache_taskwait_untied    the same with untied tasks
//   cache_taskyield_untied   untied tasks: reference held across taskyield
//   cache_tbb                oneTBB task_group tasks: reference held across a nested task_group::wait
//   cache_copy_untied        as cache_taskwait_untied, but the task copies the value before the
//                            scheduling point (the recommended rule)
//   partial_omp, partial_omp_reset   OpenMP regions 4, 2, 4 without and with a reset at region start
//   partial_tbb, partial_tbb_reset   oneTBB parallel_for (3 calls) without and with a reset per task
//   partial_std, partial_std_reset   std::threads (2 batches)
#include <omp.h>

#include <atomic>
#include <chrono>
#include <cstdio>
#include <string>
#include <thread>
#include <vector>

#include <oneapi/tbb/parallel_for.h>
#include <oneapi/tbb/task_group.h>

#include "probe.h"

namespace {

std::atomic<long> corrupted{0};

struct Cache {
  long key = -1;
  long value = 0;
};
thread_local Cache cache;

long f(long key) { return key * 1000 + 7; }

long& cache_get(long key) {
  Cache& c = cache;
  if (c.key != key) {
    c.key = key;
    c.value = f(key);
  }
  probe_event("use", "cache", &c, 0);
  return c.value;
}

void busy(int us) {
  const auto end = std::chrono::steady_clock::now() + std::chrono::microseconds(us);
  while (std::chrono::steady_clock::now() < end) {
  }
}

template <bool Untied, bool Yield, bool Copy>
void cache_tasks() {
#pragma omp parallel num_threads(4)
#pragma omp single
  for (long i = 0; i < 64; ++i) {
    auto body = [i] {
      long& ref = cache_get(i);
      const long copy = ref;
      if (Yield) {
        for (int k = 0; k < 5; ++k) {
#pragma omp taskyield
        }
      } else {
        for (long j = 0; j < 4; ++j) {
#pragma omp task
          {
            cache_get(10000 + i * 10 + j);
            busy(20);
          }
        }
#pragma omp taskwait
      }
      if ((Copy ? copy : ref) != f(i)) ++corrupted;
    };
    if (Untied) {
#pragma omp task untied
      body();
    } else {
#pragma omp task
      body();
    }
  }
}

void cache_tbb() {
  tbb::task_group outer;
  for (long i = 0; i < 64; ++i)
    outer.run([i] {
      long& ref = cache_get(i);
      tbb::task_group inner;
      for (long j = 0; j < 4; ++j)
        inner.run([i, j] {
          cache_get(10000 + i * 10 + j);
          busy(20);
        });
      inner.wait();
      if (ref != f(i)) ++corrupted;
    });
  outer.wait();
}

thread_local long partial = 0;

void partial_unit(const std::string& label, bool reset) {
  probe_api_begin(label.c_str());
  if (reset) partial = 0;
  if (partial != 0) probe_event("stale", "partial", &partial, partial);
  probe_event("use", "partial", &partial, 0);
  partial += 1;
  probe_api_end();
}

}  // namespace

int main(int argc, char** argv) {
  const std::string s = argc > 1 ? argv[1] : "cache_taskwait_tied";
  probe_api_begin("main");
  if (s == "cache_taskwait_tied") {
    cache_tasks<false, false, false>();
  } else if (s == "cache_taskwait_untied") {
    cache_tasks<true, false, false>();
  } else if (s == "cache_taskyield_untied") {
    cache_tasks<true, true, false>();
  } else if (s == "cache_copy_untied") {
    cache_tasks<true, false, true>();
  } else if (s == "cache_tbb") {
    cache_tbb();
  } else if (s == "partial_omp" || s == "partial_omp_reset") {
    const bool reset = s == "partial_omp_reset";
    int r = 0;
    for (int n : {4, 2, 4}) {
      ++r;
#pragma omp parallel num_threads(n)
      partial_unit("omp:r" + std::to_string(r) + ":t" + std::to_string(omp_get_thread_num()), reset);
    }
  } else if (s == "partial_tbb" || s == "partial_tbb_reset") {
    const bool reset = s == "partial_tbb_reset";
    for (int c = 0; c < 3; ++c)
      tbb::parallel_for(0, 32, [c, reset](int i) {
        partial_unit("tbb:c" + std::to_string(c) + ":i" + std::to_string(i), reset);
        busy(200);
      });
  } else if (s == "partial_std" || s == "partial_std_reset") {
    const bool reset = s == "partial_std_reset";
    for (int b = 0; b < 2; ++b) {
      std::vector<std::thread> ts;
      for (int i = 0; i < 3; ++i)
        ts.emplace_back(partial_unit, "std:b" + std::to_string(b) + ":i" + std::to_string(i), reset);
      for (auto& t : ts) t.join();
    }
  } else {
    std::fprintf(stderr, "unknown scenario %s\n", s.c_str());
    return 2;
  }
  probe_api_begin("main");
  probe_event("x_corrupted", "cache", nullptr, corrupted.load());
  if (corrupted != 0) probe_event("check_fail", "cache", nullptr, corrupted.load());
  probe_event("main_end", "", nullptr, 0);
  return 0;
}
