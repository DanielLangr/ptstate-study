// E4: a program, possibly built with another toolchain than the library of libs/e4/lib.cpp, calls
// lib_compute from threads of its own threading API (argv[1]):
//   seq         the main thread only, twice
//   omp         OpenMP regions of 4 threads (twice) whose threads call the library (nested parallelism
//               if the library uses OpenMP too)
//   std_thread  3 std::threads, each calling the library twice
//   tbb         tbb::parallel_for over 8 iterations calling the library
// At the end, the program records which OpenMP runtimes and oneTBB libraries are mapped into the
// process (x_rt_<name> = 1).
#include <omp.h>

#include <atomic>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <string>
#include <thread>
#include <vector>

#include <oneapi/tbb/parallel_for.h>

#include "probe.h"

extern "C" long lib_compute(long call);

namespace {

std::atomic<long> calls{0};

void call_lib(const std::string& label) {
  probe_api_begin(label.c_str());
  lib_compute(++calls);
  probe_api_begin(label.c_str());
  probe_api_end();
}

void record_runtimes() {
  const char* names[] = {"libgomp.so", "libomp.so", "libiomp5.so", "libtbb.so", "libtbbmalloc.so"};
  std::ifstream maps("/proc/self/maps");
  std::string all((std::istreambuf_iterator<char>(maps)), std::istreambuf_iterator<char>());
  for (const char* n : names) {
    // Name and directory: Intel oneTBB and the oneTBB of the distribution have the same file name.
    const std::string key = std::string("/") + n;
    std::size_t pos = all.find(key);
    probe_event("x_rt", n, nullptr, pos != std::string::npos);
    if (pos != std::string::npos) {
      std::size_t begin = all.rfind(' ', pos) + 1;
      std::size_t end = all.find('\n', pos);
      probe_text("x_rt_path", n, all.substr(begin, end - begin).c_str());
    }
  }
}

}  // namespace

int main(int argc, char** argv) {
  const std::string s = argc > 1 ? argv[1] : "seq";
  probe_api_begin("main");
  if (s == "seq") {
    call_lib("main:1");
    call_lib("main:2");
  } else if (s == "omp") {
    for (int r = 0; r < 2; ++r) {
#pragma omp parallel num_threads(4)
      call_lib("omp:r" + std::to_string(r) + ":t" + std::to_string(omp_get_thread_num()));
    }
  } else if (s == "std_thread") {
    std::vector<std::thread> ts;
    for (int i = 0; i < 3; ++i)
      ts.emplace_back([i] {
        call_lib("std:i" + std::to_string(i) + ":1");
        call_lib("std:i" + std::to_string(i) + ":2");
      });
    for (auto& t : ts) t.join();
  } else if (s == "tbb") {
    tbb::parallel_for(0, 8, [](int i) { call_lib("tbb:i" + std::to_string(i)); });
  } else {
    std::fprintf(stderr, "unknown scenario %s\n", s.c_str());
    return 2;
  }
  probe_api_begin("main");
  record_runtimes();
  probe_event("main_end", "", nullptr, 0);
  return 0;
}
