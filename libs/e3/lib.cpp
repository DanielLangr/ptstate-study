// E3: the per-thread data of libs/e2/tl.hpp (mechanism selected by PTS_MECH_<name>) in a compiled
// library (static, shared, or loaded by dlopen). The program calls lib_touch; lib_name is used to
// check which copy of the library a call reaches.
#include "../e2/tl.hpp"

extern "C" {
void lib_touch(long id) { lib::touch(id); }
}
