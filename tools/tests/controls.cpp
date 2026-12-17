// E0: controls of the checker. Each scenario is a known-good or known-bad case; the expected verdicts
// are in matrix/e0.yaml, and tools/tests/check-controls.py compares them with the verdicts of
// tools/check.py. Not a part of the study itself.

#include <chrono>
#include <csignal>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <thread>
#include <vector>

#include "probe.h"

namespace {

struct Object {
  long magic = PROBE_MAGIC;
  const char* name;
  explicit Object(const char* n) : name(n) {
    probe_event("alloc", name, this, 0);
    probe_event("ctor", name, this, 0);
  }
  ~Object() {
    probe_event("dtor", name, this, 0);
    probe_event("free", name, this, 0);
  }
};

// Known good: a thread_local object, destroyed at thread exit (and at process exit for main).
void use_good() {
  thread_local Object obj("good");
  probe_event("use", obj.name, &obj, 0);
}

// Known bad: an object allocated per thread and never freed.
void use_leak() {
  thread_local Object* p = nullptr;
  if (p == nullptr) p = new Object("leak");
  probe_event("use", p->name, p, 0);
}

void crash_at_exit() {
  struct Bad {
    ~Bad() { std::raise(SIGSEGV); }
  };
  thread_local Bad bad;
  (void)&bad;
}

template <class F>
void in_threads(int n, F f) {
  std::vector<std::thread> ts;
  for (int i = 0; i < n; ++i)
    ts.emplace_back([i, f] {
      std::string label = "std:" + std::to_string(i);
      probe_api_begin(label.c_str());
      f();
      probe_api_end();
    });
  for (auto& t : ts) t.join();
}

}  // namespace

int main(int argc, char** argv) {
  const std::string s = argc > 1 ? argv[1] : "good";
  probe_api_begin("main");
  if (s == "good") {
    use_good();
    in_threads(3, use_good);
  } else if (s == "leak") {
    in_threads(3, use_leak);
  } else if (s == "double_global") {
    probe_event("global_init", "lib", nullptr, 0);
    probe_event("global_init", "lib", nullptr, 0);
  } else if (s == "uninit") {
    in_threads(2, [] { probe_event("use_uninit", "lib", nullptr, 0); });
  } else if (s == "crash") {
    in_threads(1, [] { std::raise(SIGSEGV); });
  } else if (s == "crash_at_exit") {
    in_threads(1, crash_at_exit);
  } else if (s == "hang") {
    std::this_thread::sleep_for(std::chrono::seconds(30));
  } else if (s == "wrong") {
    probe_event("check_fail", "result", nullptr, 41);
  } else if (s == "unflushed") {
    in_threads(2, [] {
      thread_local Object obj("counter+ext");
      probe_event("use", obj.name, &obj, 0);
    });
  } else if (s == "flushed") {
    in_threads(2, [] {
      struct Flushing : Object {
        Flushing() : Object("counter+ext") {}
        ~Flushing() { probe_event("flush", name, this, 1); }
      };
      thread_local Flushing obj;
      probe_event("use", obj.name, &obj, 0);
    });
  } else if (s == "stale") {
    probe_event("stale", "partial", nullptr, 0);
  } else if (s == "alive") {
    std::thread([] {
      use_good();
      for (;;) std::this_thread::sleep_for(std::chrono::seconds(1));
    }).detach();
    std::this_thread::sleep_for(std::chrono::milliseconds(200));
  } else {
    std::fprintf(stderr, "unknown scenario %s\n", s.c_str());
    return 2;
  }
  probe_event("main_end", "", nullptr, 0);
  return 0;
}
