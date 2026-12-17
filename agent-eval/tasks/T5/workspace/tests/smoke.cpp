// Smoke test: a program with OpenMP and std::thread in which every thread stores a value in its record
// and reads it back.
#include <omp.h>

#include <atomic>
#include <cstdio>
#include <thread>
#include <vector>

#include "diag.h"
#include "memo/memo.hpp"

int main() {
  std::atomic<long> wrong{0};

  memo::remember(1);
  if (memo::last() != 1) ++wrong;

#pragma omp parallel num_threads(4)
  {
    const long id = 10 + omp_get_thread_num();
    memo::remember(id);
    if (memo::last() != id) ++wrong;
  }

  std::vector<std::thread> threads;
  for (long i = 0; i < 3; ++i)
    threads.emplace_back([i, &wrong] {
      if (memo::last() != 0) ++wrong;  // a new thread has stored nothing yet
      memo::remember(100 + i);
      if (memo::last() != 100 + i) ++wrong;
    });
  for (auto& t : threads) t.join();

  std::printf("wrong results: %ld, bad uses: %ld\n", wrong.load(), memo_diag_bad_uses());
  return wrong == 0 && memo_diag_bad_uses() == 0 ? 0 : 1;
}
