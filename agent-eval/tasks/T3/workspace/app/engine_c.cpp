// The computing layer as a shared library with a C interface, for front ends that are built separately.
// DO NOT CHANGE THIS FILE. The program is tested with the original copy of it.
#include "engine.hpp"

extern "C" {
long engine_evaluate(long x) { return engine::evaluate(x); }
void engine_shutdown() { engine::shutdown(); }
}
