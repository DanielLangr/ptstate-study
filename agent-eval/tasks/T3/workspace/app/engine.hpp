// The computing layer of the program: the only code that uses xlib (third_party/xlib/xlib.hpp).
// Front ends call evaluate() and, at the end of main, shutdown(); see README.md.
#ifndef APP_ENGINE_HPP
#define APP_ENGINE_HPP

#include "xlib/xlib.hpp"

namespace engine {

namespace detail {
inline bool started = false;
}  // namespace detail

// 2 * x + 1, computed with xlib. The first call prepares xlib.
inline long evaluate(long x) {
  if (!detail::started) {
    xlib::fill_tables();
    xlib::thread_init();
    detail::started = true;
  }
  return xlib::compute(x);
}

// Releases what the computing layer holds in xlib. A front end calls it once, at the end of main.
inline void shutdown() {
  if (detail::started) {
    xlib::thread_fini();
    xlib::free_tables();
    detail::started = false;
  }
}

}  // namespace engine

#endif
