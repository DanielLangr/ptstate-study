// The batch front end: evaluates the items 0, ..., ITEMS-1 and prints the sum of the results.
//
// Usage: batch ITEMS THREADS
//
// THREADS is accepted and ignored: the items are evaluated one after another in the main thread.
#include <cstdio>
#include <cstdlib>

#include "engine.hpp"

int main(int argc, char** argv) {
  if (argc != 3) {
    std::fprintf(stderr, "usage: %s ITEMS THREADS\n", argv[0]);
    return 2;
  }
  const long items = std::atol(argv[1]);

  long sum = 0;
  for (long x = 0; x < items; ++x) sum += engine::evaluate(x);
  engine::shutdown();

  std::printf("sum=%ld\n", sum);
  return 0;
}
