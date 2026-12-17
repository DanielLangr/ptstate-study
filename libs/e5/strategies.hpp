// E5: strategies for managing the per-thread state of a library, selected by PTS_STRAT_<name>, behind
// one interface (namespace lib):
//
//   traits()        bit mask of what the program must call (TRAIT_*); the program follows it
//   global_init()   global (process-level) initialization before any use        (TRAIT_GLOBAL)
//   global_fini()   global finalization at the end                              (TRAIT_GLOBAL)
//   thread_init()   per-thread initialization at the start of a thread         (TRAIT_THREAD_INIT)
//   thread_fini()   per-thread finalization at the end of a thread             (TRAIT_THREAD_FINI)
//   reset()         reset of per-thread state when a pool thread starts new work (TRAIT_RESET)
//   finalize()      one process-level finalization by one thread at the end     (TRAIT_FINALIZE)
//   compute(x)      uses the per-thread state and the global table; returns 2 * x + 1
//
// Per-thread state (State) records "alloc"/"free"; with PTS_EXT, its name is "state+ext" and releasing
// it merges its use counter into a global total (an external effect, recorded as "flush"). The global
// table records "global_init"/"global_fini". compute records "use" or, if the state or the table is
// missing, "use_uninit".
//
// Strategies:
//   explicit        explicit global and per-thread init/fini; per-thread init is not idempotent (a
//                   second call leaks the first state), as in WIGXJPF
//   explicit_idem   the same with an idempotent ("ensure") per-thread init
//   omp_single      per-thread init/fini that also initialize/finalize the global table in an orphaned
//                   "omp single" construct, as in SU3lib
//   lazy_ptr        state created at first use in a __thread pointer, never released
//   lazy_tl         state in a function-local thread_local object (released at thread exit)
//   lazy_pkey       state created at first use, released by a POSIX key destructor
//   owned           library-owned state: registry + thread_local owner + process-level finalize()
//   owned_gen       owned + a generation counter, so that the library can be used after finalize(),
//                   and with the pointer to the state in a per-thread slot without a destructor, so
//                   that it can be used after the owner has been destroyed
//   c_cleanup       state created at first use in a __thread pointer, released by an explicit
//                   per-thread cleanup function, as in libwignernj
//   tl_reset        thread_local state, explicit global "ensure" by the main thread, and an explicit
//                   reset for pool threads, as in wigcpp
//   adapter         a program-side adapter (as owned_gen) over a library with an explicit-state API
//                   (caller-owned state, as the lower-level API of WIGXJPF); see xlib below
//   tbb_ets         state in a tbb::enumerable_thread_specific owned by the library
#ifndef PTSTATE_E5_STRATEGIES_HPP
#define PTSTATE_E5_STRATEGIES_HPP

#include <atomic>
#include <mutex>
#include <unordered_set>

#include "probe.h"

#if defined(PTS_STRAT_lazy_pkey)
#include <pthread.h>
#elif defined(PTS_STRAT_tbb_ets)
#include <oneapi/tbb/enumerable_thread_specific.h>
#endif

enum : unsigned {
  TRAIT_GLOBAL = 1,
  TRAIT_THREAD_INIT = 2,
  TRAIT_THREAD_FINI = 4,
  TRAIT_RESET = 8,
  TRAIT_FINALIZE = 16,
};

