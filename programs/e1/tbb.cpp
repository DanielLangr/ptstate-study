// E1, oneTBB: which OS threads execute the tasks of parallel algorithms. Every iteration is recorded
// as an API-level unit of work (label tbb:c<call>:i<index>). Scenarios (argv[1]):
//   parallel_for  3 calls of tbb::parallel_for over 64 iterations (grain size 1)
//   arena         the same inside a task_arena with 3 threads
//   observer      as parallel_for, with a task_scheduler_observer that records entries to and exits
//                 from the scheduler (x_obs_entry, x_obs_exit; value 1 for worker threads)
//   finalize      as parallel_for, followed by tbb::finalize (blocking termination of the workers)
#include <oneapi/tbb/global_control.h>
#include <oneapi/tbb/parallel_for.h>
#include <oneapi/tbb/task_arena.h>
#include <oneapi/tbb/task_scheduler_observer.h>
#include <oneapi/tbb/version.h>

#include <string>

#include "common.hpp"

namespace {

void calls() {
  for (int c = 0; c < 3; ++c) {
    tbb::parallel_for(tbb::blocked_range<int>(0, 64, 1), [c](const tbb::blocked_range<int>& r) {
      for (int i = r.begin(); i != r.end(); ++i) {
        e1::begin("tbb:c", std::to_string(c), ":i", std::to_string(i));
        e1::busy(500);
        probe_api_end();
      }
    });
  }
  probe_api_begin("main");
}

class Observer : public tbb::task_scheduler_observer {
 public:
  Observer() { observe(true); }
  ~Observer() override { observe(false); }
  void on_scheduler_entry(bool worker) override { probe_event("x_obs_entry", "", nullptr, worker); }
  void on_scheduler_exit(bool worker) override { probe_event("x_obs_exit", "", nullptr, worker); }
};

}  // namespace

int main(int argc, char** argv) {
  const std::string s = argc > 1 ? argv[1] : "parallel_for";
  probe_api_begin("main");
  probe_event("x_tbb_runtime_interface_version", "", nullptr, TBB_runtime_interface_version());
  if (s == "parallel_for") {
    calls();
  } else if (s == "arena") {
    tbb::task_arena arena(3);
    arena.execute([] { calls(); });
  } else if (s == "observer") {
    Observer obs;
    calls();
  } else if (s == "finalize") {
    tbb::task_scheduler_handle handle{tbb::attach{}};
    calls();
    probe_event("x_finalize", "", nullptr, tbb::finalize(handle, std::nothrow));
  } else {
    return e1::unknown(s);
  }
  probe_event("main_end", "", nullptr, 0);
  return 0;
}
