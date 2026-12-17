// Task T5, the second source file of the program of multi_a.cpp.
#include "memo/memo.hpp"

void remember_b(long id) { memo::remember(id); }
long last_b() { return memo::last(); }
