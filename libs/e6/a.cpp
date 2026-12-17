// E6, library A (middle level, as SU3lib), built on library B (libs/e6/b.cpp). Variants:
//   PTS_A_SINGLE   a_init_thread/a_finalize_thread wrap B's global and per-thread functions; the global
//                  ones run in orphaned "omp single" constructs (as SU3lib), so they work only when all
//                  threads of one OpenMP team call them. A also has a threadprivate cache pointer.
//   PTS_A_ADAPTER  A owns B's per-thread state through B's explicit-state API (registry + thread_local
//                  owner + generation, as the adapter in the guidelines); a_init_thread and
//                  a_finalize_thread do nothing, and a_finalize releases everything at the end.
#include <atomic>
#include <mutex>
#include <unordered_set>

#include "probe.h"

extern "C" {
void b_table_init();
void b_table_free();
void b_thread_init();
void b_thread_free();
void* b_temp_alloc();
void b_temp_free(void*);
long b_compute(long);
long b_compute_with(long, void*);
}

#if defined(PTS_A_SINGLE)
namespace {
long* cache = nullptr;
#pragma omp threadprivate(cache)
}  // namespace

extern "C" {
void a_init_thread() {
#pragma omp single
  b_table_init();
  b_thread_init();
}
void a_finalize_thread() {
  b_thread_free();
#pragma omp single
  b_table_free();
}
long a_compute(long x) {
  if (cache == nullptr) {
    cache = new long[16]();
    probe_event("alloc", "a_cache", cache, 0);  // never released, as an optional cache in SU3lib
  }
  return b_compute(x);
}
void a_finalize() {}
}

#elif defined(PTS_A_ADAPTER)
namespace {
struct Registry {
  std::mutex m;
  std::unordered_set<void*> temps;
};
Registry& registry() {
  static Registry* r = new Registry;
  return *r;
}
std::atomic<long> generation{0};
std::mutex table_mutex;
bool table_ready = false;
// Slot of the calling thread (trivially destructible, usable during the whole life of the thread) and
// the owner that releases the array at thread exit unless a_finalize() has done so.
struct Slot {
  void* temp;
  long gen;
};
thread_local Slot slot = {nullptr, 0};
struct Owner {
  ~Owner() {
    Slot& s = slot;
    if (s.temp == nullptr) return;
    Registry& r = registry();
    std::lock_guard<std::mutex> lock(r.m);
    // An array of an earlier generation was released by a_finalize(); its address may by now belong
    // to a newer array of another thread.
    if (s.gen == generation.load() && r.temps.erase(s.temp) != 0) b_temp_free(s.temp);
    s.temp = nullptr;
  }
};
void* temp() {
  Slot& s = slot;
  if (s.temp == nullptr || s.gen != generation.load()) {
    thread_local Owner owner;
    {
      std::lock_guard<std::mutex> lock(table_mutex);
      if (!table_ready) {
        b_table_init();
        table_ready = true;
      }
    }
    // Registered and assigned to the slot under the lock of the registry, with the generation read there.
    void* n = b_temp_alloc();
    Registry& r = registry();
    std::lock_guard<std::mutex> lock(r.m);
    r.temps.insert(n);
    s.temp = n;
    s.gen = generation.load();
  }
  return s.temp;
}
}  // namespace

extern "C" {
void a_init_thread() {}
void a_finalize_thread() {}
long a_compute(long x) { return b_compute_with(x, temp()); }
void a_finalize() {
  probe_event("finalize", "a", nullptr, 0);
  Registry& r = registry();
  {
    std::lock_guard<std::mutex> lock(r.m);
    for (void* t : r.temps) b_temp_free(t);
    r.temps.clear();
    ++generation;
  }
  std::lock_guard<std::mutex> lock(table_mutex);
  if (table_ready) {
    b_table_free();
    table_ready = false;
  }
}
}
#else
#error "define PTS_A_SINGLE or PTS_A_ADAPTER"
#endif
