#pragma once

#include "intervals.hpp"

#include <algorithm>
#include <array>
#include <numeric>

namespace sums::ranks {

// For short, many-row panels, a dense array per interval can be smaller
// than a map of high-dimensional signatures. A rank is stable across rows.
constexpr std::size_t max_width = 12;

struct Slice {
    std::size_t offset, size;
};

class Layout {
    std::array<std::array<Slice, max_width + 1>, max_width> cells{};
    std::vector<double> scratch;
    std::size_t width;

  public:
    explicit Layout(std::size_t n) : width(n) {
        if (n < 2 || n > max_width)
            throw std::invalid_argument("rank mode requires 2..12 columns");
        std::array<std::size_t, max_width + 1> counts{};
        counts[1] = 1;
        std::size_t end = 0;
        for (std::size_t len = 1; len <= n; ++len) {
            for (std::size_t l = 1; l < len; ++l)
                counts[len] += counts[l] * counts[len - l];
            for (std::size_t start = 0; start + len <= n; ++start) {
                cells[start][len] = {end, counts[len]};
                end += counts[len];
            }
        }
        scratch.resize(end);
    }

    std::size_t trees() const { return cells[0][width].size; }

    const double* evaluate(const Observation& row) {
        if (row.x.size() != width)
            throw std::invalid_argument("width mismatch");
        bool overflow_possible = false;
        for (std::size_t i = 0; i < width; ++i) {
            scratch[i] = row.x[i];
            overflow_possible |= std::abs(row.x[i]) >= std::numeric_limits<double>::max() / 32;
        }
        auto* out = scratch.data() + width;
        for (std::size_t len = 2; len <= width; ++len)
            for (std::size_t i = 0; i + len <= width; ++i)
                for (std::size_t l = 1; l < len; ++l) {
                    const auto a = cells[i][l], b = cells[i + l][len - l];
                    for (std::size_t left = 0; left < a.size; ++left) {
                        const double x = scratch[a.offset + left];
                        for (std::size_t right = 0; right < b.size; ++right)
                            *out++ = x + scratch[b.offset + right];
                    }
                }
        // With < 12/32 of DBL_MAX total absolute magnitude, even 11
        // consecutive roundings cannot overflow. Check all other cases.
        if (overflow_possible)
            for (double x : scratch)
                if (!std::isfinite(x))
                    throw std::overflow_error("nonfinite intermediate result");
        return scratch.data() + cells[0][width].offset;
    }

    void decode(std::size_t start, std::size_t len, std::size_t rank, std::vector<int>& out) const {
        if (len == 1) {
            out.push_back(static_cast<int>(start));
            return;
        }
        for (std::size_t l = 1; l < len; ++l) {
            const auto a = cells[start][l], b = cells[start + l][len - l];
            if (rank < a.size * b.size) {
                decode(start, l, rank / b.size, out);
                decode(start + l, len - l, rank % b.size, out);
                out.push_back(-1);
                return;
            }
            rank -= a.size * b.size;
        }
        throw std::logic_error("invalid tree rank");
    }
};

inline std::vector<Report> count(const std::vector<Observation>& panel,
                                 const std::vector<std::vector<double>>& alternatives) {
    detail::validate_targets(panel, alternatives);
    const auto n = panel.front().x.size();
    Layout layout(n);
    std::vector<Report> reports(1 + alternatives.size());
    std::vector<std::vector<std::uint16_t>> active(reports.size());
    // Catalan(11) = 58,786. A 16-bit rank suffices for every accepted width.
    for (auto& ranks : active) {
        ranks.resize(layout.trees());
        std::iota(ranks.begin(), ranks.end(), 0);
    }
    for (std::size_t i = 0; i < panel.size(); ++i) {
        const double* values = layout.evaluate(panel[i]);
        for (std::size_t k = 0; k < reports.size(); ++k) {
            const Word wanted = bits(k ? alternatives[k - 1][i] : panel[i].sum);
            auto& ranks = active[k];
            std::size_t matches = 0;
            // Stable in-place filtering costs one comparison per surviving
            // rank. The first survivor decodes directly to a scalar witness.
            for (auto rank : ranks) {
                ranks[matches] = rank;
                matches += bits(values[rank]) == wanted;
            }
            ranks.resize(matches);
            reports[k].prefix_matches.push_back(matches);
        }
    }
    for (std::size_t k = 0; k < reports.size(); ++k) {
        auto& report = reports[k];
        report.searched = layout.trees();
        report.compatible_count = active[k].size();
        if (!active[k].empty())
            layout.decode(0, n, active[k].front(), report.postfix);
    }
    return reports;
}

} // namespace sums::ranks
