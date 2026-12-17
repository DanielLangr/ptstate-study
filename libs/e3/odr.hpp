// E3, ODR hazard: a header-only library that chooses its thread-local mechanism by the _OPENMP macro.
// If some translation units of a program are compiled with OpenMP and others without, the inline
// function odr::get() has two different definitions (a violation of the one-definition rule); the
// linker keeps one of them, or each translation unit uses its own inlined copy.
//
// Two variants: class-type data (default; the static-member form, which all compilers accept) and
// trivial data (PTS_ODR_TRIVIAL; function-local).
#ifndef PTSTATE_E3_ODR_HPP
#define PTSTATE_E3_ODR_HPP

#include "../e2/tl.hpp"  // for lib::Obj, lib::use_obj, lib::use_trivial (compiled with PTS_MECH_gnu_thread)

namespace odr {

#ifdef PTS_ODR_TRIVIAL

inline long& get() {
#ifdef _OPENMP
  static long data = 0;
#pragma omp threadprivate(data)
  probe_event("x_odr_variant", "threadprivate", &data, 1);
#else
  thread_local long data = 0;
  probe_event("x_odr_variant", "thread_local", &data, 1);
#endif
  return data;
}
inline void use(long& data, long id) { lib::use_trivial(data, id); }

#else

struct Holder {
#ifdef _OPENMP
  static inline lib::Obj data;
#pragma omp threadprivate(data)
#else
  static inline thread_local lib::Obj data;
#endif
};

inline lib::Obj& get() {
#ifdef _OPENMP
  probe_event("x_odr_variant", "threadprivate", &Holder::data, 1);
#else
  probe_event("x_odr_variant", "thread_local", &Holder::data, 1);
#endif
  return Holder::data;
}
inline void use(lib::Obj& data, long id) { lib::use_obj(data, id); }

#endif

}  // namespace odr

#endif
