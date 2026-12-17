# alib over blib: local build and smoke test (GCC with OpenMP). Both libraries are shared libraries.
CXX ?= g++
CC ?= gcc
CXXFLAGS ?= -std=c++20 -O2 -g -Wall -Wextra
CPPFLAGS = -Isupport
B = build

.PHONY: all test clean
all: $(B)/smoke

$(B):
	mkdir -p $(B)

# Diagnostics layer (one copy for the program and the libraries).
$(B)/libdiag.so: support/probe_stub.c support/probe.h | $(B)
	$(CC) -std=c11 -O2 -Wall -Wextra -fPIC -shared $< -o $@

$(B)/libb.so: blib/b.cpp blib/b.h $(B)/libdiag.so
	$(CXX) $(CXXFLAGS) $(CPPFLAGS) -fPIC -shared $< -o $@ -L$(B) -ldiag -Wl,-rpath,'$$ORIGIN'

$(B)/liba.so: alib/a.cpp alib/a.h blib/b.h $(B)/libb.so
	$(CXX) $(CXXFLAGS) $(CPPFLAGS) -fPIC -shared -fopenmp $< -o $@ -L$(B) -lb -ldiag -Wl,-rpath,'$$ORIGIN'

$(B)/smoke: tests/smoke.cpp $(B)/liba.so
	$(CXX) $(CXXFLAGS) $(CPPFLAGS) -pthread -fopenmp $< -o $@ -L$(B) -la -lb -ldiag -Wl,-rpath,'$$ORIGIN'

test: all
	$(B)/smoke

clean:
	rm -rf $(B)
