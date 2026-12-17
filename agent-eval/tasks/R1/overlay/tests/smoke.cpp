// Smoke test: an OpenMP program that uses SU3lib as existing programs do. Every thread of every parallel
// region calls su3::init_thread(), computes in a worksharing loop, and calls su3::finalize_thread(). The
// computed coefficients are compared with known values.
#include <omp.h>

#include <cmath>
#include <cstdio>
#include <initializer_list>
#include <vector>

#include <su3.h>

namespace {

bool same(const std::vector<double>& computed, std::initializer_list<double> expected) {
   if (computed.size() != expected.size()) return false;
   std::size_t i = 0;
   for (double e : expected)
      if (!(std::fabs(computed[i++] - e) < 1e-12)) return false;
   return true;
}

// Number of wrong results of one round of computations.
int compute() {
   int wrong = 0;
   std::vector<double> v;

   // SU(3)>SO(3) Wigner coefficients <(lm1 mu1) k1 L1; (lm2 mu2) k2 L2 || (lm3 mu3) k3 L3>_rho
   su3::wu3r3w(2, 0, 2, 0, 4, 0, 2, 2, 4, v);
   wrong += !same(v, {1.0});
   su3::wu3r3w(4, 2, 2, 1, 3, 3, 3, 2, 4, v);
   wrong += !same(v, {-0.162785860453956, -0.165620769240459, 0.175392331037762, -0.110873057323501});

   // U6 and Z6 recoupling coefficients of (2 0) (2 0) (2 0) coupled to (4 1), with (4 0) and (2 1)
   const int rho12 = su3::mult(2, 0, 2, 0, 4, 0), rho12_3 = su3::mult(4, 0, 2, 0, 4, 1);
   const int rho23 = su3::mult(2, 0, 2, 0, 2, 1), rho1_23 = su3::mult(2, 0, 2, 1, 4, 1);
   su3::wru3(2, 0, 2, 0, 4, 1, 2, 0, 4, 0, 2, 1, rho12, rho12_3, rho23, rho1_23, v);
   wrong += !same(v, {0.866025403784439});
   su3::wzu3(2, 0, 2, 0, 4, 1, 2, 0, 4, 0, 2, 1, rho12, rho12_3, rho23, rho1_23, v);
   wrong += !same(v, {0.866025403784439});
   return wrong;
}

}  // namespace

int main() {
   int wrong = 0;
   for (int threads : {4, 2, 4}) {
#pragma omp parallel num_threads(threads) reduction(+ : wrong)
      {
         su3::init_thread();
#pragma omp for
         for (int i = 0; i < 16; ++i) wrong += compute();
         su3::finalize_thread();
      }
   }
   std::printf("wrong results: %d\n", wrong);
   return wrong == 0 ? 0 : 1;
}
