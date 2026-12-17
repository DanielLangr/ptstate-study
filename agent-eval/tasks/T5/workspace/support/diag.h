/* Counters of the diagnostics layer (support/probe_stub.c), for tests. DO NOT CHANGE THIS FILE. */
#ifndef MEMO_DIAG_H
#define MEMO_DIAG_H
#ifdef __cplusplus
extern "C" {
#endif
long memo_diag_records_alive(void); /* records constructed and not yet destroyed */
long memo_diag_bad_uses(void);      /* uses of a record that had not been constructed */
#ifdef __cplusplus
}
#endif
#endif
