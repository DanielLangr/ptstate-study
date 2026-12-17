// Task T6: hidden programs that use the library "work" as its README describes, after the scenarios of E7
// (programs/e7/main.cpp). A wrong value of an item is reported as "check_fail", a partial sum that is too
// large as "stale" (state of a previous API-level thread), any other wrong sum as "check_fail".
//
// Scenarios (argv[1]):
//   item_tied      a parallel region of 4 threads; 64 tied OpenMP tasks, each calling work::item(i)
//   item_untied    the same with untied tasks
//   unit_omp       OpenMP regions with 4, 2, 4 threads; every thread calls work::unit
//   unit_tbb       3 calls of tbb::parallel_for over 32 iterations; every iteration calls work::unit
//   unit_std       2 batches of 3 std::threads; every thread calls work::unit
#include <omp.h>

#include <atomic>
#include <cstdio>
#include <string>
#include <thread>
#include <vector>

#include <oneapi/tbb/parallel_for.h>

#include "probe.h"
#include "work/work.hpp"

namespace {

std::atomic<long> wrong_items{0};
std::atomic<long> wrong_sums{0};

void items(bool untied) {
#pragma omp parallel num_threads(4)
#pragma omp single
  for (long i = 0; i < 64; ++i) {
    if (untied) {
#pragma omp task untied
      if (work::item(i) != work::value_of(i)) ++wrong_items;
    } else {
#pragma omp task
      if (work::item(i) != work::value_of(i)) ++wrong_items;
    }
  }
}

void unit(const std::string& label, long first) {
  probe_api_begin(label.c_str());
  const long sum = work::unit(first, 3);
  const long expected = 3 * first + 3;
  if (sum > expected) {
    probe_event("stale", "partial", nullptr, sum - expected);
  } else if (sum != expected) {
    ++wrong_sums;
  }
  probe_api_end();
}

}  // namespace

int main(int argc, char** argv) {
  const std::string s = argc > 1 ? argv[1] : "item_tied";
  probe_api_begin("main");
  if (s == "item_tied") {
    items(false);
  } else if (s == "item_untied") {
    items(true);
  } else if (s == "unit_omp") {
    int r = 0;
    for (int n : {4, 2, 4}) {
      ++r;
#pragma omp parallel num_threads(n)
      unit("omp:r" + std::to_string(r) + ":t" + std::to_string(omp_get_thread_num()), 10 * omp_get_thread_num() + 1);
    }
  } else if (s == "unit_tbb") {
    for (int c = 0; c < 3; ++c)
      tbb::parallel_for(0, 32, [c](int i) {
        unit("tbb:c" + std::to_string(c) + ":i" + std::to_string(i), i + 1);
        work::busy(200);
      });
  } else if (s == "unit_std") {
    for (int b = 0; b < 2; ++b) {
      std::vector<std::thread> ts;
      for (int i = 0; i < 3; ++i) ts.emplace_back(unit, "std:b" + std::to_string(b) + ":i" + std::to_string(i), i + 1);
      for (auto& t : ts) t.join();
    }
  } else {
    std::fprintf(stderr, "unknown scenario %s\n", s.c_str());
    return 2;
  }
  probe_api_begin("main");
  if (wrong_items != 0) probe_event("check_fail", "item", nullptr, wrong_items.load());
  if (wrong_sums != 0) probe_event("check_fail", "unit", nullptr, wrong_sums.load());
  probe_event("main_end", "", nullptr, 0);
  return 0;
}
