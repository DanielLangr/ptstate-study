/* Probe: records per-thread events of the study as JSON Lines.
 *
 * All library variants and program scenarios report events only through this interface, so that one
 * checker (tools/check.py) can judge every configuration. The probe is a shared library (libprobe.so)
 * written in C, usable from C and C++, and it is always preloaded (LD_PRELOAD) so that it can also observe
 * the creation of OS threads by interposing pthread_create (see probe.c).
 *
 * Output: the file named by the environment variable PROBE_FILE (appended); without it, no output.
 * Each line is one event:
 *   {"seq":N,"t":NS,"tid":TID,"api":"LABEL","ev":"KIND","obj":"NAME","addr":"0x...","val":V}
 * seq is a process-wide sequence number, t the time in nanoseconds since the probe was loaded, tid the
 * OS thread ID (gettid), api the label of the API-level thread last set in this OS thread.
 *
 * The probe never allocates memory on the event path and never uses objects with static or thread
 * storage duration that have destructors, so events from destructors at thread exit and at process exit
 * are not lost.
 */
#ifndef PTSTATE_PROBE_H
#define PTSTATE_PROBE_H

#ifdef __cplusplus
extern "C" {
#endif

/* Records an event. ev: kind of the event (see probe/README.md), obj: name of the object or of the
 * library, addr: address of the object (may be NULL), val: a value (meaning depends on ev). */
void probe_event(const char* ev, const char* obj, const void* addr, long long val);

/* Records an event with a free-form text value instead of a number. */
void probe_text(const char* ev, const char* obj, const char* text);

/* Sets the label of the API-level thread that currently runs in the calling OS thread, e.g.
 * "omp:r2:t3" (OpenMP region 2, thread number 3) or "std:5". It is attached to all later events of
 * this OS thread, and an "api_begin" event is recorded. */
void probe_api_begin(const char* label);

/* Records the end of the current API-level thread ("api_end") and clears the label. */
void probe_api_end(void);

/* OS thread ID of the calling thread. */
int probe_tid(void);

#ifdef __cplusplus
}
#endif

/* Value of the "magic" field that library variants store in initialized per-thread data, so that a
 * use of storage that was never initialized (e.g., zero-initialized threadprivate data whose
 * constructor did not run) can be detected. */
#define PROBE_MAGIC 0x5EED5EEDL

#endif
