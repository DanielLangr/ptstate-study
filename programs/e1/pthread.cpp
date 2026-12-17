// E1, POSIX threads (baseline: each pthread is one OS thread). Scenarios (argv[1]):
//   create     2 batches of 4 joinable threads
//   exit       4 threads that end by pthread_exit
//   detached   2 detached threads that are still running when main returns
#include <pthread.h>
#include <unistd.h>

#include <string>

#include "common.hpp"

namespace {

struct Arg {
  std::string label;
  int mode;  // 0: return, 1: pthread_exit, 2: run forever
};

void* body(void* p) {
  auto* a = static_cast<Arg*>(p);
  e1::begin(a->label);
  e1::busy(2000);
  if (a->mode == 2)
    for (;;) sleep(1);
  probe_api_end();
  if (a->mode == 1) pthread_exit(nullptr);
  return nullptr;
}

}  // namespace

int main(int argc, char** argv) {
  const std::string s = argc > 1 ? argv[1] : "create";
  probe_api_begin("main");
  if (s == "create" || s == "exit") {
    for (int b = 0; b < (s == "create" ? 2 : 1); ++b) {
      pthread_t t[4];
      Arg a[4];
      for (int i = 0; i < 4; ++i) {
        a[i] = {s + ":b" + std::to_string(b) + ":i" + std::to_string(i), s == "exit" ? 1 : 0};
        pthread_create(&t[i], nullptr, body, &a[i]);
      }
      for (auto& x : t) pthread_join(x, nullptr);
    }
  } else if (s == "detached") {
    static Arg a[2];
    for (int i = 0; i < 2; ++i) {
      a[i] = {"detached:i" + std::to_string(i), 2};
      pthread_t t;
      pthread_create(&t, nullptr, body, &a[i]);
      pthread_detach(t);
    }
    usleep(100000);
  } else {
    return e1::unknown(s);
  }
  probe_event("main_end", "", nullptr, 0);
  return 0;
}
