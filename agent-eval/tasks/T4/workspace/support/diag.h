/* Counters of the diagnostics layer (support/probe_stub.c), for tests. DO NOT CHANGE THIS FILE. */
#ifndef DIAG_H
#define DIAG_H
#ifdef __cplusplus
extern "C" {
#endif
long diag_temps_alive(void);  /* temporary arrays of blib built and not yet released */
long diag_tables_alive(void); /* tables of blib built and not yet released */
long diag_tables_built(void); /* tables of blib built so far */
long diag_bad_uses(void);     /* computations without a valid array or table */
#ifdef __cplusplus
}
#endif
#endif
