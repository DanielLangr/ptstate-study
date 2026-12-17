// E2: uses the per-thread data of libs/e2/tl.hpp (one mechanism per build) from threads of a given
// threading API. Every use is one API-level thread (label <source>:...). The main thread first uses
// the data in the sequential part. Thread sources (argv[1]):
//   main            only the main thread
//   omp             OpenMP regions with 4, 2, 4 threads (the main thread is the primary thread)
//   omp_bystander   an OpenMP region of 4 threads in which only thread 0 uses the data (shows whether
//                   the mechanism constructs data in threads that do not use them)
//   std_thread      2 batches of 3 std::threads (joined)
//   std_bystander   a std::thread that does not use the data
//   async           4 std::async(std::launch::async) calls
//   pthread         3 POSIX threads (joined)
//   tbb             3 calls of tbb::parallel_for over 32 iterations
//   par             std::for_each(std::execution::par) over 32 elements, twice
//   detached        2 detached std::threads that use the data and are still alive at exit
#include <omp.h>
#include <pthread.h>

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <execution>
#include <future>
#include <numeric>
#include <string>
#include <thread>
#include <vector>

#include <oneapi/tbb/parallel_for.h>

#include "../../libs/e2/tl.hpp"

namespace {

std::atomic<long> next_id{1};

void busy(int us) {
  const auto end = std::chrono::steady_clock::now() + std::chrono::microseconds(us);
  while (std::chrono::steady_clock::now() < end) {
  }
}

void unit(const std::string& label, bool use = true) {
  probe_api_begin(label.c_str());
  if (use) lib::touch(next_id++);
  busy(1000);
  probe_api_end();
}

void omp_region(int r, int n) {
#pragma omp parallel num_threads(n)
  unit("omp:r" + std::to_string(r) + ":t" + std::to_string(omp_get_thread_num()));
}

void* pthread_body(void* arg) {
  unit("pthread:i" + std::to_string(reinterpret_cast<long>(arg)));
  return nullptr;
}

}  // namespace

int main(int argc, char** argv) {
  const std::string s = argc > 1 ? argv[1] : "main";
  unit("main");  // sequential part
  if (s == "main") {
    unit("main:again");
  } else if (s == "omp") {
    omp_region(1, 4);
    omp_region(2, 2);
    omp_region(3, 4);
  } else if (s == "omp_bystander") {
#pragma omp parallel num_threads(4)
    unit("omp:r1:t" + std::to_string(omp_get_thread_num()), omp_get_thread_num() == 0);
  } else if (s == "std_thread") {
    for (int b = 0; b < 2; ++b) {
      std::vector<std::thread> ts;
      for (int i = 0; i < 3; ++i)
        ts.emplace_back(unit, "std:b" + std::to_string(b) + ":i" + std::to_string(i), true);
      for (auto& t : ts) t.join();
    }
  } else if (s == "std_bystander") {
    std::thread(unit, "std:bystander", false).join();
  } else if (s == "async") {
    std::vector<std::future<void>> fs;
    for (int i = 0; i < 4; ++i) fs.push_back(std::async(std::launch::async, unit, "async:i" + std::to_string(i), true));
    for (auto& f : fs) f.get();
  } else if (s == "pthread") {
    pthread_t t[3];
    for (long i = 0; i < 3; ++i) pthread_create(&t[i], nullptr, pthread_body, reinterpret_cast<void*>(i));
    for (auto& x : t) pthread_join(x, nullptr);
  } else if (s == "tbb") {
    for (int c = 0; c < 3; ++c)
      tbb::parallel_for(0, 32, [c](int i) { unit("tbb:c" + std::to_string(c) + ":i" + std::to_string(i)); });
  } else if (s == "par") {
    std::vector<int> v(32);
    std::iota(v.begin(), v.end(), 0);
    for (int c = 0; c < 2; ++c)
      std::for_each(std::execution::par, v.begin(), v.end(),
                    [c](int i) { unit("par:c" + std::to_string(c) + ":i" + std::to_string(i)); });
  } else if (s == "detached") {
    for (int i = 0; i < 2; ++i)
      std::thread([i] {
        unit("detached:i" + std::to_string(i));
        for (;;) std::this_thread::sleep_for(std::chrono::seconds(1));
      }).detach();
    std::this_thread::sleep_for(std::chrono::milliseconds(100));
  } else {
    std::fprintf(stderr, "unknown thread source: %s\n", s.c_str());
    return 2;
  }
  probe_api_begin("main");
  probe_event("main_end", "", nullptr, 0);
  return 0;
}
