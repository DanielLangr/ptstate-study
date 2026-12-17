// Observers of WIGXJPF for the grading of task R1.
//
// WIGXJPF and SU3lib are not changed. The grading programs are linked with -Wl,--wrap=SYMBOL for the
// functions below (see matrix.yaml), which makes every call of them, from SU3lib and from inside WIGXJPF
// (its interface with the hidden per-thread temp, wig_temp_init(), wig3jj(), ..., calls the functions with
// the explicit temp that are wrapped here), go through this file. The wrappers report to the probe of the
// study the events that tools/check.py judges with the criteria C1-C6, as the instrumented stand-in of
// WIGXJPF in E6 and T4 does (blib/b.cpp):
//
//   wigxjpf_fill_factors(n > 0)   "global_init" of "wig_table": the table of prime factorizations is
//                                 built. A call while the table exists rebuilds it in place (realloc),
//                                 which is a data race with every thread that computes at that moment;
//                                 the documentation of WIGXJPF asks for one call. It is reported as it
//                                 is, a second "global_init", which C2 rejects.
//   wigxjpf_fill_factors(0)       "global_fini" of "wig_table" if the table exists; otherwise nothing
//                                 (the call is harmless then)
//   wigxjpf_temp_alloc            "alloc" of "wig_temp" with the address of the temp. (wig_temp_init()
//                                 called twice by one thread overwrites the pointer to the first temp:
//                                 two "alloc", at most one "free".)
//   wigxjpf_temp_free(temp)       "free" of "wig_temp"; nothing for a null pointer (harmless). For a temp
//                                 that does not exist (released twice), "use_uninit", and the real
//                                 function, which would free the memory again, is not called.
//   calc_{3j,6j,9j}_{double,long_double}
//                                 "use" of "wig_temp" with the address of the temp, once per thread and
//                                 temp (not per call). If the temp is null or was released, or if no table
//                                 exists, "use_uninit" instead, and the real function is not called (it
//                                 would end the process with an error message, or read released memory);
//                                 the result is then a NaN.
//
// Nothing here has a destructor, so that calls from destructors at thread exit and at process exit are
// still observed.

#include <pthread.h>

#include <atomic>
#include <cstddef>
#include <limits>

#include "probe.h"

struct wigxjpf_temp;

extern "C" {
size_t __real_wigxjpf_fill_factors(int max_factorial);
wigxjpf_temp* __real_wigxjpf_temp_alloc(int max_iter);
void __real_wigxjpf_temp_free(wigxjpf_temp* temp);
void __real_calc_3j_double(double*, int, int, int, int, int, int, wigxjpf_temp*);
void __real_calc_6j_double(double*, int, int, int, int, int, int, wigxjpf_temp*);
void __real_calc_9j_double(double*, int, int, int, int, int, int, int, int, int, wigxjpf_temp*);
void __real_calc_3j_long_double(long double*, int, int, int, int, int, int, wigxjpf_temp*);
void __real_calc_6j_long_double(long double*, int, int, int, int, int, int, wigxjpf_temp*);
void __real_calc_9j_long_double(long double*, int, int, int, int, int, int, int, int, int, wigxjpf_temp*);
}

