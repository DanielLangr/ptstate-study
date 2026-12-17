// E1, C++ threads: which OS threads serve std::thread, std::jthread, std::async, and the parallel
// algorithms. Scenarios (argv[1]):
//   thread     3 batches of 4 std::threads (joined)
//   jthread    the same with std::jthread
//   async      2 batches of 4 std::async(std::launch::async) calls
//   deferred   4 std::async(std::launch::deferred) calls, run by get() in the main thread
//   par        2 calls of std::for_each(std::execution::par) over 32 elements; every element is
//              recorded as an API-level unit of work (label par:c<call>:i<index>)
//   detached   2 detached std::threads that are still running when main returns
#include <algorithm>
#include <execution>
#include <future>
#include <numeric>
#include <string>
#include <thread>
#include <vector>

#include "common.hpp"

namespace {

void work(const std::string& label) {
  e1::begin(label);
  e1::busy(2000);
  probe_api_end();
}

}  // namespace

int main(int argc, char** argv) {
  const std::string s = argc > 1 ? argv[1] : "thread";
  probe_api_begin("main");
  if (s == "thread" || s == "jthread") {
    for (int b = 0; b < 3; ++b) {
      const std::string prefix = s + ":b" + std::to_string(b) + ":i";
      if (s == "thread") {
        std::vector<std::thread> ts;
        for (int i = 0; i < 4; ++i) ts.emplace_back(work, prefix + std::to_string(i));
        for (auto& t : ts) t.join();
      } else {
        std::vector<std::jthread> ts;
        for (int i = 0; i < 4; ++i) ts.emplace_back(work, prefix + std::to_string(i));
      }
    }
  } else if (s == "async" || s == "deferred") {
    const auto policy = s == "async" ? std::launch::async : std::launch::deferred;
    for (int b = 0; b < (s == "async" ? 2 : 1); ++b) {
      std::vector<std::future<void>> fs;
      for (int i = 0; i < 4; ++i)
        fs.push_back(std::async(policy, work, s + ":b" + std::to_string(b) + ":i" + std::to_string(i)));
      for (auto& f : fs) f.get();
    }
    probe_api_begin("main");
  } else if (s == "par") {
    std::vector<int> v(32);
    std::iota(v.begin(), v.end(), 0);
    for (int c = 0; c < 2; ++c) {
      std::for_each(std::execution::par, v.begin(), v.end(), [c](int i) {
        work("par:c" + std::to_string(c) + ":i" + std::to_string(i));
      });
    }
    probe_api_begin("main");
  } else if (s == "detached") {
    for (int i = 0; i < 2; ++i)
      std::thread([i] {
        e1::begin("detached:i", std::to_string(i));
        for (;;) std::this_thread::sleep_for(std::chrono::seconds(1));
      }).detach();
    std::this_thread::sleep_for(std::chrono::milliseconds(100));
  } else {
    return e1::unknown(s);
  }
  probe_event("main_end", "", nullptr, 0);
  return 0;
}
