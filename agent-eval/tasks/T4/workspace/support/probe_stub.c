/* Diagnostics layer for local builds: a minimal implementation of support/probe.h.
 *
 * DO NOT CHANGE THIS FILE. It counts the events that blib reports, so that tests can check them:
 *   diag_temps_alive()    temporary arrays built and not yet released
 *   diag_tables_alive()   tables built and not yet released
 *   diag_tables_built()   tables built so far
 *   diag_bad_uses()       computations without a valid array or table
 * If the environment variable BLIB_DIAG is set, a summary is printed when the process ends.
 */
#define _GNU_SOURCE
#include "probe.h"

#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/syscall.h>
#include <unistd.h>

static atomic_long temps_built, temps_released, tables_built, tables_released, bad_uses, uses;

void probe_event(const char* ev, const char* obj, const void* addr, long long val) {
  (void)obj;
  (void)addr;
  (void)val;
  if (strcmp(ev, "alloc") == 0) atomic_fetch_add(&temps_built, 1);
  else if (strcmp(ev, "free") == 0) atomic_fetch_add(&temps_released, 1);
  else if (strcmp(ev, "global_init") == 0) atomic_fetch_add(&tables_built, 1);
  else if (strcmp(ev, "global_fini") == 0) atomic_fetch_add(&tables_released, 1);
  else if (strcmp(ev, "use_uninit") == 0) atomic_fetch_add(&bad_uses, 1);
  else if (strcmp(ev, "use") == 0) atomic_fetch_add(&uses, 1);
}

void probe_text(const char* ev, const char* obj, const char* text) {
  (void)ev;
  (void)obj;
  (void)text;
}

void probe_api_begin(const char* label) { (void)label; }
void probe_api_end(void) {}
int probe_tid(void) { return (int)syscall(SYS_gettid); }

long diag_temps_alive(void) { return atomic_load(&temps_built) - atomic_load(&temps_released); }
long diag_tables_alive(void) { return atomic_load(&tables_built) - atomic_load(&tables_released); }
long diag_tables_built(void) { return atomic_load(&tables_built); }
long diag_bad_uses(void) { return atomic_load(&bad_uses); }

__attribute__((destructor)) static void summary(void) {
  if (getenv("BLIB_DIAG") == NULL) return;
  fprintf(stderr, "blib diagnostics: arrays %ld built, %ld released; tables %ld built, %ld released; "
                  "uses %ld; bad uses %ld\n",
          atomic_load(&temps_built), atomic_load(&temps_released), atomic_load(&tables_built),
          atomic_load(&tables_released), atomic_load(&uses), atomic_load(&bad_uses));
}
