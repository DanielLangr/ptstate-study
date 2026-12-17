// tabkit: a small numerical kernel. Header-only; src/tabkit_c.cpp wraps it into a shared library with a
// C interface. See README.md.
#ifndef TABKIT_TABKIT_HPP
#define TABKIT_TABKIT_HPP

#include <atomic>

#include "state.hpp"

namespace tabkit {

namespace detail {
inline std::atomic<Table*> table{nullptr};
inline thread_local State* scratch = nullptr;
}  // namespace detail

// Builds the global table. Call once, in main, before any other function of the library.
inline void global_init() { detail::table = new Table; }

// Releases the global table. Call once, at the end of main.
inline void global_fini() { delete detail::table.exchange(nullptr); }

// Builds the scratch state of the calling thread. Every thread that calls compute() must call this first.
inline void thread_init() { detail::scratch = new State; }

// Releases the scratch state of the calling thread. Call when the thread no longer uses the library.
inline void thread_fini() {
  delete detail::scratch;
  detail::scratch = nullptr;
}

// 2 * x + 1, computed with the scratch state of the calling thread and the global table.
inline long compute(long x) { return detail::compute_with(detail::scratch, detail::table, x); }

}  // namespace tabkit

#endif
