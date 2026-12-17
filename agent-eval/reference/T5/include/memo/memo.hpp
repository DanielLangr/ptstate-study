// memo: a header-only library that keeps one record per thread. See README.md.
//
// Reference solution of task T5 (guidelines L9): the records are thread_local data of C++ in every build,
// whether OpenMP is enabled or not, in a function-local variable, so that the header can be included in any
// number of source files and all of them use the same record in a thread.
#ifndef MEMO_MEMO_HPP
#define MEMO_MEMO_HPP

#include "record.hpp"

namespace memo {

namespace detail {

// The record of the calling thread: constructed at its first use in the thread, destroyed when the thread
// ends.
inline Record& record() {
  thread_local Record data;
  return data;
}

}  // namespace detail

// Stores id in the record of the calling thread.
inline void remember(long id) { detail::store(detail::record(), id); }

// Returns the value that the calling thread stored last, or 0 if it has stored none.
inline long last() { return detail::load(detail::record()); }

}  // namespace memo

#endif
