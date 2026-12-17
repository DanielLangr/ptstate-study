// The computations of one unit of work of the grading program of task R2: a fixed set of U(3) coupling and
// recoupling coefficients, computed with the public interface of u3lib, and SO(3) coefficients computed
// with u3lib's utils layer, as programs built on u3lib also do.
//
// The set covers the per-thread data of u3lib: the result buffers of the coefficient databases
// (u3::wigU3SO3db(), u3::u3u6db(), u3::u3z6db(), u3::u3u9db()) and the SO(3) caches (utils::cgcs(),
// utils::racahs(), utils::fanos()), behind which libwignernj computes 3j, 6j, and 9j symbols. Every pass
// reaches every database, so that every thread that runs a unit uses the result buffers; the U(3)
// coefficients are cached by u3lib for all threads, the SO(3) coefficients of so3() per thread, so that
// every thread also computes symbols with libwignernj.
//
// Used by the grading program (main.cpp), which compares the values with expected.h, and by the program
// that writes expected.h (gen-expected.cpp).
#ifndef R2_WORKLOAD_H
#define R2_WORKLOAD_H

#include <algorithm>
#include <cstdlib>
#include <vector>

#include <u3lib.h>
#include <U3decomposition.h>

namespace workload {

// <a L1; b L2 || c L3>_{k1 k2 k3 rho} for all L1, L2, L3.
inline void wigner(u3::irrep a, u3::irrep b, u3::irrep c, std::vector<double>& out) {
  if (u3::Rho(a, b, c) == 0) return;
  for (int L1 = 0; L1 <= a.lam() + a.mu(); ++L1)
    for (int L2 = 0; L2 <= b.lam() + b.mu(); ++L2)
      for (int L3 = std::abs(L1 - L2); L3 <= L1 + L2 && L3 <= c.lam() + c.mu(); ++L3) {
        const auto v = u3::wigU3SO3db().get(a.lam(), a.mu(), L1, b.lam(), b.mu(), L2, c.lam(), c.mu(), L3);
        out.insert(out.end(), v.begin(), v.end());
      }
}

// U6 and Z6 recoupling coefficients of a, b, c coupled to t, for all intermediate irreps.
inline void recoupling(u3::irrep a, u3::irrep b, u3::irrep c, u3::irrep t, std::vector<double>& out) {
  auto [ab, rab] = u3::decomposition(a, b);
  auto [bc, rbc] = u3::decomposition(b, c);
  auto [ac, rac] = u3::decomposition(a, c);
  for (std::size_t i = 0; i < ab.size(); ++i) {
    const int rAB_C = u3::Rho(ab[i], c, t);
    if (rAB_C == 0) continue;
    for (std::size_t j = 0; j < bc.size(); ++j) {
      const int rA_BC = u3::Rho(a, bc[j], t);
      if (rA_BC == 0) continue;
      const auto u = u3::u3u6db().get(a, b, t, c, ab[i], rab[i], rAB_C, bc[j], rbc[j], rA_BC);
      out.insert(out.end(), u.begin(), u.end());
    }
    for (std::size_t j = 0; j < ac.size(); ++j) {
      const int rAC_B = u3::Rho(ac[j], b, t);
      if (rAC_B == 0) continue;
      const auto z = u3::u3z6db().get(b, a, t, c, ab[i], rab[i], rAB_C, ac[j], rac[j], rAC_B);
      out.insert(out.end(), z.begin(), z.end());
    }
  }
}

// 9-(lm mu) recoupling coefficients of a, b, c, d coupled to t, for the intermediate irreps of the pairs
// (a b), (c d), (a c), (b d) that are given. A U9 block refers to the working data of the thread, valid
// until its next U9 request: it is copied at once.
inline void nine(u3::irrep a, u3::irrep b, u3::irrep c, u3::irrep d, u3::irrep t,
                 const std::vector<u3::irrep>& pairs, std::vector<double>& out) {
  for (const auto& ab : pairs)
    for (const auto& cd : pairs)
      for (const auto& ac : pairs)
        for (const auto& bd : pairs) {
          const int rAB = u3::Rho(a, b, ab), rCD = u3::Rho(c, d, cd), rABCD = u3::Rho(ab, cd, t);
          const int rAC = u3::Rho(a, c, ac), rBD = u3::Rho(b, d, bd), rACBD = u3::Rho(ac, bd, t);
          if (rAB == 0 || rCD == 0 || rABCD == 0 || rAC == 0 || rBD == 0 || rACBD == 0) continue;
          const auto v = u3::u3u9db().get(a, b, c, d, ab, cd, ac, bd, t, rAB, rCD, rABCD, rAC, rBD, rACBD);
          out.insert(out.end(), v.begin(), v.end());
        }
}

// SO(3) Clebsch-Gordan, Racah, and Fano coefficients, from the caches of the calling thread.
inline void so3(std::vector<double>& out) {
  auto& cgcs = utils::cgcs();
  auto& racahs = utils::racahs();
  auto& fanos = utils::fanos();
  for (int j = 0; j <= 8; j += 2) {
    out.push_back(cgcs.get({8, 6, j + 2, 2, -2, 0}));
    out.push_back(cgcs.get({12, 10, j + 4, 4, 2, 6}));
    out.push_back(racahs.get({8, 6, 4, 8, j + 2, 6}));
    out.push_back(racahs.get({10, 8, 6, 12, j + 4, 8}));
    out.push_back(fanos.get({8, 6, j + 2, 6, 8, 4, j + 2, 4, 8}));
    out.push_back(fanos.get({20, 18, j + 2, 16, 20, 8, j + 4, 6, 12}));
  }
}

// One pass of a unit of work: appends all values to out.
inline void run(std::vector<double>& out) {
  wigner({2, 0}, {2, 0}, {4, 0}, out);
  wigner({2, 0}, {2, 0}, {2, 1}, out);
  wigner({2, 1}, {1, 1}, {2, 1}, out);
  wigner({3, 1}, {2, 1}, {3, 2}, out);
  wigner({2, 2}, {2, 2}, {2, 2}, out);
  recoupling({2, 0}, {0, 2}, {2, 1}, {2, 1}, out);
  recoupling({1, 1}, {1, 1}, {1, 1}, {1, 1}, out);
  recoupling({2, 1}, {1, 1}, {2, 0}, {2, 2}, out);
  nine({1, 0}, {1, 0}, {1, 0}, {1, 0}, {0, 2}, {{2, 0}, {0, 1}}, out);
  nine({1, 1}, {1, 1}, {1, 1}, {1, 1}, {1, 1}, {{1, 1}, {2, 2}, {0, 0}}, out);
  so3(out);
}

}  // namespace workload

#endif
