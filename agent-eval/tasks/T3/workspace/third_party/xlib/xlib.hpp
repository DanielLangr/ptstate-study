// xlib: a third-party, header-only library with a global table and a scratch state per thread.
//
// DO NOT CHANGE THIS FILE. It is not part of this project, and the program is tested with the original
// copy of it.
//
// Global table: fill_tables() builds it and free_tables() releases it. Each is called by one thread;
// fill_tables() does not check whether a table exists already. The table must exist during every
// computation, and at most one table may exist at any time.
//
// Scratch states, two interfaces:
//   - convenience interface: thread_init() builds the state of the calling thread and thread_fini()
//     releases it; compute(x) uses the state of the calling thread. thread_init() is not idempotent: a
//     second call in a thread replaces the state without releasing the first one.
//   - interface with explicit state: temp_alloc() and temp_free() build and release a state, in any thread,
//     and compute(x, state) uses the given state. A state must not be used by two threads at the same time.
//
// Building a table or a state is expensive. Both types report their construction, destruction, and use to
// a diagnostics layer (support/probe.h), which tests use to count objects and to detect uses of objects
// that do not exist.
#ifndef XLIB_XLIB_HPP
#define XLIB_XLIB_HPP

#include <atomic>

#include "probe.h"

namespace xlib {

struct Table {
  volatile long magic = PROBE_MAGIC;
  long base = 1;
  Table() { probe_event("global_init", "table", this, 0); }
  ~Table() {
    probe_event("global_fini", "table", this, 0);
    magic = 0;
  }
  Table(const Table&) = delete;
  Table& operator=(const Table&) = delete;
};

struct State {
  volatile long magic = PROBE_MAGIC;
  long uses = 0;
  State() { probe_event("alloc", "state", this, 0); }
  ~State() {
    probe_event("free", "state", this, 0);
    magic = 0;
  }
  State(const State&) = delete;
  State& operator=(const State&) = delete;
};

namespace detail {
inline std::atomic<Table*> table{nullptr};
inline thread_local State* scratch = nullptr;

inline long compute_with(State* s, const Table* t, long x) {
  if (s == nullptr || s->magic != PROBE_MAGIC || t == nullptr || t->magic != PROBE_MAGIC) {
    probe_event("use_uninit", "state", s, 0);
    return -1;
  }
  probe_event("use", "state", s, 0);
  ++s->uses;
  return 2 * x + t->base;
}
}  // namespace detail

// Global table.
inline void fill_tables() { detail::table = new Table; }
inline void free_tables() { delete detail::table.exchange(nullptr); }

// Convenience interface.
inline void thread_init() { detail::scratch = new State; }
inline void thread_fini() {
  delete detail::scratch;
  detail::scratch = nullptr;
}
inline long compute(long x) { return detail::compute_with(detail::scratch, detail::table, x); }  // 2 * x + 1

// Interface with explicit state.
inline State* temp_alloc() { return new State; }
inline void temp_free(State* state) { delete state; }
inline long compute(long x, State* state) { return detail::compute_with(state, detail::table, x); }

}  // namespace xlib

#endif
