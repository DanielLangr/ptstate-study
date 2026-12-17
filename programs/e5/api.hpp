// E5: the interface of the library for the program, in the form "header" (FORM_HEADER: the strategy is
// compiled into the program), "shared" (calls into libs/e5/lib.cpp built as a shared library), or
// "dlopen" (FORM_DLOPEN: the same shared library loaded and unloaded at run time).
#ifndef PTSTATE_E5_API_HPP
#define PTSTATE_E5_API_HPP

#if defined(FORM_HEADER)
#include "../../libs/e5/strategies.hpp"
namespace api {
inline unsigned traits() { return lib::traits(); }
inline void global_init() { lib::global_init(); }
inline void global_fini() { lib::global_fini(); }
inline void thread_init() { lib::thread_init(); }
inline void thread_fini() { lib::thread_fini(); }
inline void reset() { lib::reset(); }
inline void finalize() { lib::finalize(); }
inline long compute(long x) { return lib::compute(x); }
}  // namespace api
#else
enum : unsigned {
  TRAIT_GLOBAL = 1,
  TRAIT_THREAD_INIT = 2,
  TRAIT_THREAD_FINI = 4,
  TRAIT_RESET = 8,
  TRAIT_FINALIZE = 16,
};
#if defined(FORM_DLOPEN)
// Form "dlopen": the shared library is loaded by api::load(path) at the start of main and unloaded by
// api::unload() at its end, after the library has been finalized.
#include <dlfcn.h>

#include <cstdio>
#include <cstdlib>

#include "probe.h"

namespace api {
inline void* handle = nullptr;
inline unsigned (*p_traits)() = nullptr;
inline void (*p_global_init)() = nullptr;
inline void (*p_global_fini)() = nullptr;
inline void (*p_thread_init)() = nullptr;
inline void (*p_thread_fini)() = nullptr;
inline void (*p_reset)() = nullptr;
inline void (*p_finalize)() = nullptr;
inline long (*p_compute)(long) = nullptr;
template <class F>
void resolve(F& f, const char* name) {
  f = reinterpret_cast<F>(dlsym(handle, name));
  if (f == nullptr) {
    std::fprintf(stderr, "dlsym %s: %s\n", name, dlerror());
    std::exit(3);
  }
}
inline void load(const char* path) {
  handle = dlopen(path, RTLD_NOW | RTLD_LOCAL);
  if (handle == nullptr) {
    std::fprintf(stderr, "dlopen: %s\n", dlerror());
    std::exit(3);
  }
  resolve(p_traits, "lib_traits");
  resolve(p_global_init, "lib_global_init");
  resolve(p_global_fini, "lib_global_fini");
  resolve(p_thread_init, "lib_thread_init");
  resolve(p_thread_fini, "lib_thread_fini");
  resolve(p_reset, "lib_reset");
  resolve(p_finalize, "lib_finalize");
  resolve(p_compute, "lib_compute");
}
inline void unload() { probe_event("x_dlclose", "", nullptr, dlclose(handle)); }
inline unsigned traits() { return p_traits(); }
inline void global_init() { p_global_init(); }
inline void global_fini() { p_global_fini(); }
inline void thread_init() { p_thread_init(); }
inline void thread_fini() { p_thread_fini(); }
inline void reset() { p_reset(); }
inline void finalize() { p_finalize(); }
inline long compute(long x) { return p_compute(x); }
}  // namespace api
#else
extern "C" {
unsigned lib_traits();
void lib_global_init();
void lib_global_fini();
void lib_thread_init();
void lib_thread_fini();
void lib_reset();
void lib_finalize();
long lib_compute(long x);
}
namespace api {
inline unsigned traits() { return lib_traits(); }
inline void global_init() { lib_global_init(); }
inline void global_fini() { lib_global_fini(); }
inline void thread_init() { lib_thread_init(); }
inline void thread_fini() { lib_thread_fini(); }
inline void reset() { lib_reset(); }
inline void finalize() { lib_finalize(); }
inline long compute(long x) { return lib_compute(x); }
}  // namespace api
#endif
#endif

#endif
