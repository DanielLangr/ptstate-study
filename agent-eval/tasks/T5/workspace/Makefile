# memo: local build and smoke test (GCC with OpenMP).
CXX ?= g++
CC ?= gcc
CXXFLAGS ?= -std=c++20 -O2 -g -Wall -Wextra
CPPFLAGS = -Iinclude -Isupport
B = build

.PHONY: all test clean
all: $(B)/smoke

$(B):
	mkdir -p $(B)

# Diagnostics layer.
$(B)/libmemo_diag.so: support/probe_stub.c support/probe.h | $(B)
	$(CC) -std=c11 -O2 -Wall -Wextra -fPIC -shared $< -o $@

$(B)/smoke: tests/smoke.cpp $(wildcard include/memo/*.hpp) $(B)/libmemo_diag.so
	$(CXX) $(CXXFLAGS) $(CPPFLAGS) -pthread -fopenmp $< -o $@ -L$(B) -lmemo_diag -Wl,-rpath,'$$ORIGIN'

test: all
	$(B)/smoke

clean:
	rm -rf $(B)
