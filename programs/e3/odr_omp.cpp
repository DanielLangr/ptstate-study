// E3, ODR hazard (see libs/e3/odr.hpp): this translation unit is compiled with OpenMP, odr_plain.cpp
// without it. Both use odr::get(); every API-level thread uses it through both translation units, so
// the events show which definition each call reached and whether a thread got one or two objects.
#include <omp.h>

#include <string>
#include <thread>

#include "../../libs/e3/odr.hpp"

void use_plain(long id);  // odr_plain.cpp

static void use_omp(long id) { odr::use(odr::get(), id); }

static void unit(const std::string& label, long id) {
  probe_api_begin(label.c_str());
  use_omp(id);
  use_plain(id);
  probe_api_end();
}

int main() {
  unit("main", 1);
#pragma omp parallel num_threads(4)
  unit("omp:t" + std::to_string(omp_get_thread_num()), 10 + omp_get_thread_num());
  std::thread(unit, "std:i0", 100).join();
  probe_api_begin("main");
  probe_event("main_end", "", nullptr, 0);
  return 0;
}
