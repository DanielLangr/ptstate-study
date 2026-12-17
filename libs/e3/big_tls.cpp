// E3, static TLS: a shared library with a large thread-local array accessed with the initial-exec TLS
// model. Loaded by dlopen into a running process, its TLS block must fit into the surplus of the static
// TLS area. The size is set by PTS_TLS_SIZE.
#include "probe.h"

static __thread char buffer[PTS_TLS_SIZE] __attribute__((tls_model("initial-exec")));

extern "C" void lib_touch(long id) {
  buffer[id % PTS_TLS_SIZE] = 1;
  probe_event("use", "big_tls", buffer, 0);
}
