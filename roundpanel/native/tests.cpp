#include "ranks.hpp"

#include <iostream>

namespace {

void check(bool ok) {
    if (!ok)
        throw std::runtime_error("check failed");
}

template <typename Error, typename Work>
void rejects(Work run) {
    try {
        run();
    } catch (const Error&) {
        return;
    }
    throw std::runtime_error("expected rejection");
}

void replay(const sums::Report& report, const sums::Observation& row) {
    std::vector<double> stack;
    int leaf = 0;
    for (int token : report.postfix) {
        if (token == -1) {
            check(stack.size() >= 2);
            double rhs = stack.back();
            stack.pop_back();
            stack.back() += rhs;
        } else {
            check(token == leaf++);
            stack.push_back(row.x.at(token));
        }
    }
    check(leaf == static_cast<int>(row.x.size()));
    check(stack.size() == 1 && sums::bits(stack.back()) == sums::bits(row.sum));
}

}  // namespace

int main() {
    const double h = 0x1p54;
    const std::vector<sums::Observation> demo = {
        {{1e16, -1e16, 1, 1, 1}, 3}, {{1, 2, 3, 4, 5}, 15}};
    const auto result = sums::count(demo);
    check(result.searched == 14 && result.compatible_count == 6);
    for (const auto& row : demo)
        replay(result, row);

    const auto multiple = sums::count_many(demo, {{0, 15}, {3, 15}, {3, 17}});
    check(multiple.size() == 4);
    for (std::size_t i = 0; i < multiple.size(); ++i) {
        auto same = demo;
        if (i == 1)
            same[0].sum = 0;
        if (i == 3)
            same[1].sum = 17;
        const auto single = sums::count(same);
        check(multiple[i].compatible_count == single.compatible_count);
        check(multiple[i].postfix == single.postfix);
        check(multiple[i].combinations == result.combinations);
    }
    rejects<std::invalid_argument>([&] { sums::count_many(demo, {{2}}); });
    rejects<std::invalid_argument>([&] { sums::count_many(demo, {{2, NAN}}); });
    const auto signed_zero = sums::count_many({{{-0.0, -0.0}, 0.0}}, {{-0.0}});
    check(signed_zero[0].compatible_count == 0 && signed_zero[1].compatible_count == 1);

    const auto zeros = sums::ranks::count({{{-0.0, -0.0}, 0.0}}, {{-0.0}});
    check(zeros[0].compatible_count == 0 && zeros[1].compatible_count == 1);
    std::vector<sums::Observation> dense(32, {std::vector<double>(12, 1.0), 12});
    auto many_targets = sums::ranks::count(dense,
                                             std::vector<std::vector<double>>(31,
                                                 std::vector<double>(32, 13)));
    check(many_targets[0].compatible_count == 58786);
    replay(many_targets[0], dense[0]);
    check(many_targets[31].postfix.empty() && many_targets[31].prefix_matches.back() == 0);
    rejects<std::invalid_argument>([] { sums::ranks::count({{std::vector<double>(13), 0}}, {}); });
    rejects<std::invalid_argument>([&] { sums::ranks::count(demo, {{2}}); });
    rejects<std::invalid_argument>([&] { sums::ranks::count(demo, {{1, INFINITY}}); });
    // Even after every target is eliminated, a later overflowing row invalidates the panel.
    rejects<std::overflow_error>([] {
        sums::ranks::count({{{1, 1}, 0}, {{DBL_MAX, DBL_MAX}, 0}}, {});
    });

    // Each individual row has a solution but requires a different root split.
    const sums::Observation left{{h, -h, 1}, 1}, right{{1, h, -h}, 1};
    check(sums::count({left}).compatible_count == 1);
    check(sums::count({right}).compatible_count == 1);
    const auto clash = sums::count({left, right});
    check(clash.compatible_count == 0 && clash.postfix.empty());
    check(clash.prefix_matches == std::vector<sums::Word>({1, 0}));
    std::vector<sums::Observation> long_panel(32, left);
    long_panel.back() = right;
    const auto curve = sums::count(long_panel).prefix_matches;
    check(curve.size() == 32 && curve[30] == 1 && curve.back() == 0);
    long_panel.push_back(right);
    rejects<std::invalid_argument>([&] { sums::count(long_panel); });

    check(sums::count({{{-0.0, -0.0}, -0.0}}).compatible_count == 1);
    check(sums::count({{{-0.0, -0.0}, 0.0}}).compatible_count == 0);
    check(sums::count({{{sums::value(1), sums::value(1)}, sums::value(2)}})
              .compatible_count == 1);

    const sums::Observation wide{std::vector<double>(37, 1.0), 37};
    const auto many = sums::count({wide});
    check(many.searched == 11'959'798'385'860'453'492ULL);
    check(many.searched == many.compatible_count && many.states == 703);
    check(many.root_signatures == 1 && many.combinations == 8436);
    replay(many, wide);

    rejects<std::length_error>([&] { sums::count(demo, {4, 100}); });
    rejects<std::length_error>([&] { sums::count(demo, {100, 0}); });
    rejects<std::invalid_argument>([] { sums::count({}); });
    rejects<std::invalid_argument>([&] { sums::count({left, wide}); });
    rejects<std::invalid_argument>([] { sums::count({{std::vector<double>(38), 0}}); });
    rejects<std::invalid_argument>([] { sums::count({{{0, INFINITY}, 0}}); });
    rejects<std::overflow_error>([] { sums::count({{{DBL_MAX, DBL_MAX, -DBL_MAX}, 0}}); });
    rejects<std::overflow_error>([] {
        sums::Word count = 2;
        sums::detail::accumulate(count, std::numeric_limits<sums::Word>::max() / 2, 2);
    });
    std::cout << "Interval invariants passed\n";
}