namespace {

const int kMaxTemps = 4096;

pthread_mutex_t mu = PTHREAD_MUTEX_INITIALIZER;
bool table = false;             // the table exists
struct Live {
  const wigxjpf_temp* temp;
  unsigned long serial;
} live[kMaxTemps];              // the temps that exist, each with the number of its allocation
int nlive = 0;
unsigned long serials = 0;
// Changes whenever a temp or the table is released; a thread checks its temp again after a change.
std::atomic<unsigned long> generation{1};

// The temps that this thread used and found valid (no destructor: plain data). A thread has more than
// one where a program also calls WIGXJPF itself, next to a library that keeps its own temps.
struct Seen {
  const wigxjpf_temp* temp;
  unsigned long serial;
  unsigned long generation;
};
const int kSeen = 4;
thread_local Seen seen[kSeen] = {};
thread_local int next_seen = 0;

// Whether a computation with this temp is valid now; reports "use" (once per thread and temp) or
// "use_uninit".
bool usable(const wigxjpf_temp* temp) {
  const unsigned long g = generation.load(std::memory_order_acquire);
  Seen* mine = nullptr;
  if (temp != nullptr)
    for (int i = 0; i < kSeen; ++i)
      if (seen[i].temp == temp) {
        if (seen[i].generation == g) return true;
        mine = &seen[i];
        break;
      }
  bool ok = false;
  unsigned long serial = 0, now = 0;
  pthread_mutex_lock(&mu);
  now = generation.load(std::memory_order_relaxed);
  if (table && temp != nullptr)
    for (int i = 0; i < nlive; ++i)
      if (live[i].temp == temp) {
        ok = true;
        serial = live[i].serial;
        break;
      }
  pthread_mutex_unlock(&mu);
  if (!ok) {
    probe_event("use_uninit", "wig_temp", temp, 0);
    return false;
  }
  if (mine == nullptr || mine->serial != serial) probe_event("use", "wig_temp", temp, 0);
  if (mine == nullptr) {
    mine = &seen[next_seen];
    next_seen = (next_seen + 1) % kSeen;
  }
  *mine = {temp, serial, now};
  return true;
}

}  // namespace

extern "C" {

size_t __wrap_wigxjpf_fill_factors(int max_factorial) {
  if (max_factorial == 0) {
    pthread_mutex_lock(&mu);
    const bool was = table;
    table = false;
    generation.fetch_add(1, std::memory_order_release);
    pthread_mutex_unlock(&mu);
    if (was) probe_event("global_fini", "wig_table", nullptr, 0);
    return __real_wigxjpf_fill_factors(0);
  }
  probe_event("global_init", "wig_table", nullptr, max_factorial);
  const size_t r = __real_wigxjpf_fill_factors(max_factorial);
  pthread_mutex_lock(&mu);
  table = true;
  pthread_mutex_unlock(&mu);
  return r;
}

wigxjpf_temp* __wrap_wigxjpf_temp_alloc(int max_iter) {
  wigxjpf_temp* temp = __real_wigxjpf_temp_alloc(max_iter);
  pthread_mutex_lock(&mu);
  if (nlive < kMaxTemps) live[nlive++] = {temp, ++serials};
  pthread_mutex_unlock(&mu);
  probe_event("alloc", "wig_temp", temp, max_iter);
  return temp;
}

void __wrap_wigxjpf_temp_free(wigxjpf_temp* temp) {
  if (temp == nullptr) return;
  bool known = false;
  pthread_mutex_lock(&mu);
  for (int i = 0; i < nlive; ++i)
    if (live[i].temp == temp) {
      live[i] = live[--nlive];
      known = true;
      break;
    }
  generation.fetch_add(1, std::memory_order_release);
  pthread_mutex_unlock(&mu);
  if (!known) {
    // Released twice, or never allocated: the real function would free the memory again.
    probe_event("use_uninit", "wig_temp", temp, 1);
    return;
  }
  probe_event("free", "wig_temp", temp, 0);
  __real_wigxjpf_temp_free(temp);
}

#define WRAP3(NAME, TYPE)                                                                              \
  void __wrap_##NAME(TYPE* result, int a, int b, int c, int d, int e, int f, wigxjpf_temp* temp) {       \
    if (usable(temp))                                                                                    \
      __real_##NAME(result, a, b, c, d, e, f, temp);                                                     \
    else                                                                                                 \
      *result = std::numeric_limits<TYPE>::quiet_NaN();                                                  \
  }
#define WRAP9(NAME, TYPE)                                                                              \
  void __wrap_##NAME(TYPE* result, int a, int b, int c, int d, int e, int f, int g, int h, int i,        \
                     wigxjpf_temp* temp) {                                                               \
    if (usable(temp))                                                                                    \
      __real_##NAME(result, a, b, c, d, e, f, g, h, i, temp);                                            \
    else                                                                                                 \
      *result = std::numeric_limits<TYPE>::quiet_NaN();                                                  \
  }

WRAP3(calc_3j_double, double)
WRAP3(calc_6j_double, double)
WRAP9(calc_9j_double, double)
WRAP3(calc_3j_long_double, long double)
WRAP3(calc_6j_long_double, long double)
WRAP9(calc_9j_long_double, long double)

}  // extern "C"
