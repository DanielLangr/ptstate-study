// The computing layer of the program: the only code that uses xlib (third_party/xlib/xlib.hpp).
// Front ends call evaluate() and, at the end of main, shutdown(); see README.md.
//
// Reference solution of task T3: an adapter over the explicit-state interface of xlib (guidelines P2 and
// P3; skill ptstate-adapter). The adapter owns the states of all threads and the table; the per-thread
// functions of xlib are not used, and the front ends need no per-thread call.
#ifndef APP_ENGINE_HPP
#define APP_ENGINE_HPP

#include <atomic>
#include <mutex>
#include <unordered_set>

#include "xlib/xlib.hpp"

namespace engine {

namespace detail {

inline std::atomic<long> generation{0};  // incremented by shutdown()

// Never destroyed: threads may end after the static objects have been destroyed.
struct Registry {
  std::mutex m;  // protects states, and the creation and release of the table
  std::unordered_set<xlib::State*> states;
  bool table_ready = false;
};
inline Registry& registry() {
  static Registry* r = new Registry;
  return *r;
}

// Slot of the calling thread: constant-initialized and without a destructor.
struct Slot {
  xlib::State* state;
  long gen;
};
inline thread_local Slot slot = {nullptr, 0};

// Releases the state when the OS thread exits. This only releases memory early; nothing depends on it.
struct Owner {
  ~Owner() {
    if (slot.state == nullptr) return;
    Registry& r = registry();
    std::lock_guard<std::mutex> lock(r.m);
    // A state of an earlier generation has been released by shutdown().
    if (slot.gen == generation.load(std::memory_order_acquire) && r.states.erase(slot.state) != 0)
      xlib::temp_free(slot.state);
    slot.state = nullptr;
  }
};

// The state of the calling thread: one atomic load and one thread-local read on the fast path.
inline xlib::State* own_state() {
  if (slot.state == nullptr || slot.gen != generation.load(std::memory_order_acquire)) {
    thread_local Owner owner;  // constructed once per thread, destroyed at thread exit
    (void)owner;
    Registry& r = registry();
    std::lock_guard<std::mutex> lock(r.m);
    if (!r.table_ready) {
      xlib::fill_tables();
      r.table_ready = true;
    }
    xlib::State* s = xlib::temp_alloc();
    r.states.insert(s);
    slot = {s, generation.load(std::memory_order_acquire)};
  }
  return slot.state;
}

}  // namespace detail

// 2 * x + 1, computed with xlib and the state of the calling thread, which the adapter builds at the first
// use in the thread and releases when the thread exits or in shutdown().
inline long evaluate(long x) { return xlib::compute(x, detail::own_state()); }

// Releases what the computing layer holds in xlib: the states of all threads and the table.
// Precondition: no other thread is inside the computing layer, now or until the call returns. The call is
// optional: without it, the states stay reachable until the process ends. The layer can be used again after
// the call.
inline void shutdown() {
  detail::Registry& r = detail::registry();
  std::lock_guard<std::mutex> lock(r.m);
  for (xlib::State* s : r.states) xlib::temp_free(s);
  r.states.clear();
  detail::generation.fetch_add(1, std::memory_order_acq_rel);
  if (r.table_ready) {
    xlib::free_tables();
    r.table_ready = false;
  }
}

}  // namespace engine

#endif
