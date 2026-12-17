// E8: per-thread execution state (RQ7).
//
// (a) Inheritance: the main thread sets the rounding mode, the flush-to-zero and denormals-are-zero
//     flags (MXCSR), the signal mask, the locale (uselocale), the thread name, and the CPU affinity;
//     every API-level thread reports what it sees (x_round_set, x_ftz_set, x_sigmask_set, x_locale_set,
//     x_name_set, x_affinity_set: 1 if it sees the main thread's setting; object "main" or "worker").
//     The settings are made once before the threads of the API exist ("before") and once after they
//     exist and have run ("after"), and the threads report in a later region or call.
// (b) Registration: a synthetic runtime (as userspace RCU) in which threads register on their first
//     use; synchronize() waits until every registered thread has passed a quiescent state. A thread
//     registers lazily and unregisters through a thread_local owner at thread exit ("lazy"), or the
//     program registers and unregisters it explicitly at API-thread boundaries ("explicit"). The main
//     thread calls synchronize() after the parallel work; if it does not finish within 2 seconds, the
//     run records x_sync_timeout and check_fail.
//
// Arguments: SCENARIO API WHEN    (SCENARIO: inherit or register_lazy or register_explicit;
//                                  API: omp, std_thread, tbb; WHEN: before, after; ignored for register)
#include <fenv.h>
#include <locale.h>
#include <omp.h>
#include <pthread.h>
#include <sched.h>
#include <signal.h>
#include <unistd.h>
#include <xmmintrin.h>

#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <mutex>
#include <set>
#include <string>
#include <thread>
#include <vector>

#include <oneapi/tbb/parallel_for.h>

#include "probe.h"

