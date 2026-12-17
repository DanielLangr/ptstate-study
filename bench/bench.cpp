// E9: cost of accessing per-thread state. Runs, in each of T OpenMP threads (T = argv[1]), N calls of
// the accessor of bench/acc.cpp:
//   access  (*bench_get(own))++                       -> nanoseconds per access
//   kernel  a small computation on bench_scratch(own)  -> nanoseconds per kernel call
// and prints one CSV line per repetition: kind,threads,repetition,ns_per_call,aligned,seed. The time is
// the median over the threads. "aligned" is 1 if the scratch buffer starts 8 bytes after a cache-line
// boundary in every thread, as it does in the caller's own state (the states of acc.cpp are aligned for
// this). The number of repetitions is 30 or the value of the environment variable BENCH_REPETITIONS.
//
// The times of such short loops depend on where the state, the stack frame, and the thread-local
// variables of the accessor lie relative to each other within a page (for example, a load is delayed by
// an earlier store to an address with the same lowest 12 bits). These positions are the same in every
// process of a binary, so that a binary can be slower than another one for no reason that has anything to
// do with the accessor. Every process therefore shifts, in every thread, the heap by a random multiple
// of 64 bytes below 4096 before the state is created, and the stack likewise before the measured
// function is called; a configuration is measured in several processes (matrix/e9.yaml) and the analysis
// takes the median over them. "seed" identifies the shifts (BENCH_SEED sets it; BENCH_HEAP_PAD and
// BENCH_STACK_PAD set the shifts of all threads directly, for diagnostics).
// With CTX_DLOPEN, the accessor comes from the library named by argv[2], loaded by dlopen.
#include <alloca.h>
#include <dlfcn.h>
#include <omp.h>

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <random>
#include <vector>

extern "C" {
long* bench_get(void* own);
double* bench_scratch(void* own);
}

namespace {

using get_fn = long* (*)(void*);
using scratch_fn = double* (*)(void*);
get_fn get = nullptr;
scratch_fn scratch = nullptr;

constexpr long n_access = 20'000'000;
constexpr long n_kernel = 5'000'000;

double kernel(double x, void* own) {
  double* s = scratch(own);
  double sum = 0;
  for (int i = 0; i < 16; ++i) {
    s[i] = s[i] * 0.5 + x * i;
    sum += s[i];
  }
  return sum;
}

// One measurement in the calling thread of a parallel region: seconds for all calls.
__attribute__((noinline)) double measure(int kind, int* misaligned) {
  struct alignas(64) Own {  // the caller's own state for the accessor "arg" (layout as in acc.cpp)
    long counter;
    double scratch[16];
  } own_state = {};
  void* own = &own_state;
  if (reinterpret_cast<std::uintptr_t>(scratch(own)) % 64 != 8) ++*misaligned;
#pragma omp barrier
  const auto t0 = std::chrono::steady_clock::now();
  double sink = 0;
  if (kind == 0) {
    for (long i = 0; i < n_access; ++i) ++*get(own);
  } else {
    for (long i = 0; i < n_kernel; ++i) sink += kernel(i, own);
  }
  const auto t1 = std::chrono::steady_clock::now();
  if (sink == 42.0) std::printf("#\n");
  return std::chrono::duration<double>(t1 - t0).count();
}

unsigned env_unsigned(const char* name, unsigned fallback) {
  const char* v = std::getenv(name);
  return v != nullptr && *v != '\0' ? static_cast<unsigned>(std::strtoul(v, nullptr, 10)) : fallback;
}

}  // namespace

int main(int argc, char** argv) {
  const int threads = argc > 1 ? std::atoi(argv[1]) : 1;
  const char* reps = std::getenv("BENCH_REPETITIONS");
  const int repetitions = reps != nullptr && std::atoi(reps) > 0 ? std::atoi(reps) : 30;
#if defined(CTX_DLOPEN)
  void* h = dlopen(argv[2], RTLD_NOW | RTLD_LOCAL);
  if (h == nullptr) {
    std::fprintf(stderr, "dlopen: %s\n", dlerror());
    return 1;
  }
  get = reinterpret_cast<get_fn>(dlsym(h, "bench_get"));
  scratch = reinterpret_cast<scratch_fn>(dlsym(h, "bench_scratch"));
#else
  get = bench_get;
  scratch = bench_scratch;
#endif
  // Random shifts of the heap and of the stack of every thread (see above).
  const unsigned seed = env_unsigned("BENCH_SEED", std::random_device{}());
  std::mt19937 gen(seed);
  std::vector<unsigned> heap_pad(threads), stack_pad(threads);
  for (int t = 0; t < threads; ++t) {
    heap_pad[t] = env_unsigned("BENCH_HEAP_PAD", 64 * (gen() % 64));
    stack_pad[t] = env_unsigned("BENCH_STACK_PAD", 64 * (gen() % 64));
  }
#pragma omp parallel num_threads(threads)
  {
    void* volatile shift = std::malloc(heap_pad[omp_get_thread_num()]);  // never freed
    (void)shift;
  }
  std::printf("kind,threads,repetition,ns_per_call,aligned,seed\n");
  std::vector<double> seconds(threads);
  for (int kind = 0; kind < 2; ++kind) {
    for (int rep = -2; rep < repetitions; ++rep) {  // 2 warm-up repetitions
      int misaligned = 0;
#pragma omp parallel num_threads(threads) reduction(+ : misaligned)
      {
        const int t = omp_get_thread_num();
        char* volatile shift = static_cast<char*>(alloca(stack_pad[t] + 64));
        shift[0] = 1;
        seconds[t] = measure(kind, &misaligned);
      }
      std::sort(seconds.begin(), seconds.end());
      const double median = (seconds[(threads - 1) / 2] + seconds[threads / 2]) / 2;
      if (rep >= 0)
        std::printf("%s,%d,%d,%.4f,%d,%u\n", kind == 0 ? "access" : "kernel", threads, rep,
                    median * 1e9 / (kind == 0 ? n_access : n_kernel), misaligned == 0 ? 1 : 0, seed);
    }
  }
  return 0;
}
