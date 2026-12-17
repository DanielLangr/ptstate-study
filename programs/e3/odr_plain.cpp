// E3, ODR hazard: the translation unit compiled without OpenMP (see odr_omp.cpp).
#include "../../libs/e3/odr.hpp"

void use_plain(long id) { odr::use(odr::get(), id); }
