// work: a header-only library with two kinds of work for parallel programs. See README.md.
//
// Reference solution of task T6 (guidelines L7): a task holds no reference into thread-local data across a
// task scheduling point, and the state of one API-level thread is not kept in thread-local storage.
#ifndef WORK_WORK_HPP
#define WORK_WORK_HPP

#include "kernel.hpp"

namespace work {

// ---- Items -------------------------------------------------------------------------------------------

// A cache with one entry per thread: the value of the key that the thread looked up last.
struct Cache {
  long key = -1;
  long value = 0;
};
inline thread_local Cache cache;

// Returns the value of a key, from the cache of the calling thread if the key is the one looked up last.
// The reference is valid only until the next task scheduling point: after it, the task may run in another
// thread (untied tasks), and the thread may have run other tasks that used the cache.
inline long& lookup(long key) {
  Cache& c = cache;
  if (c.key != key) {
    c.key = key;
    c.value = value_of(key);
  }
  return c.value;
}

// The work for item i. A program calls it in an OpenMP task, one task per item. It looks up the value of the
// item, lets four child tasks do the detail work, each with a lookup of its own, waits for them, and returns
// the value of the item.
inline long item(long i) {
  const long value = lookup(i);  // a copy: taken before the scheduling points below
  for (long j = 0; j < 4; ++j) {
#pragma omp task
    {
      lookup(10000 + i * 10 + j);
      busy(20);
    }
  }
#pragma omp taskwait
  return value;
}

// ---- Partial sums ------------------------------------------------------------------------------------

// The work of one thread of a parallel program: a thread of an OpenMP parallel region, a thread that the
// program created, or a task of oneTBB. It accumulates the values first, ..., first + count - 1 and returns
// the partial sum of this thread or task. The partial sum is a local variable: the runtime reuses its
// threads, so thread-local storage would still hold the sum of the previous region or task.
inline void accumulate(long& partial, long v) { partial += v; }

inline long unit(long first, long count) {
  long partial = 0;
  for (long k = 0; k < count; ++k) accumulate(partial, first + k);
  return partial;
}

}  // namespace work

#endif
