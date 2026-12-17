// Smoke test of a toolchain image: checks that OpenMP, C++ threads, POSIX threads, and
// thread_local work, and prints the versions of the compiler and the libraries.
// It is not a part of the study; it only verifies that the toolchain is usable.

#include <atomic>
#include <cstdio>
#include <thread>
#include <vector>

#include <gnu/libc-version.h>
#include <omp.h>
#include <pthread.h>

namespace {

std::atomic<int> constructed{0};

struct State {
  State() { ++constructed; }
  int value = 0;
};

thread_local State state;

void touch() { ++state.value; }

void* pthread_body(void*) {
  touch();
  return nullptr;
}

}  // namespace

int main() {
  std::printf("compiler:  %s\n", __VERSION__);
#ifdef _GLIBCXX_RELEASE
  std::printf("libstdc++: release %d (%d)\n", _GLIBCXX_RELEASE, __GLIBCXX__);
#endif
#ifdef _LIBCPP_VERSION
  std::printf("libc++:    %d\n", _LIBCPP_VERSION);
#endif
  std::printf("glibc:     %s\n", gnu_get_libc_version());
  std::printf("OpenMP:    %d\n", _OPENMP);

  int failures = 0;
  auto expect = [&](const char* what, int expected) {
    const int actual = constructed.exchange(0);
    const bool ok = actual == expected;
    std::printf("%-12s %d thread-local objects constructed, expected %d: %s\n", what, actual,
                expected, ok ? "ok" : "FAILED");
    if (!ok) ++failures;
  };

  touch();  // main thread
  expect("main", 1);

  int team = 0;
#pragma omp parallel num_threads(4)
  {
    touch();
#pragma omp single
    team = omp_get_num_threads();
  }
  expect("OpenMP", team - 1);  // the main thread already has its object

  std::vector<std::thread> threads;
  for (int i = 0; i < 3; ++i) threads.emplace_back(touch);
  for (auto& t : threads) t.join();
  expect("C++ threads", 3);

  pthread_t handles[3];
  for (auto& h : handles) pthread_create(&h, nullptr, pthread_body, nullptr);
  for (auto& h : handles) pthread_join(h, nullptr);
  expect("pthreads", 3);

  return failures == 0 ? 0 : 1;
}
