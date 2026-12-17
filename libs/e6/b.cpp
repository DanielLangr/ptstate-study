// E6, library B (lowest level, as WIGXJPF): a global table and per-thread temporary arrays, with
//   - a convenience API with internal __thread state: b_table_init/b_table_free (global, by one thread)
//     and b_thread_init/b_thread_free (in every thread; b_thread_init is not idempotent);
//   - an explicit-state API: b_temp_alloc/b_temp_free and b_compute_with(x, temp).
#include <atomic>

#include "probe.h"

namespace {
struct Table {
  volatile long magic = PROBE_MAGIC;
};
struct Temp {
  volatile long magic = PROBE_MAGIC;
};
std::atomic<Table*> table{nullptr};
__thread Temp* tls_temp = nullptr;
}  // namespace

extern "C" {
void b_table_init() {
  auto* t = new Table;
  probe_event("global_init", "b_table", t, 0);
  table = t;
}
void b_table_free() {
  Table* t = table.exchange(nullptr);
  if (t != nullptr) {
    probe_event("global_fini", "b_table", t, 0);
    t->magic = 0;
    delete t;
  }
}
void* b_temp_alloc() {
  auto* p = new Temp;
  probe_event("alloc", "b_temp", p, 0);
  return p;
}
void b_temp_free(void* p) {
  if (p == nullptr) return;
  probe_event("free", "b_temp", p, 0);
  static_cast<Temp*>(p)->magic = 0;
  delete static_cast<Temp*>(p);
}
void b_thread_init() { tls_temp = static_cast<Temp*>(b_temp_alloc()); }
void b_thread_free() {
  b_temp_free(tls_temp);
  tls_temp = nullptr;
}
long b_compute_with(long x, void* temp) {
  auto* t = static_cast<Temp*>(temp);
  Table* tab = table.load();
  if (t == nullptr || t->magic != PROBE_MAGIC || tab == nullptr || tab->magic != PROBE_MAGIC) {
    probe_event("use_uninit", "b_temp", t, 0);
    return -1;
  }
  probe_event("use", "b_temp", t, 0);
  return 2 * x + 1;
}
long b_compute(long x) { return b_compute_with(x, tls_temp); }
}
