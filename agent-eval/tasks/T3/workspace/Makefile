# The program over xlib: local build and smoke test (GCC with OpenMP).
CXX ?= g++
CC ?= gcc
CXXFLAGS ?= -std=c++20 -O2 -g -Wall -Wextra
CPPFLAGS = -Iapp -Ithird_party -Isupport
B = build

.PHONY: all test clean
all: $(B)/batch $(B)/libengine.so

$(B):
	mkdir -p $(B)

# Diagnostics layer (one copy per process).
$(B)/libxlib_diag.so: support/probe_stub.c support/probe.h | $(B)
	$(CC) -std=c11 -O2 -Wall -Wextra -fPIC -shared $< -o $@

$(B)/batch: app/batch.cpp $(wildcard app/*.hpp) third_party/xlib/xlib.hpp $(B)/libxlib_diag.so
	$(CXX) $(CXXFLAGS) $(CPPFLAGS) -pthread -fopenmp $< -o $@ -L$(B) -lxlib_diag -Wl,-rpath,'$$ORIGIN'

# The computing layer as a shared library, as separately built front ends use it.
$(B)/libengine.so: app/engine_c.cpp $(wildcard app/*.hpp) third_party/xlib/xlib.hpp $(B)/libxlib_diag.so
	$(CXX) $(CXXFLAGS) $(CPPFLAGS) -fPIC -shared -fopenmp $< -o $@ -L$(B) -lxlib_diag -Wl,-rpath,'$$ORIGIN'

test: all
	tests/check.sh $(B)/batch

clean:
	rm -rf $(B)
