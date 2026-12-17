// E4, plugins: a program without OpenMP loads two shared libraries (libs/e4/lib.cpp, each built with
// its own toolchain and OpenMP runtime) with dlopen, as an interpreter loads extension modules, and
// calls both from the main thread and from a std::thread.
//
//   plugins SCOPE LIB_A LIB_B     SCOPE: local (RTLD_LOCAL) or global (RTLD_GLOBAL)
//
// With RTLD_LOCAL each library resolves its OpenMP calls in its own dependencies, so two runtimes are
// initialized in one process; with RTLD_GLOBAL the runtime of the first library may serve the second.
// At the end, the program records which OpenMP runtimes are mapped into the process (x_rt[<name>] = 1).
#include <dlfcn.h>

#include <cstdio>
#include <fstream>
#include <iterator>
#include <string>
#include <thread>

#include "probe.h"

namespace {

using compute_fn = long (*)(long);

compute_fn load(const char* path, int flags) {
  void* handle = dlopen(path, RTLD_NOW | flags);
  probe_event("x_dlopen_ok", "", handle, handle != nullptr);
  if (!handle) {
    probe_text("x_dlopen_error", "", dlerror());
    return nullptr;
  }
  return reinterpret_cast<compute_fn>(dlsym(handle, "lib_compute"));
}

void record_runtimes() {
  const char* names[] = {"libgomp.so", "libomp.so", "libiomp5.so"};
  std::ifstream maps("/proc/self/maps");
  std::string all((std::istreambuf_iterator<char>(maps)), std::istreambuf_iterator<char>());
  for (const char* n : names) probe_event("x_rt", n, nullptr, all.find(std::string("/") + n) != std::string::npos);
}

}  // namespace

int main(int argc, char** argv) {
  if (argc < 4) {
    std::fprintf(stderr, "usage: %s local|global LIB_A LIB_B\n", argv[0]);
    return 2;
  }
  const int flags = std::string(argv[1]) == "global" ? RTLD_GLOBAL : RTLD_LOCAL;
  probe_api_begin("main");
  compute_fn a = load(argv[2], flags);
  compute_fn b = load(argv[3], flags);
  if (!a || !b) return 3;
  long call = 0;
  for (int i = 0; i < 2; ++i) {
    a(++call);
    probe_api_begin("main");
    b(++call);
    probe_api_begin("main");
  }
  std::thread([&] {
    probe_api_begin("std:i0");
    a(++call);
    probe_api_begin("std:i0");
    b(++call);
    probe_api_begin("std:i0");
    probe_api_end();
  }).join();
  probe_api_begin("main");
  record_runtimes();
  probe_event("main_end", "", nullptr, 0);
  return 0;
}
