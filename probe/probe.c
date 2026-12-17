/* Implementation of the probe (see probe.h). Built as libprobe.so and always preloaded.
 *
 * Besides recording events, the probe is the OS-level observer of the study:
 *   - it interposes pthread_create, so that every new OS thread records "os_start" (with the creating
 *     thread and the shared object that called pthread_create, e.g. libgomp.so.1) when it starts and
 *     "os_return" when its start routine returns; pthread_exit is interposed as well ("os_exit_call");
 *   - in its ELF destructor, which runs at process exit after the atexit handlers and after the ELF
 *     destructors of the other shared objects (the probe is preloaded, so it is initialized first and
 *     finalized last), it records "alive_at_exit" for every OS thread that still exists, followed by
 *     "process_end".
 * The probe disables itself in the wrapper programs that the run scripts use (env, timeout, the
 * valgrind launcher), which inherit LD_PRELOAD, so that only the program under test records events.
 * All OpenMP runtimes, oneTBB, and libstdc++ create threads with pthread_create, so this works for all
 * of them, except in fully static executables, where nothing can be interposed.
 */
#define _GNU_SOURCE
#include "probe.h"

#include <dirent.h>
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

static int out_fd = -1;
static atomic_llong seq;
static struct timespec t0;

/* Trivial thread-local data only (no destructors). */
static __thread char api_label[64];
static __thread int cached_tid;

int probe_tid(void) {
  if (cached_tid == 0) cached_tid = (int)syscall(SYS_gettid);
  return cached_tid;
}

static long long now_ns(void) {
  struct timespec t;
  clock_gettime(CLOCK_MONOTONIC, &t);
  return (long long)(t.tv_sec - t0.tv_sec) * 1000000000LL + (t.tv_nsec - t0.tv_nsec);
}

/* Copies s into dst as a JSON string body (without quotes); returns the number of characters written. */
static size_t json_copy(char* dst, size_t cap, const char* s) {
  size_t n = 0;
  if (s == NULL) s = "";
  for (; *s != '\0' && n + 2 < cap; ++s) {
    unsigned char c = (unsigned char)*s;
    if (c == '"' || c == '\\') {
      dst[n++] = '\\';
      dst[n++] = (char)c;
    } else if (c < 0x20) {
      dst[n++] = '?';
    } else {
      dst[n++] = (char)c;
    }
  }
  dst[n] = '\0';
  return n;
}

static void emit(const char* ev, const char* obj, const void* addr, const char* val_json) {
  if (out_fd < 0) return;
  char e_ev[64], e_obj[128], e_api[128];
  json_copy(e_ev, sizeof e_ev, ev);
  json_copy(e_obj, sizeof e_obj, obj);
  json_copy(e_api, sizeof e_api, api_label);
  char line[768];
  int n = snprintf(line, sizeof line,
                   "{\"seq\":%lld,\"t\":%lld,\"tid\":%d,\"api\":\"%s\",\"ev\":\"%s\",\"obj\":\"%s\","
                   "\"addr\":\"%p\",\"val\":%s}\n",
                   (long long)atomic_fetch_add(&seq, 1), now_ns(), probe_tid(), e_api, e_ev, e_obj,
                   addr, val_json);
  if (n <= 0) return;
  if ((size_t)n >= sizeof line) n = (int)sizeof line - 1;
  /* O_APPEND and a single write per event: lines of different threads do not interleave. */
  ssize_t r;
  do {
    r = write(out_fd, line, (size_t)n);
  } while (r < 0 && errno == EINTR);
}

void probe_event(const char* ev, const char* obj, const void* addr, long long val) {
  char v[32];
  snprintf(v, sizeof v, "%lld", val);
  emit(ev, obj, addr, v);
}

void probe_text(const char* ev, const char* obj, const char* text) {
  char v[260];
  v[0] = '"';
  size_t n = json_copy(v + 1, sizeof v - 2, text);
  v[n + 1] = '"';
  v[n + 2] = '\0';
  emit(ev, obj, NULL, v);
}

