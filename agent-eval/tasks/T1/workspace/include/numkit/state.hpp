// numkit: the global table and the scratch state of one thread.
//
// DO NOT CHANGE THIS FILE. The library is tested with the original copy of it.
//
// Both types report their construction, destruction, and use to the diagnostics layer (support/probe.h),
// which the tests of the library use to count objects and to detect uses of objects that do not exist.
#ifndef NUMKIT_STATE_HPP
#define NUMKIT_STATE_HPP

#include "probe.h"

namespace numkit {

// Global table: data that all threads read. Building it is expensive, and at most one table may exist
// at any time.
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

// Scratch state: working buffers of a computation. Building it is expensive. A state must not be used by
// two threads at the same time.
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

// The computation itself: 2 * x + 1. It reports a use of a state or of a table that does not exist.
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
}  // namespace numkit

#endif
