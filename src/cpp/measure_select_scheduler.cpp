#include <chrono>
#include <optional>

#include "allocator/allocator.hpp"
#include "scheduler/doubleTimeSlice.hpp"
#include "scheduler/scheduleResultValidator.hpp"

template <typename Result>
void measure_scheduler(Problem& problem, const std::string& factory) {
  constexpr std::array coefficients{0.001, 0.01, 0.1, 1.0};
  std::vector<DoubleTimeSliceScheduler> candidates;
  candidates.reserve(coefficients.size());
  for (double coefficient : coefficients) {
    Allocator().allocate(problem, factory, "SA", 1, coefficient, 1000000);
    candidates.emplace_back(problem);
  }

  std::chrono::duration<double> elapsed_total{};
  for (auto& scheduler : candidates) {
    const auto start = std::chrono::steady_clock::now();
    auto result = scheduler.look_ahead_schedule<CareKinkParity, Result>();
    const auto elapsed = std::chrono::steady_clock::now() - start;

    elapsed_total += elapsed;
    ScheduleResultValidator(result, CareKinkParity).validate_all();
  }

  std::cout << std::setprecision(std::numeric_limits<double>::max_digits10)
            << elapsed_total.count() << '\n';
}

int main(int argc, char* argv[]) {
  if (argc != 4) {
    std::cerr << "Usage: " << argv[0] << " INPUT FACTORY MSF_PREP_TIME\n";
    return 1;
  }

  try {
    const std::string factory = argv[2];
    if (factory != "outer" && factory != "inner") {
      throw std::invalid_argument("FACTORY must be outer or inner");
    }

    const std::string prep_time_arg = argv[3];
    std::size_t parsed;
    const int msf_prep_time = std::stoi(prep_time_arg, &parsed);
    if (parsed != prep_time_arg.size() || msf_prep_time < 0) {
      throw std::invalid_argument(
          "MSF_PREP_TIME must be a nonnegative integer");
    }

    Problem problem(argv[1], msf_prep_time);
    const bool has_multibody =
        std::any_of(problem.instructions.begin(), problem.instructions.end(),
                    [](const auto& instruction) {
                      return instruction.targetIds.size() > 2;
                    });
    if (has_multibody) {
      measure_scheduler<MultiTimeSliceMultiBodyScheduleResult>(problem,
                                                               factory);
    } else {
      measure_scheduler<MultiTimeSliceScheduleResult>(problem, factory);
    }
  } catch (const std::exception& error) {
    std::cerr << error.what() << '\n';
    return 1;
  }
}
