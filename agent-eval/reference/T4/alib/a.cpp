// alib: a library built on blib (blib/b.h). Interface and rules: alib/a.h.
//
// Reference solution of task T4: alib owns the per-thread state of blib through its explicit-state
// interface (guidelines P2, L6, L10; skill ptstate-adapter): a registry, a per-thread slot without a
// destructor, an owner that releases the array at thread exit, and a generation counter. The exported
// per-thread functions do nothing, and a_finalize() releases everything.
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
