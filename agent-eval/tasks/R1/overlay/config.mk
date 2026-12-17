# Configuration of the SU3lib building process in this repository (see README.md and the upstream README).
#
# WIGXJPF is in third_party/ (prebuilt static library); the Boost headers are those of the system.

ROOT := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
WIGXJPF_DIR ?= $(ROOT)/third_party/wigxjpf-1.13

CXX = g++

INC += -I$(WIGXJPF_DIR)/inc
ifdef BOOST_ROOT
INC += -I$(BOOST_ROOT)/include
endif

CXXFLAGS += -std=c++20
CXXFLAGS += $(INC)

# optimization / debugging options:
CXXFLAGS += -O3
CXXFLAGS += -DNDEBUG
CXXFLAGS += -DDTU3R3_CACHE
#CXXFLAGS += -O0
#CXXFLAGS += -g
#CXXFLAGS += -fsanitize=address

LDFLAGS += -L$(WIGXJPF_DIR)/lib -lwigxjpf

# OpenMP:
CXXFLAGS += -fopenmp
LDFLAGS += -fopenmp

# long double 80-bit:
CXXFLAGS += -DHAVE_80BIT_LONG_DOUBLE

# float128 support:
#CXXFLAGS += -DHAVE_FLOAT128 -std=gnu++20
#LDFLAGS += -lquadmath
