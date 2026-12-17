// alib: a library built on blib (blib/b.h). Interface and rules: alib/a.h.
//
// a_init_thread() and a_finalize_thread() wrap the global and the per-thread functions of blib. The
// global ones run in "omp single" constructs, so that one thread of the team that calls them builds and
// releases the table.
#include "a.h"

#include "../blib/b.h"

extern "C" {

void a_init_thread() {
#pragma omp single
  b_table_init();
  b_thread_init();
}

void a_finalize_thread() {
  b_thread_free();
#pragma omp single
  b_table_free();
}

long a_compute(long x) { return b_compute(x); }

void a_finalize() {}

}
