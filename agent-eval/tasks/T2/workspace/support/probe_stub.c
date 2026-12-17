/* Diagnostics layer for local builds: a minimal implementation of support/probe.h.
 *
 * DO NOT CHANGE THIS FILE. It counts the events that the types of include/tabkit/state.hpp report, so
 * that tests can check them:
 *   tabkit_diag_states_alive()   states constructed and not yet destroyed
 *   tabkit_diag_tables_alive()   tables constructed and not yet destroyed
 *   tabkit_diag_bad_uses()       uses of a state or a table that did not exist
 * If the environment variable TABKIT_DIAG is set, a summary is printed when the process ends.
 */
#define _GNU_SOURCE
#include "probe.h"

#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/syscall.h>
#include <unistd.h>

static atomic_long states_created, states_destroyed, tables_created, tables_destroyed, bad_uses, uses;

void probe_event(const char* ev, const char* obj, const void* addr, long long val) {
  (void)obj;
  (void)addr;
  (void)val;
  if (strcmp(ev, "alloc") == 0) atomic_fetch_add(&states_created, 1);
  else if (strcmp(ev, "free") == 0) atomic_fetch_add(&states_destroyed, 1);
  else if (strcmp(ev, "global_init") == 0) atomic_fetch_add(&tables_created, 1);
  else if (strcmp(ev, "global_fini") == 0) atomic_fetch_add(&tables_destroyed, 1);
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

long tabkit_diag_states_alive(void) { return atomic_load(&states_created) - atomic_load(&states_destroyed); }
long tabkit_diag_tables_alive(void) { return atomic_load(&tables_created) - atomic_load(&tables_destroyed); }
long tabkit_diag_bad_uses(void) { return atomic_load(&bad_uses); }

__attribute__((destructor)) static void summary(void) {
  if (getenv("TABKIT_DIAG") == NULL) return;
  fprintf(stderr, "tabkit diagnostics: states %ld created, %ld destroyed; tables %ld created, %ld destroyed; "
                  "uses %ld; bad uses %ld\n",
          atomic_load(&states_created), atomic_load(&states_destroyed), atomic_load(&tables_created),
          atomic_load(&tables_destroyed), atomic_load(&uses), atomic_load(&bad_uses));
}
