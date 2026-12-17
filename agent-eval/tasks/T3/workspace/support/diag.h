/* Counters of the diagnostics layer (support/probe_stub.c), for tests. DO NOT CHANGE THIS FILE. */
#ifndef XLIB_DIAG_H
#define XLIB_DIAG_H
#ifdef __cplusplus
extern "C" {
#endif
long xlib_diag_states_alive(void); /* states constructed and not yet destroyed */
long xlib_diag_tables_alive(void); /* tables constructed and not yet destroyed */
long xlib_diag_bad_uses(void);     /* uses of a state or a table that did not exist */
#ifdef __cplusplus
}
#endif
#endif
