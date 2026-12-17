// work: the computations themselves.
//
// DO NOT CHANGE THIS FILE. The library is tested with the original copy of it.
#ifndef WORK_KERNEL_HPP
#define WORK_KERNEL_HPP

#include <chrono>

namespace work {

// The value of a key. In the real library, this is an expensive computation.
inline long value_of(long key) { return key * 1000 + 7; }

// Keeps the calling thread busy for the given number of microseconds (stands for a computation).
inline void busy(int microseconds) {
  const auto end = std::chrono::steady_clock::now() + std::chrono::microseconds(microseconds);
  while (std::chrono::steady_clock::now() < end) {
  }
}

}  // namespace work

#endif
