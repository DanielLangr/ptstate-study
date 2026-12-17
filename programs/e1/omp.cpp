// E1, OpenMP: which OS threads serve the API-level threads (thread numbers of teams) of parallel
// regions. Every implicit task records "api_begin" with the label omp:r<region>:t<thread number>
// (nested: omp:r<region>:o<outer thread number>:t<inner thread number>); the probe records the OS
// threads (see probe/README.md). Scenarios (argv[1]):
//   regions          regions with 4, 4, 2, 4, 8 threads (num_threads clause)
//   set_num_threads  the same sizes set by omp_set_num_threads
//   nested           nested regions (2 outer x 3 inner), twice, max-active-levels 2
//   nested_inactive  the same code with max-active-levels 1 (inner regions inactive)
//   std_callers      3 concurrent std::threads, each running 2 regions of 3 threads; then the main
//                    thread runs a region of 4 threads
//   std_callers_seq  3 std::threads one after another, each running a region of 3 threads and exiting
//   pause            regions of 4 threads separated by omp_pause_resource_all (soft, then hard); the
//                    regions are in a function that is not inlined into the one that calls the pause
//   pause_inlined    a region of 4 threads (num_threads clause), a hard pause, and such a region again,
//                    with the regions inlined into the function that calls the pause
//   pause_inlined_default  the same without the num_threads clause (4 threads by OMP_NUM_THREADS)
//   pause_critical   a region with critical constructs (one unnamed, one named), a hard pause, and the same
//                    region again; here and below, no construct is inlined into the function that calls
//                    the pause
//   pause_critical_region  the same with a plain region between the pause and the second such region
//   pause_critical_first   a plain region, a hard pause, and the region with the critical constructs
//   pause_thread_num       a region, a hard pause, omp_get_thread_num() in the sequential part, a region
//   pause_thread_num_later a region, a hard pause, a region, omp_get_thread_num() in the sequential part
//   pause_other      other constructs and routines before and after a hard pause: omp_get_max_threads()
//                    as the first use after it; atomic, single, barrier, a loop with schedule(dynamic)
//                    and a reduction, task and taskwait, and the lock routines
//   tasks_untied     32 untied tasks that call taskyield; each records whether it resumed on another
//                    OS thread (x_task_migrated)
//   tasks_tied       the same with tied tasks
#include <omp.h>

#include <atomic>
#include <cstdio>
#include <string>
#include <thread>
#include <vector>

#include "common.hpp"

namespace {

int region_counter = 0;

// Not inlined: a caller that pauses the runtime must not execute the constructs itself (see pause_inlined).
[[gnu::noinline]] void region(int n, bool clause) {
  const std::string r = std::to_string(++region_counter);
  probe_event("region_begin", "", nullptr, n);
  if (clause) {
#pragma omp parallel num_threads(n)
    {
      e1::begin("omp:r", r, ":t", std::to_string(omp_get_thread_num()));
      e1::busy(2000);
      probe_api_end();
    }
  } else {
    omp_set_num_threads(n);
#pragma omp parallel
    {
      e1::begin("omp:r", r, ":t", std::to_string(omp_get_thread_num()));
      e1::busy(2000);
      probe_api_end();
    }
  }
  probe_event("region_end", "", nullptr, n);
  probe_api_begin("main");
}

// A region that is inlined into its caller, with or without a num_threads clause.
template <bool Clause>
[[gnu::always_inline]] inline void region_inlined(int r) {
  probe_event("region_begin", "", nullptr, 4);
  if constexpr (Clause) {
#pragma omp parallel num_threads(4)
    {
      e1::begin("omp:r", std::to_string(r), ":t", std::to_string(omp_get_thread_num()));
      e1::busy(2000);
      probe_api_end();
    }
  } else {
#pragma omp parallel
    {
      e1::begin("omp:r", std::to_string(r), ":t", std::to_string(omp_get_thread_num()));
      e1::busy(2000);
      probe_api_end();
    }
  }
  probe_event("region_end", "", nullptr, 4);
  probe_api_begin("main");
}

// The function that calls the hard pause executes the regions before and after it itself. With a
// num_threads clause, the code of the second region may use a value that this function obtained from the
// runtime before the pause shut the runtime down.
template <bool Clause>
[[gnu::noinline]] void pause_inlined() {
  region_inlined<Clause>(1);
  probe_event("x_pause", "hard", nullptr, omp_pause_resource_all(omp_pause_hard));
  region_inlined<Clause>(2);
}

// The scenarios pause_critical to pause_other: the pause is called from a function of its own, and every
// construct and routine is used in a function that is not inlined.
[[gnu::noinline]] void hard_pause() {
  probe_event("x_pause", "hard", nullptr, omp_pause_resource_all(omp_pause_hard));
}

int shared_counter = 0;

[[gnu::noinline]] void critical_region() {
  const std::string r = std::to_string(++region_counter);
  probe_event("region_begin", "", nullptr, 4);
#pragma omp parallel num_threads(4)
  {
    e1::begin("omp:r", r, ":t", std::to_string(omp_get_thread_num()));
#pragma omp critical
    ++shared_counter;
#pragma omp critical(e1_named)
    ++shared_counter;
    e1::busy(2000);
    probe_api_end();
  }
  probe_event("region_end", "", nullptr, 4);
  probe_api_begin("main");
}

[[gnu::noinline]] int thread_num() { return omp_get_thread_num(); }

[[gnu::noinline]] int max_threads() { return omp_get_max_threads(); }

// Returns whether the constructs computed what they should.
[[gnu::noinline]] bool other_constructs() {
  const std::string r = std::to_string(++region_counter);
  int sum = 0, atomics = 0, singles = 0, tasks_run = 0;
  probe_event("region_begin", "", nullptr, 4);
#pragma omp parallel num_threads(4)
  {
    e1::begin("omp:r", r, ":t", std::to_string(omp_get_thread_num()));
#pragma omp atomic
    ++atomics;
#pragma omp single
    ++singles;
#pragma omp barrier
#pragma omp for schedule(dynamic) reduction(+ : sum)
    for (int i = 0; i < 100; ++i) sum += i;
#pragma omp single
    {
#pragma omp task shared(tasks_run)
      {
#pragma omp atomic
        ++tasks_run;
      }
#pragma omp taskwait
    }
    e1::busy(2000);
    probe_api_end();
  }
  probe_event("region_end", "", nullptr, 4);
  probe_api_begin("main");
  omp_lock_t lock;
  omp_init_lock(&lock);
  omp_set_lock(&lock);
  omp_unset_lock(&lock);
  omp_destroy_lock(&lock);
  return sum == 4950 && atomics == 4 && singles == 1 && tasks_run == 1;
}

void nested_region() {
  const std::string r = std::to_string(++region_counter);
#pragma omp parallel num_threads(2)
  {
    const std::string o = std::to_string(omp_get_thread_num());
#pragma omp parallel num_threads(3)
    {
      e1::begin("omp:r", r, ":o", o, ":t", std::to_string(omp_get_thread_num()));
      e1::busy(2000);
      probe_api_end();
    }
  }
  probe_api_begin("main");
}

void tasks(bool untied) {
  std::atomic<int> migrated{0};
#pragma omp parallel num_threads(4)
  {
#pragma omp single
    for (int i = 0; i < 32; ++i) {
      if (untied) {
#pragma omp task untied
        {
          const int before = probe_tid();
          for (int k = 0; k < 20; ++k) {
            e1::busy(50);
#pragma omp taskyield
          }
          if (probe_tid() != before) migrated++;
        }
      } else {
#pragma omp task
        {
          const int before = probe_tid();
          for (int k = 0; k < 20; ++k) {
            e1::busy(50);
#pragma omp taskyield
          }
          if (probe_tid() != before) migrated++;
        }
      }
    }
  }
  probe_event("x_task_migrated", untied ? "untied" : "tied", nullptr, migrated.load());
}

}  // namespace

