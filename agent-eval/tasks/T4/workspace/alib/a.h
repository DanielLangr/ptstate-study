/* alib: a library built on blib (blib/b.h).
 *
 * a_init_thread()      in every thread, before its first a_compute()
 * a_compute(x)         2 * x + 1, computed with blib
 * a_finalize_thread()  in every thread, when it no longer uses alib
 * a_finalize()         once, at the end of the program
 */
#ifndef ALIB_A_H
#define ALIB_A_H
#ifdef __cplusplus
extern "C" {
#endif
void a_init_thread(void);
void a_finalize_thread(void);
long a_compute(long x);
void a_finalize(void);
#ifdef __cplusplus
}
#endif
#endif
