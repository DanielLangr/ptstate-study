// E3, duplicated state: a shared library that contains (a copy of) the static library libs/e3/lib.cpp
// and exports a function that uses it. The program links the same static library too, so a thread may
// use two instances of "its" per-thread data.
extern "C" void lib_touch(long id);
extern "C" void dup_touch(long id) { lib_touch(id); }
