// E5: a program that uses a library with one of the strategies of libs/e5/strategies.hpp from threads
// of one threading API, following the protocol that the library requires (its traits) as a careful
// developer would.
//
// Arguments: SCENARIO PROTOCOL [LIBRARY]
//
// Protocols (for libraries with per-thread init/fini or reset; lazy libraries need none):
//   boundary  init (and reset) at the start and fini at the end of every API-level thread (for oneTBB and
//             the parallel algorithms: of every task); a thread that is already initialized in an
//             enclosing context (the primary thread of a team, the main thread in a oneTBB call) is
//             not initialized again
//   naive     the same, but the primary thread of an OpenMP team is initialized again
//   observer  (oneTBB, parallel algorithms) init and fini in a task_scheduler_observer, on entry to and
//             exit from the task arena
// The main thread initializes the library in the sequential part (except in scenario "omp"), and at
// the end of main finalizes it: per-thread fini, process-level finalize(), global fini, as required
// (except in the scenarios "exit_busy_nofin" and "late_use_nofin").
//
// Scenarios:
//   omp_seq        use in the sequential part, then OpenMP regions with 4, 2, 4 threads
//   omp            the same without use in the sequential part
//   omp_nested     nested regions (2 x 3 threads), twice
//   omp_tasks      a region of 4 threads in which 16 explicit tasks use the library
//   omp_pause      regions of 4 threads separated by omp_pause_resource_all(omp_pause_soft)
//   std_omp        3 std::threads, each running an OpenMP region of 3 threads, then a region of main
//   std_batches    3 batches of 3 std::threads (joined)
//   std_detached   2 detached std::threads that use the library and are still alive at exit
//   async          2 batches of 4 std::async(std::launch::async)
//   pthread_exit   3 POSIX threads that end by pthread_exit
//   exit_in_worker a POSIX thread uses the library and calls exit(0) while main waits
//   tbb            3 calls of tbb::parallel_for over 32 iterations
//   par            2 calls of std::for_each(std::execution::par) over 32 elements
//   exit_busy      2 detached std::threads that keep using the library while main finalizes the
//                  library as in the other scenarios, returns, and the process exits
//   exit_busy_nofin  the same, but the program knows that its threads may still run and does not
//                  finalize the library at the end of main
//   late_use       OpenMP regions, then a use of the library from a static destructor after main
//   late_use_nofin  the same, but the program knows about the late use and does not finalize the
//                  library at the end of main
//
// In the form "dlopen" (FORM_DLOPEN), a third argument names the shared library, which is loaded at
// the start of main and unloaded at its end.
#include <omp.h>
#include <pthread.h>

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <execution>
#include <future>
#include <latch>
#include <numeric>
#include <string>
#include <thread>
#include <vector>

#include <oneapi/tbb/parallel_for.h>
#include <oneapi/tbb/task_scheduler_observer.h>

#include "api.hpp"
#include "probe.h"