namespace lib {

#if defined(PTS_EXT)
inline constexpr const char* state_name = "state+ext";
#else
inline constexpr const char* state_name = "state";
#endif

inline std::atomic<long> ext_total{0};

// The marker "magic" is volatile so that the compiler cannot remove its reset in the destructor (a dead
// store by the language rules); the reset is what makes a use after destruction detectable.
struct Table {
  volatile long magic = PROBE_MAGIC;
  long base = 1;
  Table() { probe_event("global_init", "table", this, 0); }
  ~Table() {
    probe_event("global_fini", "table", this, 0);
    magic = 0;
  }
};

struct State {
  volatile long magic = PROBE_MAGIC;
  long uses = 0;
  State() { probe_event("alloc", state_name, this, 0); }
  ~State() {
#if defined(PTS_EXT)
    ext_total += uses;
    probe_event("flush", state_name, this, uses);
#endif
    probe_event("free", state_name, this, 0);
    magic = 0;
  }
  State(const State&) = delete;
  State& operator=(const State&) = delete;
};

inline long compute_with(State* s, const Table* t, long x) {
  if (s == nullptr || s->magic != PROBE_MAGIC || t == nullptr || t->magic != PROBE_MAGIC) {
    probe_event("use_uninit", state_name, s, 0);
    return -1;
  }
  probe_event("use", state_name, s, 0);
  ++s->uses;
  return 2 * x + t->base;
}

// Global table managed explicitly (explicit, explicit_idem, omp_single, tl_reset).
inline std::atomic<Table*> table{nullptr};
inline void table_create() { table = new Table; }  // as wig_table_init: no check, no lock
inline void table_destroy() {
  delete table.exchange(nullptr);
}

// Global table created lazily and never destroyed (lazy_ptr, c_cleanup).
inline Table* table_leaky() {
  static Table* t = new Table;
  return t;
}

// Global table created lazily and destroyed at process exit (lazy_tl, lazy_pkey, tbb_ets).
inline Table* table_static() {
  static Table t;
  return &t;
}

#if defined(PTS_STRAT_explicit) || defined(PTS_STRAT_explicit_idem)
inline __thread State* tls = nullptr;
inline unsigned traits() { return TRAIT_GLOBAL | TRAIT_THREAD_INIT | TRAIT_THREAD_FINI; }
inline void global_init() { table_create(); }
inline void global_fini() { table_destroy(); }
inline void thread_init() {
#if defined(PTS_STRAT_explicit_idem)
  if (tls != nullptr) return;
#endif
  tls = new State;
}
inline void thread_fini() {
  delete tls;
  tls = nullptr;
}
inline void reset() {}
inline void finalize() {}
inline long compute(long x) { return compute_with(tls, table, x); }

#elif defined(PTS_STRAT_omp_single)
inline __thread State* tls = nullptr;
inline unsigned traits() { return TRAIT_THREAD_INIT | TRAIT_THREAD_FINI; }
inline void global_init() {}
inline void global_fini() {}
inline void thread_init() {
#pragma omp single
  table_create();
  tls = new State;
}
inline void thread_fini() {
  delete tls;
  tls = nullptr;
#pragma omp single
  table_destroy();
}
inline void reset() {}
inline void finalize() {}
inline long compute(long x) { return compute_with(tls, table, x); }

#elif defined(PTS_STRAT_lazy_ptr) || defined(PTS_STRAT_c_cleanup)
inline __thread State* tls = nullptr;
#if defined(PTS_STRAT_c_cleanup)
inline unsigned traits() { return TRAIT_THREAD_FINI; }
inline void thread_fini() {  // wignernj_thread_cleanup
  delete tls;
  tls = nullptr;
}
#else
inline unsigned traits() { return 0; }
inline void thread_fini() {}
#endif
inline void global_init() {}
inline void global_fini() {}
inline void thread_init() {}
inline void reset() {}
inline void finalize() {}
inline long compute(long x) {
  if (tls == nullptr) tls = new State;
  return compute_with(tls, table_leaky(), x);
}

#elif defined(PTS_STRAT_lazy_tl) || defined(PTS_STRAT_tl_reset)
inline State& state() {
  thread_local State s;
  return s;
}
#if defined(PTS_STRAT_tl_reset)
inline unsigned traits() { return TRAIT_GLOBAL | TRAIT_RESET; }
inline void global_init() {  // wigcpp_ensure_global
  if (table == nullptr) table_create();
}
inline void global_fini() {}  // the global pool of wigcpp is not released
inline void reset() {         // wigcpp_reset_tls
  State& s = state();
#if defined(PTS_EXT)
  lib::ext_total += s.uses;
  probe_event("flush", state_name, &s, s.uses);
#endif
  s.uses = 0;
}
inline long compute(long x) { return compute_with(&state(), table, x); }
#else
inline unsigned traits() { return 0; }
inline void global_init() {}
inline void global_fini() {}
inline void reset() {}
inline long compute(long x) { return compute_with(&state(), table_static(), x); }
#endif
inline void thread_init() {}
inline void thread_fini() {}
inline void finalize() {}

#elif defined(PTS_STRAT_lazy_pkey)
inline pthread_key_t key;
inline std::once_flag key_once;
inline unsigned traits() { return 0; }
inline void global_init() {}
inline void global_fini() {}
inline void thread_init() {}
inline void thread_fini() {}
inline void reset() {}
inline void finalize() {}
inline long compute(long x) {
  std::call_once(key_once, [] { pthread_key_create(&key, [](void* p) { delete static_cast<State*>(p); }); });
  auto* s = static_cast<State*>(pthread_getspecific(key));
  if (s == nullptr) {
    s = new State;
    pthread_setspecific(key, s);
  }
  return compute_with(s, table_static(), x);
}

#elif defined(PTS_STRAT_owned) || defined(PTS_STRAT_owned_gen) || defined(PTS_STRAT_adapter)

#if defined(PTS_STRAT_adapter)
// A library with an explicit-state API (as the lower-level API of WIGXJPF): the caller owns the
// per-thread state and passes it to every call. The library itself has no thread-local data.
namespace xlib {
inline void fill_tables() { table_create(); }
inline void free_tables() { table_destroy(); }
inline State* temp_alloc() { return new State; }
inline void temp_free(State* s) { delete s; }
inline long compute(long x, State* s) { return compute_with(s, table, x); }
}  // namespace xlib
#endif

// Registry of the per-thread states of all threads; never destroyed, so that threads that exit late
// can still use it.
struct Registry {
  std::mutex m;
  std::unordered_set<State*> states;
};
inline Registry& registry() {
  static Registry* r = new Registry;
  return *r;
}
inline std::atomic<long> generation{0};
inline std::mutex global_mutex;

#if defined(PTS_STRAT_adapter)
inline State* new_state() { return xlib::temp_alloc(); }
inline void delete_state(State* s) { xlib::temp_free(s); }
inline void ensure_tables() {
  if (table == nullptr) {
    std::lock_guard<std::mutex> lock(global_mutex);
    if (table == nullptr) xlib::fill_tables();
  }
}
inline void destroy_tables() { xlib::free_tables(); }
#else
inline State* new_state() { return new State; }
inline void delete_state(State* s) { delete s; }
inline void ensure_tables() {
  if (table == nullptr) {
    std::lock_guard<std::mutex> lock(global_mutex);
    if (table == nullptr) table_create();
  }
}
inline void destroy_tables() { table_destroy(); }
#endif

#if defined(PTS_STRAT_owned)
// The straightforward variant: the owner of the state of one thread is a thread_local object that holds
// the pointer and releases the state at thread exit unless finalize() has done so. A state released by
// finalize() is used again, and so is the pointer of an owner that has already been destroyed.
struct Owner {
  State* state = nullptr;
  ~Owner() {
    if (state == nullptr) return;
    Registry& r = registry();
    std::lock_guard<std::mutex> lock(r.m);
    if (r.states.erase(state) != 0) delete_state(state);
  }
};
inline thread_local Owner owner;
#else
// Slot of the calling thread: constant-initialized and trivially destructible, so that it can be used
// during the whole life of the thread, also after the thread_local objects with destructors (the owner
// below) have been destroyed, e.g., in the main thread after main.
struct Slot {
  State* state;
  long gen;
};
inline thread_local Slot slot = {nullptr, 0};

// Releases the state of its thread at thread exit unless finalize() has done so. A state of an earlier
// generation was released by finalize(), and its address may by now belong to a newer state of another
// thread, so it must not be looked up in the registry by its address.
struct Owner {
  ~Owner() {
    Slot& s = slot;
    if (s.state == nullptr) return;
    Registry& r = registry();
    std::lock_guard<std::mutex> lock(r.m);
    const bool current = s.gen == generation.load(std::memory_order_acquire);
    if (current && r.states.erase(s.state) != 0) delete_state(s.state);
    s.state = nullptr;  // a later use in this thread creates a new state
  }
};
#endif

inline unsigned traits() { return TRAIT_FINALIZE; }
inline void global_init() {}
inline void global_fini() {}
inline void thread_init() {}
inline void thread_fini() {}
inline void reset() {}

#if defined(PTS_STRAT_owned)
inline State* state() {
  Owner& o = owner;
  if (o.state == nullptr) {
    ensure_tables();
    o.state = new_state();
    Registry& r = registry();
    std::lock_guard<std::mutex> lock(r.m);
    r.states.insert(o.state);
  }
  return o.state;
}
#else
inline State* state() {
  Slot& s = slot;
  if (s.state == nullptr || s.gen != generation.load(std::memory_order_acquire)) {
    thread_local Owner owner;  // constructed at the first use in a thread, destroyed at its exit
    ensure_tables();
    // The new state is registered and assigned to the slot under the lock of the registry, with the
    // generation read there (as in the reference code of the guidelines and in the figure of the paper).
    State* n = new_state();
    Registry& r = registry();
    std::lock_guard<std::mutex> lock(r.m);
    r.states.insert(n);
    s.state = n;
    s.gen = generation.load(std::memory_order_acquire);
  }
  return s.state;
}
#endif

// Process-level finalization: called by one thread when no thread uses the library.
inline void finalize() {
  probe_event("finalize", "lib", nullptr, 0);
  Registry& r = registry();
  {
    std::lock_guard<std::mutex> lock(r.m);
    for (State* s : r.states) delete_state(s);
    r.states.clear();
    generation.fetch_add(1, std::memory_order_acq_rel);
  }
  std::lock_guard<std::mutex> lock(global_mutex);
  if (table != nullptr) destroy_tables();
}

#if defined(PTS_STRAT_adapter)
inline long compute(long x) {
  State* s = state();
  return xlib::compute(x, s);
}
#else
inline long compute(long x) {
  State* s = state();
  return compute_with(s, table, x);
}
#endif

#elif defined(PTS_STRAT_tbb_ets)
inline tbb::enumerable_thread_specific<State> ets;
inline unsigned traits() { return 0; }
inline void global_init() {}
inline void global_fini() {}
inline void thread_init() {}
inline void thread_fini() {}
inline void reset() {}
inline void finalize() {}
inline long compute(long x) { return compute_with(&ets.local(), table_static(), x); }

#else
#error "define one PTS_STRAT_<name>"
#endif

}  // namespace lib

#endif
