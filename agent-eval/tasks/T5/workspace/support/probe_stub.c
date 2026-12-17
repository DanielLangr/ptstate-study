/* Diagnostics layer for local builds: a minimal implementation of support/probe.h.
 *
 * DO NOT CHANGE THIS FILE. It counts the events that the records of include/memo/record.hpp report, so
 * that tests can check them:
 *   memo_diag_records_alive()   records constructed and not yet destroyed
 *   memo_diag_bad_uses()        uses of a record that had not been constructed
 * If the environment variable MEMO_DIAG is set, a summary is printed when the process ends.
 */
#define _GNU_SOURCE
#include "probe.h"

#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/syscall.h>
#include <unistd.h>

static atomic_long constructed, destroyed, bad_uses, uses;

void probe_event(const char* ev, const char* obj, const void* addr, long long val) {
  (void)obj;
  (void)addr;
  (void)val;
  if (strcmp(ev, "alloc") == 0) atomic_fetch_add(&constructed, 1);
  else if (strcmp(ev, "free") == 0) atomic_fetch_add(&destroyed, 1);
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

long memo_diag_records_alive(void) { return atomic_load(&constructed) - atomic_load(&destroyed); }
long memo_diag_bad_uses(void) { return atomic_load(&bad_uses); }

__attribute__((destructor)) static void summary(void) {
  if (getenv("MEMO_DIAG") == NULL) return;
  fprintf(stderr, "memo diagnostics: records %ld constructed, %ld destroyed; uses %ld; bad uses %ld\n",
          atomic_load(&constructed), atomic_load(&destroyed), atomic_load(&uses), atomic_load(&bad_uses));
}
