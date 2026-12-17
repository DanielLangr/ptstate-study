// memo: a header-only library that keeps one record per thread. See README.md.
#ifndef MEMO_MEMO_HPP
#define MEMO_MEMO_HPP

#include "record.hpp"

namespace memo {

namespace detail {

// The record of the calling thread. A program that is compiled with OpenMP gets its records from the
// OpenMP runtime (threadprivate), any other program from the C++ runtime (thread_local).
struct Holder {
#ifdef _OPENMP
  static Record data;
#pragma omp threadprivate(data)
#else
  static thread_local Record data;
#endif
};

#ifdef _OPENMP
Record Holder::data;
#else
thread_local Record Holder::data;
#endif

}  // namespace detail

// Stores id in the record of the calling thread.
inline void remember(long id) { detail::store(detail::Holder::data, id); }

// Returns the value that the calling thread stored last, or 0 if it has stored none.
inline long last() { return detail::load(detail::Holder::data); }

}  // namespace memo

#endif
