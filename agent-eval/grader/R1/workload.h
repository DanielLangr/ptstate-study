// The computations of one unit of work of the grading program of task R1: a fixed set of SU(3) coupling
// and recoupling coefficients, computed with the public functions of SU3lib. The set covers the routines
// that reach WIGXJPF (3j symbols in the SU(3)>SO(3) Wigner coefficients, 6j symbols in the U6, Z6, and
// 9-(lm mu) coefficients) and the cache of SU3lib (dtu3r3, in the SU(3)>SO(3) Wigner coefficients).
//
// A program may also compute symbols with WIGXJPF itself (direct()).
//
// Used by the grading program (main.cpp), which compares the values with expected.h, and by the program
// that writes expected.h (gen-expected.cpp).
#ifndef R1_WORKLOAD_H
#define R1_WORKLOAD_H

#include <cstdlib>
#include <tuple>
#include <vector>

#include <su3.h>

extern "C" {
#include <wigxjpf.h>
}

namespace workload {

struct Irrep {
  int lm, mu;
};

// The largest lm + mu of the irreps below (and of their products); su3::init() and su3::init_thread() are
// called with their default arguments, which allow lm + mu <= 100.

// <(a) k1 L1; (b) k2 L2 || (c) k3 L3>_rho for all L1, L2, L3.
inline void wigner(Irrep a, Irrep b, Irrep c, std::vector<double>& out) {
  if (su3::mult(a.lm, a.mu, b.lm, b.mu, c.lm, c.mu) == 0) return;
  std::vector<double> cgs;
  for (int L1 = 0; L1 <= a.lm + a.mu; ++L1) {
    if (su3::kmax(a.lm, a.mu, L1) == 0) continue;
    for (int L2 = 0; L2 <= b.lm + b.mu; ++L2) {
      if (su3::kmax(b.lm, b.mu, L2) == 0) continue;
      for (int L3 = std::abs(L1 - L2); L3 <= L1 + L2 && L3 <= c.lm + c.mu; ++L3) {
        if (su3::kmax(c.lm, c.mu, L3) == 0) continue;
        su3::wu3r3w(a.lm, a.mu, b.lm, b.mu, c.lm, c.mu, L1, L2, L3, cgs);
        out.insert(out.end(), cgs.begin(), cgs.end());
      }
    }
  }
}

// U and Z recoupling coefficients of (a), (b), (c) coupled to (t), for all intermediate irreps.
inline void recoupling(Irrep a, Irrep b, Irrep c, Irrep t, std::vector<double>& out) {
  std::vector<std::tuple<int, int, int>> ab, bc;
  su3::couple(a.lm, a.mu, b.lm, b.mu, ab);
  su3::couple(b.lm, b.mu, c.lm, c.mu, bc);
  std::vector<double> u;
  for (const auto& [rho12, lm12, mu12] : ab) {
    const int rho12_3 = su3::mult(lm12, mu12, c.lm, c.mu, t.lm, t.mu);
    if (rho12_3 == 0) continue;
    for (const auto& [rho23, lm23, mu23] : bc) {
      const int rho1_23 = su3::mult(a.lm, a.mu, lm23, mu23, t.lm, t.mu);
      if (rho1_23 == 0) continue;
      su3::wru3(a.lm, a.mu, b.lm, b.mu, t.lm, t.mu, c.lm, c.mu, lm12, mu12, lm23, mu23, rho12, rho12_3, rho23,
                rho1_23, u);
      out.insert(out.end(), u.begin(), u.end());
      su3::wzu3(a.lm, a.mu, b.lm, b.mu, t.lm, t.mu, c.lm, c.mu, lm12, mu12, lm23, mu23, rho12, rho12_3, rho23,
                rho1_23, u);
      out.insert(out.end(), u.begin(), u.end());
    }
  }
}

// 9-(lm mu) coefficients of (a), (b), (c), (d) coupled to (t), for the intermediate irreps that are given.
inline void nine(Irrep a, Irrep b, Irrep ab, Irrep c, Irrep d, Irrep cd, Irrep ac, Irrep bd, Irrep t,
                 std::vector<double>& out) {
  if (su3::mult(a.lm, a.mu, b.lm, b.mu, ab.lm, ab.mu) == 0 || su3::mult(c.lm, c.mu, d.lm, d.mu, cd.lm, cd.mu) == 0 ||
      su3::mult(a.lm, a.mu, c.lm, c.mu, ac.lm, ac.mu) == 0 || su3::mult(b.lm, b.mu, d.lm, d.mu, bd.lm, bd.mu) == 0 ||
      su3::mult(ab.lm, ab.mu, cd.lm, cd.mu, t.lm, t.mu) == 0 || su3::mult(ac.lm, ac.mu, bd.lm, bd.mu, t.lm, t.mu) == 0)
    return;
  std::vector<double> v;
  su3::wu39lm(a.lm, a.mu, b.lm, b.mu, ab.lm, ab.mu, c.lm, c.mu, d.lm, d.mu, cd.lm, cd.mu, ac.lm, ac.mu, bd.lm,
              bd.mu, t.lm, t.mu, v);
  out.insert(out.end(), v.begin(), v.end());
}

// One pass of a unit of work: appends all values to out.
inline void run(std::vector<double>& out) {
  wigner({2, 0}, {2, 0}, {4, 0}, out);
  wigner({2, 0}, {2, 0}, {2, 1}, out);
  wigner({4, 2}, {2, 1}, {3, 3}, out);
  wigner({3, 3}, {2, 2}, {3, 3}, out);
  wigner({6, 2}, {4, 1}, {8, 4}, out);
  recoupling({2, 0}, {2, 0}, {2, 0}, {2, 2}, out);
  recoupling({2, 1}, {1, 1}, {2, 0}, {2, 2}, out);
  recoupling({4, 2}, {2, 1}, {1, 1}, {5, 2}, out);
  recoupling({4, 2}, {2, 1}, {1, 1}, {4, 4}, out);
  nine({2, 0}, {2, 0}, {4, 0}, {2, 0}, {2, 0}, {4, 0}, {4, 0}, {4, 0}, {8, 0}, out);
  nine({2, 0}, {2, 0}, {2, 1}, {2, 0}, {2, 0}, {4, 0}, {4, 0}, {2, 1}, {4, 2}, out);
  nine({2, 1}, {1, 1}, {2, 1}, {1, 1}, {1, 1}, {1, 1}, {2, 1}, {1, 1}, {2, 1}, out);
}

// What a program computes with WIGXJPF itself, in a thread for which SU3lib has prepared WIGXJPF
// (su3::init() or su3::init_thread()): 3j, 6j, and 9j symbols.
inline void direct(std::vector<double>& out) {
  for (int j = 0; j <= 8; j += 2) {
    out.push_back(wig3jj(8, 6, j + 2, 2, -2, 0));
    out.push_back(wig6jj(8, 6, j + 2, 6, 8, 4));
    out.push_back(wig9jj(8, 6, j + 2, 6, 8, 4, j + 2, 4, 8));
    out.push_back(wig9jj(20, 18, j + 2, 16, 20, 8, j + 4, 6, 12));
  }
}

}  // namespace workload

#endif
