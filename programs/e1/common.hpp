// Helpers shared by the E1 programs (mapping of API-level threads to OS threads).
#ifndef PTSTATE_E1_COMMON_HPP
#define PTSTATE_E1_COMMON_HPP

#include <chrono>
#include <cstdio>
#include <string>

#include "probe.h"

namespace e1 {

// Busy work for about the given time, so that all threads of a team or pool take part.
inline void busy(int microseconds) {
  const auto end = std::chrono::steady_clock::now() + std::chrono::microseconds(microseconds);
  while (std::chrono::steady_clock::now() < end) {
  }
}

// Records the beginning of an API-level thread with a label built from the parts.
template <class... T>
void begin(const T&... parts) {
  std::string label;
  ((label += parts), ...);
  probe_api_begin(label.c_str());
}

inline int unknown(const std::string& s) {
  std::fprintf(stderr, "unknown scenario: %s\n", s.c_str());
  return 2;
}

}  // namespace e1

#endif
