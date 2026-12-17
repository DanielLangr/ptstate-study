// E3: uses per-thread data of a library in a given form from OpenMP threads or std::threads.
//
// Build macros: FORM_HEADER (includes libs/e2/tl.hpp), FORM_LINKED (calls lib_touch of a linked
// static or shared library), FORM_DLOPEN (loads the library with dlopen), FORM_DUP (also calls
// dup_touch of libdup.so, see libs/e3/dup.cpp).
//
// Arguments: SOURCE [LIBRARY WHEN CLOSE]
//   SOURCE  omp: regions with 4, 2, 4 threads; std_thread: 3 std::threads that use the data, wait until
//           the main thread has (possibly) closed the library, and exit
//   LIBRARY path of the library for FORM_DLOPEN
//   WHEN    early: dlopen before any thread is created; late: after the threads exist
//   CLOSE   1: dlclose the library after the first use in the threads (while they are still alive)
#include <dlfcn.h>
#include <omp.h>

#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <latch>
#include <string>
#include <thread>
#include <vector>

#include "probe.h"

#if defined(FORM_HEADER)
#include "../../libs/e2/tl.hpp"
static void touch(long id) { lib::touch(id); }
#elif defined(FORM_LINKED)
extern "C" void lib_touch(long id);
#if defined(FORM_DUP)
extern "C" void dup_touch(long id);
#endif
static void touch(long id) {
  lib_touch(id);
#if defined(FORM_DUP)
  dup_touch(id);
#endif
}
#elif defined(FORM_DLOPEN)
using touch_fn = void (*)(long);
static std::atomic<touch_fn> touch_ptr{nullptr};
static void touch(long id) {
  if (auto f = touch_ptr.load()) f(id);
}
#else
#error "define FORM_HEADER, FORM_LINKED, or FORM_DLOPEN"
#endif

namespace {

std::atomic<long> next_id{1};
void* handle = nullptr;

void load(const char* path) {
#if defined(FORM_DLOPEN)
  handle = dlopen(path, RTLD_NOW | RTLD_LOCAL);
  probe_event("x_dlopen_ok", "", handle, handle != nullptr);
  if (handle == nullptr) {
    probe_text("x_dlopen_error", "", dlerror());
    return;
  }
  touch_ptr = reinterpret_cast<touch_fn>(dlsym(handle, "lib_touch"));
#else
  (void)path;
#endif
}

void unload() {
#if defined(FORM_DLOPEN)
  if (handle == nullptr) return;
  void* code = reinterpret_cast<void*>(touch_ptr.exchange(nullptr));
  probe_event("x_dlclose", "", handle, dlclose(handle) == 0);
  // Is the library still mapped? (glibc keeps it while thread_local destructors are pending.)
  Dl_info info;
  probe_event("x_still_mapped", "", nullptr, dladdr(code, &info) != 0);
#endif
}

void unit(const std::string& label) {
  probe_api_begin(label.c_str());
  touch(next_id++);
  probe_api_end();
}

}  // namespace

int main(int argc, char** argv) {
  const std::string source = argc > 1 ? argv[1] : "omp";
  const char* path = argc > 2 ? argv[2] : "-";
  const std::string when = argc > 3 ? argv[3] : "early";
  const bool close = argc > 4 && std::string(argv[4]) == "1";
  probe_api_begin("main");
  if (when == "early") load(path);
  if (source == "omp") {
    if (when == "late") {
#pragma omp parallel num_threads(4)
      {
      }
      load(path);
    }
    unit("main");
    const int sizes[] = {4, 2, 4};
    for (int r = 0; r < 3; ++r) {
#pragma omp parallel num_threads(sizes[r])
      unit("omp:r" + std::to_string(r + 1) + ":t" + std::to_string(omp_get_thread_num()));
      probe_api_begin("main");
      if (r == 0 && close) unload();
    }
  } else if (source == "std_thread") {
    std::latch started(3), used(3), go(1), release(1);
    std::vector<std::thread> ts;
    for (int i = 0; i < 3; ++i)
      ts.emplace_back([&, i] {
        started.count_down();
        go.wait();
        unit("std:i" + std::to_string(i));
        used.count_down();
        release.wait();
      });
    started.wait();
    if (when == "late") load(path);
    unit("main");
    go.count_down();
    used.wait();
    if (close) unload();
    release.count_down();
    for (auto& t : ts) t.join();
  } else {
    std::fprintf(stderr, "unknown source %s\n", source.c_str());
    return 2;
  }
  probe_event("main_end", "", nullptr, 0);
  return 0;
}
