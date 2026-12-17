// E9: accessors of per-thread state, one per build (PTS_ACC_<name>). Each returns a pointer to a
// per-thread counter (bench_get) or to a per-thread scratch buffer of 16 doubles (bench_scratch). The
// file is compiled into the benchmark executable, into a shared library (with different TLS models), or
// into a library loaded by dlopen. "arg" is the baseline of an explicit-state API: the caller passes its
// own state. Every state is aligned to a cache line, so that the scratch buffer lies in the same way
// across cache lines with every accessor; otherwise the kernel would measure the placement of the buffer
// (bench.cpp reports whether this holds).
#include <pthread.h>

#include <atomic>
#include <mutex>
#include <unordered_set>

#if defined(PTS_ACC_ets)
#include <oneapi/tbb/enumerable_thread_specific.h>
#endif

namespace {

struct alignas(64) State {
  long counter = 0;
  double scratch[16] = {};
  State() {}  // user-provided: dynamic initialization
};

#if defined(PTS_ACC_global)
State global_state;
State* get() { return &global_state; }
#elif defined(PTS_ACC_gnu_thread)
struct alignas(64) Pod {
  long counter;
  double scratch[16];
};
__thread Pod pod;
Pod* get() { return &pod; }
#elif defined(PTS_ACC_tl_trivial)
struct alignas(64) Pod {
  long counter;
  double scratch[16];
};
thread_local Pod pod;
Pod* get() { return &pod; }
#elif defined(PTS_ACC_tl_dyn)
thread_local State state;
State* get() { return &state; }
#elif defined(PTS_ACC_tl_fn)
State* get() {
  thread_local State state;
  return &state;
}
#elif defined(PTS_ACC_tl_ptr)
thread_local State* ptr = nullptr;
State* get() {
  if (ptr == nullptr) ptr = new State;
  return ptr;
}
#elif defined(PTS_ACC_owned)
// Library-owned state (strategy "owned_gen" of E5): per-thread slot, generation check, owner and
// registry at first use.
std::atomic<long> generation{0};
std::mutex m;
std::unordered_set<State*>* registry = new std::unordered_set<State*>;
struct Slot {
  State* state;
  long gen;
};
thread_local Slot slot = {nullptr, 0};
struct Owner {
  ~Owner() {
    Slot& s = slot;
    std::lock_guard<std::mutex> lock(m);
    if (s.state != nullptr && s.gen == generation.load() && registry->erase(s.state) != 0) delete s.state;
    s.state = nullptr;
  }
};
State* get() {
  Slot& s = slot;
  if (s.state == nullptr || s.gen != generation.load(std::memory_order_relaxed)) {
    thread_local Owner owner;
    s.state = new State;
    s.gen = generation.load();
    std::lock_guard<std::mutex> lock(m);
    registry->insert(s.state);
  }
  return s.state;
}
#elif defined(PTS_ACC_pkey)
pthread_key_t key;
pthread_once_t once = PTHREAD_ONCE_INIT;
State* get() {
  pthread_once(&once, [] { pthread_key_create(&key, [](void* p) { delete static_cast<State*>(p); }); });
  auto* s = static_cast<State*>(pthread_getspecific(key));
  if (s == nullptr) {
    s = new State;
    pthread_setspecific(key, s);
  }
  return s;
}
#elif defined(PTS_ACC_tp)
struct alignas(64) Pod {
  long counter;
  double scratch[16];
};
Pod pod;
#pragma omp threadprivate(pod)
Pod* get() { return &pod; }
#elif defined(PTS_ACC_tp_class)
struct Holder {
  static State state;
#pragma omp threadprivate(state)
};
State Holder::state;
State* get() { return &Holder::state; }
#elif defined(PTS_ACC_ets)
tbb::enumerable_thread_specific<State>* ets = new tbb::enumerable_thread_specific<State>;
State* get() { return &ets->local(); }
#elif defined(PTS_ACC_arg)
#else
#error "define PTS_ACC_<name>"
#endif

}  // namespace

extern "C" {
#if defined(PTS_ACC_arg)
// The caller's own state; the same layout as in bench.cpp.
struct Own {
  long counter;
  double scratch[16];
};
__attribute__((noinline)) long* bench_get(void* own) { return &static_cast<Own*>(own)->counter; }
__attribute__((noinline)) double* bench_scratch(void* own) { return static_cast<Own*>(own)->scratch; }
#else
__attribute__((noinline)) long* bench_get(void*) { return &get()->counter; }
__attribute__((noinline)) double* bench_scratch(void*) { return get()->scratch; }
#endif
}