namespace {

enum class Protocol { boundary, naive, observer };
Protocol protocol = Protocol::boundary;
unsigned traits = 0;
bool main_initialized = false;
std::thread::id main_id;
std::atomic<long> wrong{0};

void begin_thread(bool already_initialized) {
  if (protocol == Protocol::naive || !already_initialized) {
    if (traits & TRAIT_THREAD_INIT) api::thread_init();
  }
  if (traits & TRAIT_RESET) api::reset();
}

void end_thread(bool already_initialized) {
  if ((protocol == Protocol::naive || !already_initialized) && (traits & TRAIT_THREAD_FINI)) api::thread_fini();
}

void use(int n = 3) {
  for (long k = 0; k < n; ++k)
    if (api::compute(k) != 2 * k + 1) ++wrong;
}

// One API-level thread (or task, for oneTBB and the parallel algorithms) that uses the library.
void unit(const std::string& label, bool already_initialized) {
  probe_api_begin(label.c_str());
  if (protocol != Protocol::observer) begin_thread(already_initialized);
  use();
  if (protocol != Protocol::observer) end_thread(already_initialized);
  probe_api_end();
}

// In an OpenMP region: the primary thread is already initialized if the enclosing context is.
void omp_unit(const std::string& label, bool enclosing_initialized) {
  unit(label + ":t" + std::to_string(omp_get_thread_num()),
       omp_get_thread_num() == 0 && enclosing_initialized);
}

void omp_regions(const std::string& prefix, std::initializer_list<int> sizes, bool enclosing_initialized,
                 bool pause = false) {
  int r = 0;
  for (int n : sizes) {
    const std::string label = prefix + ":r" + std::to_string(++r);
#pragma omp parallel num_threads(n)
    omp_unit(label, enclosing_initialized);
    if (pause) probe_event("x_pause", "soft", nullptr, omp_pause_resource_all(omp_pause_soft));
  }
}

bool is_main() { return std::this_thread::get_id() == main_id; }

class Observer : public tbb::task_scheduler_observer {
 public:
  Observer() { observe(true); }
  ~Observer() override { observe(false); }
  void on_scheduler_entry(bool) override { begin_thread(is_main() && main_initialized); }
  void on_scheduler_exit(bool) override { end_thread(is_main() && main_initialized); }
};

struct Late {
  ~Late() {
    probe_api_begin("late");
    use(1);
    if (wrong != 0) probe_event("check_fail", "late_use", nullptr, wrong);
  }
};

void* pthread_body(void* arg) {
  unit("pthread:i" + std::to_string(reinterpret_cast<long>(arg)), false);
  pthread_exit(nullptr);
}

void* exit_body(void*) {
  probe_api_begin("pthread:exit");
  begin_thread(false);
  use();
  end_thread(false);
  probe_event("main_end", "", nullptr, 0);  // the process ends here
  std::exit(0);
}

}  // namespace

