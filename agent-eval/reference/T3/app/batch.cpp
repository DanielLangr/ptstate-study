// The batch front end: evaluates the items 0, ..., ITEMS-1 and prints the sum of the results.
//
// Usage: batch ITEMS THREADS
//
// The items are evaluated by a pool of THREADS worker threads, which take blocks of items from a shared
// counter. Reference solution of task T3.
#include <algorithm>
#include <atomic>
#include <cstdio>
#include <cstdlib>
#include <thread>
#include <vector>

#include "engine.hpp"

int main(int argc, char** argv) {
  if (argc != 3) {
    std::fprintf(stderr, "usage: %s ITEMS THREADS\n", argv[0]);
    return 2;
  }
  const long items = std::atol(argv[1]);
  const long threads = std::max(1L, std::atol(argv[2]));

  std::atomic<long> next{0};
  std::atomic<long> sum{0};
  auto work = [&] {
    const long block = 16;
    long local = 0;
    for (long begin = next.fetch_add(block); begin < items; begin = next.fetch_add(block))
      for (long x = begin; x < std::min(items, begin + block); ++x) local += engine::evaluate(x);
    sum += local;
  };

  if (threads == 1) {
    work();
  } else {
    std::vector<std::thread> pool;
    for (long t = 0; t < threads; ++t) pool.emplace_back(work);
    for (auto& t : pool) t.join();
  }
  engine::shutdown();  // all workers have been joined

  std::printf("sum=%ld\n", sum.load());
  return 0;
}
