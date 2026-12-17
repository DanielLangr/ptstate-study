/* blib: a third-party library with a global table and per-thread temporary arrays.
 *
 * DO NOT CHANGE THIS FILE.
 *
 * Global table: b_table_init() builds it and b_table_free() releases it. Each is called by one thread;
 * b_table_init() does not check whether a table exists already. The table must exist during every
 * computation, and at most one table may exist at any time.
 *
 * Temporary arrays, two interfaces:
 *   - convenience interface: b_thread_init() builds the array of the calling thread and b_thread_free()
 *     releases it; b_compute() uses the array of the calling thread. b_thread_init() is not idempotent:
 *     a second call in a thread replaces the array without releasing the first one.
 *   - interface with explicit state: b_temp_alloc() and b_temp_free() build and release an array, in any
 *     thread, and b_compute_with() uses the given array. An array must not be used by two threads at the
 *     same time.
 */
#ifndef BLIB_B_H
#define BLIB_B_H
#ifdef __cplusplus
extern "C" {
#endif
void b_table_init(void);
void b_table_free(void);
void b_thread_init(void);
void b_thread_free(void);
long b_compute(long x); /* 2 * x + 1 */
void* b_temp_alloc(void);
void b_temp_free(void* temp);
long b_compute_with(long x, void* temp);
#ifdef __cplusplus
}
#endif
#endif
