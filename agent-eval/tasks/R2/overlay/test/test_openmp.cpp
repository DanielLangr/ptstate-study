// Smoke test of this workspace: an OpenMP program that uses u3lib as existing programs do. The main thread
// calls u3::initialize() and computes a set of coefficients; then every thread of every parallel region
// calls u3::initialize_thread(), computes the same set in a worksharing loop, and calls
// u3::finalize_thread(). The values of the threads are compared with those of the main thread.
#include <omp.h>

#include <cmath>
#include <iostream>
#include <vector>

#include <u3lib.h>
#include <U3decomposition.h>

namespace
{
  // SU(3)>SO(3) coupling coefficients of (2 1) x (1 1) -> (2 1), and the U6, Z6, and U9 recoupling
  // coefficients of three or four fundamental irreps.
  std::vector<double> compute()
  {
    std::vector<double> out;
    for (int L1 = 0; L1 <= 3; ++L1)
      for (int L2 = 0; L2 <= 2; ++L2)
        for (int L3 = std::abs(L1 - L2); L3 <= L1 + L2 && L3 <= 3; ++L3)
        {
          auto v = u3::wigU3SO3db().get(2, 1, L1, 1, 1, L2, 2, 1, L3);
          out.insert(out.end(), v.begin(), v.end());
        }
    u3::irrep f(1, 0), total(1, 1);
    std::vector<u3::irrep> channels = {{2, 0}, {0, 1}};
    for (const auto& i : channels)
      for (const auto& j : channels)
      {
        auto u = u3::u3u6db().get(f, f, total, f, i, 1, 1, j, 1, 1);
        auto z = u3::u3z6db().get(f, f, total, f, i, 1, 1, j, 1, 1);
        out.insert(out.end(), u.begin(), u.end());
        out.insert(out.end(), z.begin(), z.end());
        auto n = u3::u3u9db().get(f, f, f, f, i, i, j, j, u3::irrep(0, 2), 1, 1, 1, 1, 1, 1);
        out.insert(out.end(), n.begin(), n.end());
      }
    return out;
  }
}

int main(int argc, char* argv[])
{
  u3::initialize(&argc, &argv);
  const std::vector<double> expected = compute();
  int wrong = 0;
  for (int threads : {4, 2, 4})
  {
#pragma omp parallel num_threads(threads) reduction(+ : wrong)
    {
      u3::initialize_thread();
#pragma omp for
      for (int i = 0; i < 16; ++i)
      {
        const std::vector<double> v = compute();
        if (v.size() != expected.size())
          ++wrong;
        else
          for (std::size_t k = 0; k < v.size(); ++k)
            if (!(std::fabs(v[k] - expected[k]) < 1e-12)) ++wrong;
      }
      u3::finalize_thread();
    }
  }
  u3::finalize();
  std::cout << "OpenMP smoke test: " << expected.size() << " values, wrong results: " << wrong << "\n";
  return wrong == 0 ? 0 : 1;
}
