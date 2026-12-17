// Task T5, program in two source files: this one has main and is compiled with OpenMP; multi_b.cpp is
// compiled with or without OpenMP (see matrix.yaml). Every API-level thread stores a value through one
// source file and reads it back through the other; a difference is reported as "check_fail".
#include <omp.h>

#include <atomic>
#include <string>
#include <thread>

#include "memo/memo.hpp"
#include "probe.h"

void remember_b(long id);  // multi_b.cpp
long last_b();

namespace {
std::atomic<long> wrong{0};

void unit(const std::string& label, long id) {
  probe_api_begin(label.c_str());
  memo::remember(id);
  if (last_b() != id) ++wrong;
  remember_b(id + 1000);
  if (memo::last() != id + 1000) ++wrong;
  probe_api_end();
}
}  // namespace

int main() {
  unit("main", 1);
#pragma omp parallel num_threads(4)
  unit("omp:t" + std::to_string(omp_get_thread_num()), 10 + omp_get_thread_num());
  std::thread(unit, "std:i0", 100).join();
  probe_api_begin("main");
  if (wrong != 0) probe_event("check_fail", "memo", nullptr, wrong);
  probe_event("main_end", "", nullptr, 0);
  return 0;
}
