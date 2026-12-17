# Configuration of u3lib for this environment. It takes the place of the file that `make config` writes
# (see README.md), which would download and build the dependencies: GCC with OpenMP, the dependencies in
# third_party/, and the Boost headers of the system.
CXX := g++
CXXFLAGS := -std=c++20 -O3
LDFLAGS :=
USE_WIGNERNJ := 1
WIGNERNJ_DIR := $(U3LIB_ROOT)/third_party/libwignernj-0.7.0
NULLSPACE_SOLVER := qr
EIGEN_DIR := $(U3LIB_ROOT)/third_party/eigen-3.4.0
USE_OPENMP := 1
OMP_CXXFLAGS := -fopenmp
OMP_LDFLAGS := -fopenmp