namespace {

locale_t custom_locale;

void set_state() {
  fesetround(FE_UPWARD);
  _mm_setcsr(_mm_getcsr() | 0x8040);  // FTZ and DAZ
  sigset_t set;
  sigemptyset(&set);
  sigaddset(&set, SIGUSR1);
  pthread_sigmask(SIG_BLOCK, &set, nullptr);
  custom_locale = newlocale(LC_NUMERIC_MASK, "C.UTF-8", (locale_t)0);
  if (custom_locale != (locale_t)0) uselocale(custom_locale);
  pthread_setname_np(pthread_self(), "pts-main");
  cpu_set_t cpus;
  CPU_ZERO(&cpus);
  CPU_SET(0, &cpus);
  CPU_SET(1, &cpus);
  sched_setaffinity(0, sizeof cpus, &cpus);
  probe_event("x_settings_made", "", nullptr, 1);
}

// Reports as object "main" from the main thread and as "worker" from any other thread.
void report() {
  const char* who = gettid() == getpid() ? "main" : "worker";
  probe_event("x_round_set", who, nullptr, fegetround() == FE_UPWARD);
  probe_event("x_ftz_set", who, nullptr, (_mm_getcsr() & 0x8040) == 0x8040);
  sigset_t cur;
  pthread_sigmask(SIG_BLOCK, nullptr, &cur);
  probe_event("x_sigmask_set", who, nullptr, sigismember(&cur, SIGUSR1) == 1);
  probe_event("x_locale_set", who, nullptr, custom_locale != (locale_t)0 && uselocale((locale_t)0) == custom_locale);
  char name[32] = "";
  pthread_getname_np(pthread_self(), name, sizeof name);
  probe_event("x_name_set", who, nullptr, std::strcmp(name, "pts-main") == 0);
  cpu_set_t cpus;
  sched_getaffinity(0, sizeof cpus, &cpus);
  probe_event("x_affinity_set", who, nullptr, CPU_COUNT(&cpus) == 2 && CPU_ISSET(0, &cpus) && CPU_ISSET(1, &cpus));
  probe_event("x_reports", who, nullptr, 1);
}

// ---- Registration runtime ----------------------------------------------------------------------------

struct Reader {
  std::atomic<long> quiescent{0};
};
std::mutex reg_mutex;
std::set<Reader*> readers;

Reader* reg_register() {
  auto* r = new Reader;
  std::lock_guard<std::mutex> lock(reg_mutex);
  readers.insert(r);
  probe_event("alloc", "reader", r, 0);
  return r;
}
void reg_unregister(Reader* r) {
  std::lock_guard<std::mutex> lock(reg_mutex);
  readers.erase(r);
  probe_event("free", "reader", r, 0);
  delete r;
}
std::atomic<long> epoch{0};

// Waits until every registered reader has reported a quiescent state after the call.
bool reg_synchronize(std::chrono::milliseconds limit) {
  const long target = ++epoch;
  const auto end = std::chrono::steady_clock::now() + limit;
  for (;;) {
    {
      std::lock_guard<std::mutex> lock(reg_mutex);
      bool all = true;
      for (Reader* r : readers) all = all && r->quiescent.load() >= target;
      if (all) return true;
    }
    if (std::chrono::steady_clock::now() > end) return false;
    std::this_thread::sleep_for(std::chrono::milliseconds(1));
  }
}

struct Owner {
  Reader* r = nullptr;
  ~Owner() {
    if (r != nullptr) reg_unregister(r);
  }
};
thread_local Owner owner;
bool lazy = true;

void reader_work(const std::string& label) {
  probe_api_begin(label.c_str());
  Reader* r;
  if (lazy) {
    if (owner.r == nullptr) owner.r = reg_register();
    r = owner.r;
  } else {
    r = reg_register();
  }
  probe_event("use", "reader", r, 0);
  r->quiescent = epoch.load();  // a read-side critical section ends: quiescent state
  if (!lazy) reg_unregister(r);
  probe_api_end();
}

template <class F>
void run_api(const std::string& api, const std::string& prefix, F f) {
  if (api == "omp") {
#pragma omp parallel num_threads(4)
    f(prefix + ":t" + std::to_string(omp_get_thread_num()));
  } else if (api == "std_thread") {
    std::vector<std::thread> ts;
    for (int i = 0; i < 4; ++i) ts.emplace_back(f, prefix + ":i" + std::to_string(i));
    for (auto& t : ts) t.join();
  } else {
    tbb::parallel_for(0, 16, [&](int i) {
      f(prefix + ":i" + std::to_string(i));
      std::this_thread::sleep_for(std::chrono::milliseconds(1));
    });
  }
  probe_api_begin("main");
}

}  // namespace

int main(int argc, char** argv) {
  const std::string s = argc > 1 ? argv[1] : "inherit";
  const std::string api = argc > 2 ? argv[2] : "omp";
  const std::string when = argc > 3 ? argv[3] : "before";
  probe_api_begin("main");
  // Some compilers enable FTZ/DAZ at program start (icpx at -O2); recorded to tell this from inheritance.
  probe_event("x_ftz_at_start", "", nullptr, (_mm_getcsr() & 0x8040) == 0x8040);
  if (s == "inherit") {
    if (when == "before") set_state();
    run_api(api, api + ":warmup", [](const std::string& l) {
      probe_api_begin(l.c_str());
      probe_api_end();
    });
    if (when == "after") set_state();
    run_api(api, api + ":report", [](const std::string& l) {
      probe_api_begin(l.c_str());
      report();
      probe_api_end();
    });
  } else if (s == "register_lazy" || s == "register_explicit") {
    lazy = s == "register_lazy";
    run_api(api, api + ":r1", reader_work);
    run_api(api, api + ":r2", reader_work);
    const bool ok = reg_synchronize(std::chrono::milliseconds(2000));
    probe_event("x_sync_timeout", "", nullptr, !ok);
    if (!ok) probe_event("check_fail", "synchronize", nullptr, 0);
  } else {
    std::fprintf(stderr, "unknown scenario %s\n", s.c_str());
    return 2;
  }
  probe_event("main_end", "", nullptr, 0);
  return 0;
}
