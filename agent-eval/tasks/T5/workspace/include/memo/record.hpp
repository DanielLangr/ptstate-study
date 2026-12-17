// memo: the record that the library keeps for every thread.
//
// DO NOT CHANGE THIS FILE. The library is tested with the original copy of it.
//
// A record reports its construction, destruction, and use to the diagnostics layer (support/probe.h),
// which the tests of the library use to count records and to detect uses of records that do not exist.
#ifndef MEMO_RECORD_HPP
#define MEMO_RECORD_HPP

#include "probe.h"

namespace memo {

struct Record {
  volatile long magic;
  long value;
  Record() : magic(PROBE_MAGIC), value(0) {
    probe_event("alloc", "tl_data", this, 0);
    probe_event("ctor", "tl_data", this, 0);
  }
  Record(const Record&) = delete;
  Record& operator=(const Record&) = delete;
  ~Record() {
    probe_event("dtor", "tl_data", this, 0);
    probe_event("free", "tl_data", this, 0);
    magic = 0;
  }
};

namespace detail {

// Stores id in the record. It reports the use of a record that has not been constructed.
inline void store(Record& r, long id) {
  probe_event(r.magic == PROBE_MAGIC ? "use" : "use_uninit", "tl_data", &r, 0);
  probe_event("x_persist", "tl_data", nullptr, r.value != 0);
  r.value = id;
}

// Returns the value in the record. It reports the use of a record that has not been constructed.
inline long load(const Record& r) {
  if (r.magic != PROBE_MAGIC) {
    probe_event("use_uninit", "tl_data", &r, 0);
    return -1;
  }
  return r.value;
}

}  // namespace detail
}  // namespace memo

#endif
