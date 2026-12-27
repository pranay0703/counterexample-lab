#pragma once

#include <cfenv>
#include <cfloat>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <limits>
#include <map>
#include <stdexcept>
#include <vector>

#ifdef __FAST_MATH__
#error "Disable fast-math to preserve binary64 signatures"
#endif

namespace sums {

using Word = std::uint64_t;
static_assert(sizeof(double) == sizeof(Word) && std::numeric_limits<double>::is_iec559
                  && std::numeric_limits<double>::digits == 53 && FLT_EVAL_METHOD == 0,
              "This engine needs binary64 addition without excess precision");

inline Word bits(double value) {
    Word result;
    std::memcpy(&result, &value, sizeof(value));
    return result;
}

inline double value(Word raw) {
    double result;
    std::memcpy(&result, &raw, sizeof(raw));
    return result;
}

struct Observation {
    std::vector<double> x;
    double sum;
};

struct Limits {
    std::size_t states = 100'000;
    std::size_t combinations = 2'000'000;
};

struct Report {
    Word searched = 0;
    Word compatible_count = 0;
    std::size_t states = 0;
    std::size_t combinations = 0;
    std::size_t root_signatures = 0;
    // A replayable expression. Nonnegative tokens index leaves, -1 adds two values.
    std::vector<int> postfix;
    std::vector<Word> prefix_matches;
};

namespace detail {

using Signature = std::vector<Word>;

struct Node {
    Word count;
    int leaf;
    const Node* left;
    const Node* right;
};

inline void expand(const Node& node, std::vector<int>& out) {
    if (node.left) {
        expand(*node.left, out);
        expand(*node.right, out);
    }
    out.push_back(node.leaf);
}

inline void accumulate(Word& dst, Word a, Word b = 1) {
    if (b && a > (std::numeric_limits<Word>::max() - dst) / b)
        throw std::overflow_error("tree count exceeded uint64");
    dst += a * b;
}

inline void validate(const std::vector<Observation>& panel) {
    if (panel.empty() || panel.size() > 32)
        throw std::invalid_argument("expected 1..32 observations");
    const auto n = panel.front().x.size();
    if (n < 2 || n > 37)
        throw std::invalid_argument("expected 2..37 columns");
    for (const auto& row : panel) {
        if (row.x.size() != n || !std::isfinite(row.sum))
            throw std::invalid_argument("inconsistent width or nonfinite sum");
        for (double x : row.x)
            if (!std::isfinite(x))
                throw std::invalid_argument("nonfinite input");
    }
    volatile double tiny = std::numeric_limits<double>::denorm_min();
    if (std::fegetround() != FE_TONEAREST || bits(tiny + tiny) != 2)
        throw std::runtime_error("requires ties-to-even and gradual underflow");
}

inline void validate_targets(const std::vector<Observation>& panel,
                             const std::vector<std::vector<double>>& alternatives) {
    validate(panel);
    if (alternatives.size() > 31)
        throw std::invalid_argument("expected at most 31 additional targets");
    for (const auto& sums : alternatives) {
        if (sums.size() != panel.size())
            throw std::invalid_argument("one target per row required");
        for (double v : sums)
            if (!std::isfinite(v))
                throw std::invalid_argument("nonfinite target");
    }
}

}  // namespace detail

// Reuse every interval when several kernels processed the same input rows.
// The first report matches panel.sum. Additional targets are indexed by row.
inline std::vector<Report> count_many(const std::vector<Observation>& panel,
                                     const std::vector<std::vector<double>>& alternatives,
                                     Limits limits = {}) {
    detail::validate_targets(panel, alternatives);
    const auto n = panel.front().x.size();
    Report report;
    // Cells cover inclusive intervals. Maps keep node addresses stable, and
    // smaller cells are complete before anyone stores a pointer into them.
    using Cell = std::map<detail::Signature, detail::Node>;
    std::vector<Cell> cells(n * n);
    auto cell = [&](std::size_t first, std::size_t last) -> Cell& {
        return cells[first * n + last];
    };

    auto check_size = [&] {
        if (++report.states > limits.states)
            throw std::length_error("signature budget exceeded");
    };
    detail::Signature signature(panel.size());
    for (std::size_t i = 0; i < n; ++i) {
        for (std::size_t r = 0; r < panel.size(); ++r)
            signature[r] = bits(panel[r].x[i]);
        check_size();
        cell(i, i).emplace(signature, detail::Node{1, static_cast<int>(i), nullptr, nullptr});
    }

    for (std::size_t len = 2; len <= n; ++len) {
        for (std::size_t i = 0; i + len <= n; ++i) {
            const auto j = i + len - 1;
            Cell& target = cell(i, j);
            for (std::size_t k = i; k < j; ++k) {
                for (const auto& [a, left] : cell(i, k)) {
                    for (const auto& [b, right] : cell(k + 1, j)) {
                        if (++report.combinations > limits.combinations)
                            throw std::length_error("combination budget exceeded");
                        for (std::size_t r = 0; r < panel.size(); ++r) {
                            const double y = value(a[r]) + value(b[r]);
                            if (!std::isfinite(y))
                                throw std::overflow_error("nonfinite intermediate result");
                            signature[r] = bits(y);
                        }
                        auto [it, fresh] = target.try_emplace(
                            signature, detail::Node{0, -1, &left, &right});
                        if (fresh)
                            check_size();
                        detail::accumulate(it->second.count, left.count, right.count);
                    }
                }
            }
        }
    }
    const auto& root = cell(0, n - 1);
    report.root_signatures = root.size();
    for (const auto& entry : root)
        detail::accumulate(report.searched, entry.second.count);
    std::vector<Report> results(1 + alternatives.size(), report);
    for (std::size_t k = 0; k < results.size(); ++k) {
        for (std::size_t r = 0; r < panel.size(); ++r)
            signature[r] = bits(k == 0 ? panel[r].sum : alternatives[k - 1][r]);
        // Partition root multiplicities by the first mismatch. Suffix sums
        // then recover the count for every chronological prefix at once.
        auto& prefix = results[k].prefix_matches;
        prefix.resize(panel.size());
        for (const auto& [key, node] : root) {
            std::size_t equal = 0;
            while (equal < key.size() && key[equal] == signature[equal])
                ++equal;
            if (equal)
                detail::accumulate(prefix[equal - 1], node.count);
        }
        for (std::size_t end = prefix.size() - 1; end; --end)
            detail::accumulate(prefix[end - 1], prefix[end]);
        if (auto match = root.find(signature); match != root.end()) {
            results[k].compatible_count = match->second.count;
            detail::expand(match->second, results[k].postfix);
        }
    }
    return results;
}

inline Report count(const std::vector<Observation>& panel, Limits limits = {}) {
    return count_many(panel, {}, limits).front();
}

}  // namespace sums
