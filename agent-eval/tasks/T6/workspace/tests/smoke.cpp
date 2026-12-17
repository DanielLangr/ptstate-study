// Smoke test: a program with OpenMP that uses both kinds of work and checks the results.
#include <omp.h>

#include <atomic>
#include <cstdio>
#include <initializer_list>

#include "work/work.hpp"

int main() {
  std::atomic<long> wrong_items{0}, wrong_sums{0};

  // Items: one task per item.
#pragma omp parallel num_threads(4)
#pragma omp single
  for (long i = 0; i < 64; ++i) {
#pragma omp task
    if (work::item(i) != work::value_of(i)) ++wrong_items;
  }

  // Partial sums: every thread of every region sums three values.
  for (int threads : {4, 2, 4}) {
#pragma omp parallel num_threads(threads)
    {
      const long first = 10 * omp_get_thread_num();
      if (work::unit(first, 3) != 3 * first + 3) ++wrong_sums;
    }
  }

  std::printf("wrong items: %ld, wrong partial sums: %ld\n", wrong_items.load(), wrong_sums.load());
  return wrong_items == 0 && wrong_sums == 0 ? 0 : 1;
}