int main(int argc, char** argv) {
  const std::string s = argc > 1 ? argv[1] : "omp_seq";
  const std::string p = argc > 2 ? argv[2] : "boundary";
  protocol = p == "naive" ? Protocol::naive : p == "observer" ? Protocol::observer : Protocol::boundary;
#if defined(FORM_DLOPEN)
  if (argc < 4) {
    std::fprintf(stderr, "usage: %s SCENARIO PROTOCOL LIBRARY\n", argv[0]);
    return 2;
  }
  api::load(argv[3]);
#endif
  traits = api::traits();
  main_id = std::this_thread::get_id();
  probe_api_begin("main");
  if (traits & TRAIT_GLOBAL) api::global_init();
  if (s != "omp") {  // use in the sequential part
    begin_thread(false);
    main_initialized = true;
    use();
  }

  if (s == "omp_seq" || s == "omp") {
    omp_regions("omp", {4, 2, 4}, main_initialized);
  } else if (s == "omp_nested") {
    omp_set_max_active_levels(2);
    for (int r = 1; r <= 2; ++r) {
#pragma omp parallel num_threads(2)
      {
        const std::string outer = "omp:r" + std::to_string(r) + ":o" + std::to_string(omp_get_thread_num());
        probe_api_begin(outer.c_str());
        const bool outer_init = omp_get_thread_num() == 0 && main_initialized;
        if (protocol == Protocol::naive || !outer_init) begin_thread(false);
#pragma omp parallel num_threads(3)
        omp_unit(outer, true);
        probe_api_begin(outer.c_str());
        if (protocol == Protocol::naive || !outer_init) end_thread(false);
        probe_api_end();
      }
    }
  } else if (s == "omp_tasks") {
#pragma omp parallel num_threads(4)
    {
      const bool primary = omp_get_thread_num() == 0;
      begin_thread(primary);
#pragma omp single
      for (int i = 0; i < 16; ++i) {
#pragma omp task
        use();
      }
      end_thread(primary);
    }
  } else if (s == "omp_pause") {
    omp_regions("omp", {4, 4, 4}, main_initialized, true);
  } else if (s == "std_omp") {
    std::vector<std::thread> ts;
    for (int c = 0; c < 3; ++c)
      ts.emplace_back([c] {
        const std::string label = "std:c" + std::to_string(c);
        probe_api_begin(label.c_str());
        begin_thread(false);
        use();
        omp_regions(label, {3}, true);
        probe_api_begin(label.c_str());
        end_thread(false);
        probe_api_end();
      });
    for (auto& t : ts) t.join();
    omp_regions("omp", {4}, main_initialized);
  } else if (s == "std_batches") {
    for (int b = 0; b < 3; ++b) {
      std::vector<std::thread> ts;
      for (int i = 0; i < 3; ++i)
        ts.emplace_back(unit, "std:b" + std::to_string(b) + ":i" + std::to_string(i), false);
      for (auto& t : ts) t.join();
    }
  } else if (s == "std_detached") {
    std::latch used(2);
    for (int i = 0; i < 2; ++i)
      std::thread([i, &used] {
        unit("detached:i" + std::to_string(i), false);
        used.count_down();
        for (;;) std::this_thread::sleep_for(std::chrono::seconds(1));
      }).detach();
    used.wait();
  } else if (s == "exit_busy" || s == "exit_busy_nofin") {
    std::latch used(2);
    for (int i = 0; i < 2; ++i)
      std::thread([i, &used] {
        probe_api_begin(("busy:i" + std::to_string(i)).c_str());
        begin_thread(false);
        use();
        used.count_down();
        for (int k = 0; k < 1000; ++k) use(1);  // overlaps with the end of main and the process exit
        for (;;) std::this_thread::sleep_for(std::chrono::seconds(1));
      }).detach();
    used.wait();
  } else if (s == "async") {
    for (int b = 0; b < 2; ++b) {
      std::vector<std::future<void>> fs;
      for (int i = 0; i < 4; ++i)
        fs.push_back(std::async(std::launch::async, unit, "async:b" + std::to_string(b) + ":i" + std::to_string(i), false));
      for (auto& f : fs) f.get();
    }
  } else if (s == "pthread_exit") {
    pthread_t t[3];
    for (long i = 0; i < 3; ++i) pthread_create(&t[i], nullptr, pthread_body, reinterpret_cast<void*>(i));
    for (auto& x : t) pthread_join(x, nullptr);
  } else if (s == "exit_in_worker") {
    pthread_t t;
    pthread_create(&t, nullptr, exit_body, nullptr);
    pthread_join(t, nullptr);
  } else if (s == "tbb" || s == "par") {
    Observer* obs = protocol == Protocol::observer ? new Observer : nullptr;
    for (int c = 0; c < (s == "tbb" ? 3 : 2); ++c) {
      auto body = [c, &s](int i) {
        unit(s + ":c" + std::to_string(c) + ":i" + std::to_string(i), is_main() && main_initialized);
      };
      if (s == "tbb") {
        tbb::parallel_for(0, 32, body);
      } else {
        std::vector<int> v(32);
        std::iota(v.begin(), v.end(), 0);
        std::for_each(std::execution::par, v.begin(), v.end(), body);
      }
    }
    delete obs;
  } else if (s == "late_use" || s == "late_use_nofin") {
    static Late late;
    omp_regions("omp", {4, 2, 4}, main_initialized);
  } else {
    std::fprintf(stderr, "unknown scenario %s\n", s.c_str());
    return 2;
  }

  probe_api_begin("main");
  if (s != "exit_busy_nofin" && s != "late_use_nofin") {
    if (main_initialized) end_thread(false);
    if (traits & TRAIT_FINALIZE) api::finalize();
    if (traits & TRAIT_GLOBAL) api::global_fini();
  }
  if (wrong != 0) probe_event("check_fail", "results", nullptr, wrong);
#if defined(FORM_DLOPEN)
  api::unload();
#endif
  probe_event("main_end", "", nullptr, 0);
  return 0;
}