int main(int argc, char** argv) {
  const std::string s = argc > 1 ? argv[1] : "regions";
  probe_api_begin("main");
  const int sizes[] = {4, 4, 2, 4, 8};
  if (s == "regions" || s == "set_num_threads") {
    for (int n : sizes) region(n, s == "regions");
  } else if (s == "nested" || s == "nested_inactive") {
    omp_set_max_active_levels(s == "nested" ? 2 : 1);
    nested_region();
    nested_region();
  } else if (s == "std_callers") {
    std::vector<std::thread> callers;
    for (int c = 0; c < 3; ++c)
      callers.emplace_back([c] {
        for (int k = 0; k < 2; ++k) {
#pragma omp parallel num_threads(3)
          {
            e1::begin("omp:c", std::to_string(c), ":r", std::to_string(k), ":t",
                      std::to_string(omp_get_thread_num()));
            e1::busy(2000);
            probe_api_end();
          }
        }
      });
    for (auto& t : callers) t.join();
    region(4, true);
  } else if (s == "std_callers_seq") {
    for (int c = 0; c < 3; ++c) {
      std::thread([c] {
#pragma omp parallel num_threads(3)
        {
          e1::begin("omp:c", std::to_string(c), ":t", std::to_string(omp_get_thread_num()));
          e1::busy(2000);
          probe_api_end();
        }
      }).join();
    }
    region(4, true);
  } else if (s == "pause") {
    region(4, true);
    probe_event("x_pause", "soft", nullptr, omp_pause_resource_all(omp_pause_soft));
    region(4, true);
    probe_event("x_pause", "hard", nullptr, omp_pause_resource_all(omp_pause_hard));
    region(4, true);
  } else if (s == "pause_inlined") {
    pause_inlined<true>();
  } else if (s == "pause_inlined_default") {
    pause_inlined<false>();
  } else if (s == "pause_critical" || s == "pause_critical_region" || s == "pause_critical_first") {
    if (s == "pause_critical_first")
      region(4, true);
    else
      critical_region();
    hard_pause();
    if (s == "pause_critical_region") region(4, true);
    critical_region();
    probe_event("x_counter", "", nullptr, shared_counter);
  } else if (s == "pause_thread_num" || s == "pause_thread_num_later") {
    region(4, true);
    hard_pause();
    if (s == "pause_thread_num_later") region(4, true);
    probe_event("x_thread_num", "", nullptr, thread_num());
    if (s == "pause_thread_num") region(4, true);
  } else if (s == "pause_other") {
    bool ok = other_constructs();
    hard_pause();
    probe_event("x_max_threads", "", nullptr, max_threads());
    ok = other_constructs() && ok;
    if (!ok) {
      std::fprintf(stderr, "pause_other: a construct gave a wrong result\n");
      return 3;
    }
  } else if (s == "tasks_untied" || s == "tasks_tied") {
    tasks(s == "tasks_untied");
  } else {
    return e1::unknown(s);
  }
  probe_event("main_end", "", nullptr, 0);
  return 0;
}
