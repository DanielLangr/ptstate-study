// E2: one thread-local mechanism, selected by a macro PTS_MECH_<name>, behind one function:
//
//   lib::touch(id)  uses the per-thread data in the calling thread: records "use" (or "use_uninit" if the
//                   data are not initialized), records "x_persist" = 1 if the data still hold a value from
//                   an earlier API-level thread, and then stores id (> 0) in the data.
//
// Class-type data (Obj) record "alloc"/"ctor" in their constructor and "dtor"/"free" in their destructor,
// so that the checker sees when, and in which threads, the mechanism constructs and destroys them.
//
// Mechanisms:
//   gnu_thread        __thread long (trivial; same as C _Thread_local)
//   gnu_ptr           __thread Obj*, Obj created at first use and never released
//   tl_trivial        thread_local long (trivial)
//   tl_class_ns       thread_local Obj at namespace scope (inline variable of a header-only library)
//   tl_class_fn       thread_local Obj local to a function
//   tl_class_member   static thread_local Obj member of a class
//   tp_trivial        long with #pragma omp threadprivate
//   tp_class_ns       Obj at namespace scope with #pragma omp threadprivate
//   tp_class_ns_decl  the same, with the directive between an extern declaration and the definition
//   tp_class_fn       static Obj local to a function with #pragma omp threadprivate
//   tp_class_member   static Obj member of a class with #pragma omp threadprivate
//   pkey              Obj created at first use, held by a POSIX key whose destructor deletes it
//   tss               the same with a C11 tss_t
//   tbb_ets           Obj in a tbb::enumerable_thread_specific owned by the library
#ifndef PTSTATE_E2_TL_HPP
#define PTSTATE_E2_TL_HPP

#include <mutex>

#include "probe.h"

#if defined(PTS_MECH_pkey)
#include <pthread.h>
#elif defined(PTS_MECH_tss)
#include <threads.h>
#elif defined(PTS_MECH_tbb_ets)
#include <oneapi/tbb/enumerable_thread_specific.h>
#endif

namespace lib {

inline constexpr const char* name = "tl_data";

struct Obj {
  volatile long magic;  // volatile: the reset in the destructor must not be optimized away
  long value;
  Obj() : magic(PROBE_MAGIC), value(0) {
    probe_event("alloc", name, this, 0);
    probe_event("ctor", name, this, 0);
  }
  Obj(const Obj&) = delete;
  Obj& operator=(const Obj&) = delete;
  ~Obj() {
    probe_event("dtor", name, this, 0);
    probe_event("free", name, this, 0);
    magic = 0;
  }
};

inline void use_trivial(long& v, long id) {
  probe_event("use", name, &v, 0);
  probe_event("x_persist", name, nullptr, v != 0);
  v = id;
}

inline void use_obj(Obj& o, long id) {
  probe_event(o.magic == PROBE_MAGIC ? "use" : "use_uninit", name, &o, 0);
  probe_event("x_persist", name, nullptr, o.value != 0);
  o.value = id;
}

#if defined(PTS_MECH_gnu_thread)
inline __thread long data = 0;
inline void touch(long id) { use_trivial(data, id); }

#elif defined(PTS_MECH_gnu_ptr)
inline __thread Obj* data = nullptr;
inline void touch(long id) {
  if (data == nullptr) data = new Obj;
  use_obj(*data, id);
}

#elif defined(PTS_MECH_tl_trivial)
inline thread_local long data = 0;
inline void touch(long id) { use_trivial(data, id); }

#elif defined(PTS_MECH_tl_class_ns)
inline thread_local Obj data;
inline void touch(long id) { use_obj(data, id); }

#elif defined(PTS_MECH_tl_class_fn)
inline Obj& get() {
  thread_local Obj data;
  return data;
}
inline void touch(long id) { use_obj(get(), id); }

#elif defined(PTS_MECH_tl_class_member)
struct Holder {
  static inline thread_local Obj data;
};
inline void touch(long id) { use_obj(Holder::data, id); }

#elif defined(PTS_MECH_tp_trivial)
// threadprivate requires a variable with static storage duration declared before the directive; the
// header is included by one translation unit only, so a non-inline definition is fine here.
long data = 0;
#pragma omp threadprivate(data)
inline void touch(long id) { use_trivial(data, id); }

#elif defined(PTS_MECH_tp_class_ns)
Obj data;
#pragma omp threadprivate(data)
inline void touch(long id) { use_obj(data, id); }

#elif defined(PTS_MECH_tp_class_ns_decl)
extern Obj data;
#pragma omp threadprivate(data)
Obj data;
inline void touch(long id) { use_obj(data, id); }

#elif defined(PTS_MECH_tp_class_fn)
inline Obj& get() {
  static Obj data;
#pragma omp threadprivate(data)
  return data;
}
inline void touch(long id) { use_obj(get(), id); }

#elif defined(PTS_MECH_tp_class_member)
struct Holder {
  static Obj data;
#pragma omp threadprivate(data)
};
Obj Holder::data;
inline void touch(long id) { use_obj(Holder::data, id); }

#elif defined(PTS_MECH_pkey)
inline pthread_key_t key;
inline std::once_flag key_once;
inline Obj& get() {
  std::call_once(key_once, [] { pthread_key_create(&key, [](void* p) { delete static_cast<Obj*>(p); }); });
  auto* p = static_cast<Obj*>(pthread_getspecific(key));
  if (p == nullptr) {
    p = new Obj;
    pthread_setspecific(key, p);
  }
  return *p;
}
inline void touch(long id) { use_obj(get(), id); }

#elif defined(PTS_MECH_tss)
inline tss_t key;
inline std::once_flag key_once;
inline Obj& get() {
  std::call_once(key_once, [] { tss_create(&key, [](void* p) { delete static_cast<Obj*>(p); }); });
  auto* p = static_cast<Obj*>(tss_get(key));
  if (p == nullptr) {
    p = new Obj;
    tss_set(key, p);
  }
  return *p;
}
inline void touch(long id) { use_obj(get(), id); }

#elif defined(PTS_MECH_tbb_ets)
inline tbb::enumerable_thread_specific<Obj> data;
inline void touch(long id) { use_obj(data.local(), id); }

#else
#error "define one PTS_MECH_<name>"
#endif

}  // namespace lib

#endif