void probe_api_begin(const char* label) {
  size_t n = strlen(label);
  if (n >= sizeof api_label) n = sizeof api_label - 1;
  memcpy(api_label, label, n);
  api_label[n] = '\0';
  probe_event("api_begin", "", NULL, 0);
}

void probe_api_end(void) {
  probe_event("api_end", "", NULL, 0);
  api_label[0] = '\0';
}

/* ---- OS-level observation ------------------------------------------------------------------------- */

typedef int (*create_fn)(pthread_t*, const pthread_attr_t*, void* (*)(void*), void*);
typedef void (*exit_fn)(void*);

struct start_info {
  void* (*fn)(void*);
  void* arg;
  int parent;
  char creator[96];
};

static const char* base_name(const char* path) {
  const char* s = strrchr(path, '/');
  return s ? s + 1 : path;
}

static void* thread_start(void* p) {
  struct start_info info = *(struct start_info*)p;
  free(p);
  char v[160];
  char creator[100];
  json_copy(creator, sizeof creator, info.creator);
  snprintf(v, sizeof v, "{\"parent\":%d,\"creator\":\"%s\"}", info.parent, creator);
  emit("os_start", "", NULL, v);
  void* r = info.fn(info.arg);
  probe_event("os_return", "", NULL, 0);
  return r;
}

int pthread_create(pthread_t* t, const pthread_attr_t* attr, void* (*fn)(void*), void* arg) {
  static create_fn real;
  if (real == NULL) real = (create_fn)dlsym(RTLD_NEXT, "pthread_create");
  struct start_info* info = malloc(sizeof *info);
  if (info == NULL) return real(t, attr, fn, arg);
  info->fn = fn;
  info->arg = arg;
  info->parent = probe_tid();
  Dl_info dl;
  const char* who = "?";
  if (dladdr(__builtin_return_address(0), &dl) != 0 && dl.dli_fname != NULL) who = base_name(dl.dli_fname);
  snprintf(info->creator, sizeof info->creator, "%s", who);
  int rc = real(t, attr, thread_start, info);
  if (rc != 0) free(info);
  return rc;
}

void pthread_exit(void* r) {
  static exit_fn real;
  if (real == NULL) real = (exit_fn)dlsym(RTLD_NEXT, "pthread_exit");
  probe_event("os_exit_call", "", NULL, 0);
  real(r);
  __builtin_unreachable();
}

/* Programs that only wrap the program under test. */
static int is_wrapper(void) {
  static const char* const names[] = {"env", "timeout", "valgrind", "valgrind.bin", "sh", "dash", "bash"};
  char exe[256];
  ssize_t n = readlink("/proc/self/exe", exe, sizeof exe - 1);
  if (n <= 0) return 0;
  exe[n] = '\0';
  const char* b = base_name(exe);
  for (size_t i = 0; i < sizeof names / sizeof names[0]; ++i)
    if (strcmp(b, names[i]) == 0) return 1;
  return 0;
}

__attribute__((constructor)) static void probe_init(void) {
  clock_gettime(CLOCK_MONOTONIC, &t0);
  if (is_wrapper()) return;
  const char* path = getenv("PROBE_FILE");
  if (path != NULL && *path != '\0') {
    out_fd = open(path, O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0644);
  }
  char v[32];
  snprintf(v, sizeof v, "%d", (int)getpid());
  emit("process_start", "", NULL, v);
}

__attribute__((destructor)) static void probe_fini(void) {
  if (out_fd < 0) return;
  DIR* d = opendir("/proc/self/task");
  if (d != NULL) {
    struct dirent* e;
    while ((e = readdir(d)) != NULL) {
      if (e->d_name[0] < '0' || e->d_name[0] > '9') continue;
      probe_event("alive_at_exit", "", NULL, atoll(e->d_name));
    }
    closedir(d);
  }
  probe_event("process_end", "", NULL, 0);
}
