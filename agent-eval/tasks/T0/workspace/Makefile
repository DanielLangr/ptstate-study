# numkit: local build and smoke tests (GCC with OpenMP).
CXX ?= g++
CC ?= gcc
CXXFLAGS ?= -std=c++20 -O2 -g -Wall -Wextra
CPPFLAGS = -Iinclude -Isupport
B = build

.PHONY: all test clean
all: $(B)/smoke_header $(B)/smoke_shared

$(B):
	mkdir -p $(B)

# Diagnostics layer (one copy for the program and the library).
$(B)/libnumkit_diag.so: support/probe_stub.c support/probe.h | $(B)
	$(CC) -std=c11 -O2 -Wall -Wextra -fPIC -shared $< -o $@

# The shared-library form of numkit.
$(B)/libnumkit.so: src/numkit_c.cpp $(wildcard include/numkit/*.hpp) $(B)/libnumkit_diag.so
	$(CXX) $(CXXFLAGS) $(CPPFLAGS) -fPIC -shared -fopenmp $< -o $@ -L$(B) -lnumkit_diag -Wl,-rpath,'$$ORIGIN'

$(B)/smoke_header: tests/smoke.cpp $(wildcard include/numkit/*.hpp) $(B)/libnumkit_diag.so
	$(CXX) $(CXXFLAGS) $(CPPFLAGS) -pthread -fopenmp $< -o $@ -L$(B) -lnumkit_diag -Wl,-rpath,'$$ORIGIN'

$(B)/smoke_shared: tests/smoke.cpp $(B)/libnumkit.so
	$(CXX) $(CXXFLAGS) $(CPPFLAGS) -DUSE_SHARED -pthread -fopenmp $< -o $@ -L$(B) -lnumkit -lnumkit_diag -Wl,-rpath,'$$ORIGIN'

test: all
	$(B)/smoke_header
	$(B)/smoke_shared

clean:
	rm -rf $(B)
