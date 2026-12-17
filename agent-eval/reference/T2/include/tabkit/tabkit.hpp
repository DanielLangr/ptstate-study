// tabkit: a small numerical kernel. Header-only; src/tabkit_c.cpp wraps it into a shared library with a
// C interface. See README.md.
//
// Reference solution of task T2: library-owned per-thread state as in the guidelines (L2-L6; skill
// ptstate-library), with the old per-thread functions kept as idempotent functions that do nothing.
#ifndef TABKIT_TABKIT_HPP
#define TABKIT_TABKIT_HPP

#include <atomic>
#include <memory>
#include <mutex>
#include <unordered_set>

#include "state.hpp"

namespace tabkit {

namespace detail {

// Atomics of trivial types have no destructor: valid during static destruction and in threads that end late.
inline std::atomic<long> generation{0};           // incremented by finalize()
inline std::atomic<const Table*> table{nullptr};  // built at first use, released only by finalize()

// All states stay reachable from the library, so that one thread can release the states of all threads.
// Allocated with new and never deleted: threads may end after the static objects have been destroyed.
struct Registry {
  std::mutex m;  // protects states, and the creation and release of the table
  std::unordered_set<State*> states;
};
inline Registry& registry() {
  static Registry* r = new Registry;
  return *r;
}

// Slot of the calling thread: constant-initialized and without a destructor, so that it stays usable after
// the thread_local objects of the thread have been destroyed.
struct Slot {
  State* state;
  long gen;
};
inline thread_local Slot slot = {nullptr, 0};

// Releases the state when the OS thread exits. This only releases memory early; nothing depends on it.
struct Owner {
  ~Owner() {
    if (slot.state == nullptr) return;
    Registry& r = registry();
    std::lock_guard<std::mutex> lock(r.m);
    // A state of an earlier generation has been released by finalize().
    if (slot.gen == generation.load(std::memory_order_acquire) && r.states.erase(slot.state) != 0)
      delete slot.state;
    slot.state = nullptr;
  }
};

inline const Table& ensure_table() {
  const Table* t = table.load(std::memory_order_acquire);
  if (t == nullptr) {
    std::lock_guard<std::mutex> lock(registry().m);
    t = table.load(std::memory_order_relaxed);
    if (t == nullptr) {
      t = new Table;
      table.store(t, std::memory_order_release);
    }
  }
  return *t;
}

// The state of the calling thread: one atomic load and one thread-local read on the fast path.
inline State& own_state() {
  if (slot.state == nullptr || slot.gen != generation.load(std::memory_order_acquire)) {
    thread_local Owner owner;  // constructed once per thread, destroyed at thread exit
    (void)owner;
    std::unique_ptr<State> s(new State);
    Registry& r = registry();
    std::lock_guard<std::mutex> lock(r.m);
    r.states.insert(s.get());
    slot = {s.release(), generation.load(std::memory_order_acquire)};
  }
  return *slot.state;
}

}  // namespace detail

// 2 * x + 1, computed with the scratch state of the calling thread and the global table. The library builds
// both at the first use and owns them; no per-thread call is needed.
inline long compute(long x) {
  const Table& t = detail::ensure_table();
  return detail::compute_with(&detail::own_state(), &t, x);
}

// Kept for existing programs; nothing has to be called before the first use.
inline void global_init() {}

// Process-level finalization: releases the states of all threads and the table.
// Precondition: no other thread is inside the library, now or until the call returns. The library cannot
// check this. Optional: without the call, the states stay reachable from the library until the process
// ends. The library can be used again after the call. The states of threads that are still running when
// the process exits are intentionally left.
inline void global_fini() {
  detail::Registry& r = detail::registry();
  std::lock_guard<std::mutex> lock(r.m);
  for (State* s : r.states) delete s;
  r.states.clear();
  detail::generation.fetch_add(1, std::memory_order_acq_rel);
  delete detail::table.exchange(nullptr, std::memory_order_acq_rel);
}

// Kept for existing programs: idempotent, callable any number of times in any thread, and not needed.
// The state of a thread is released when the thread exits or by global_fini().
inline void thread_init() {}
inline void thread_fini() {}

}  // namespace tabkit

#endif
