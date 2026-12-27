// Exact per-record losses for three equal-length, independent producer chains.
// A producer emits its only mark after its first record. No idle transitions.
#pragma once

#include <algorithm>
#include <array>
#include <cstdint>
#include <stdexcept>

namespace single_mark {
using Count = std::uint64_t;
constexpr int max_rows = 13; // 42!/(14!)^3 fits uint64_t. 45!/(15!)^3 does not.
struct Streams {
    int rows{};
    std::array<std::array<int, max_rows>, 3> window_end{};
    std::array<int, 3> marks{};
};
struct Losses {
    Count schedules{};
    std::array<std::array<Count, max_rows>, 3> dropped{};
};

// All methods share Pascal's triangle. The indexed path also tabulates
// shape-dependent race counts. No method caches caller inputs or frontiers.
inline constexpr auto choose = [] {
    constexpr int size = 3 * (max_rows + 1) + 1;
    std::array<std::array<Count, size>, size> c{};
    for (int n = 0; n < size; ++n) {
        c[n][0] = c[n][n] = 1;
        for (int k = 1; k < n; ++k)
            c[n][k] = c[n-1][k-1] + c[n-1][k];
    }
    return c;
}();

inline constexpr Count shuffle(int a, int b, int c) {
    return choose[a+b+c][c] * choose[a+b][a];
}

namespace detail {
// The tagged record has i local predecessors. Ignore C, count ways in
// which B has emitted zero or one records before the tag, then interleave C.
// Finally add back schedules where both B and C have yet to emit a mark.
inline constexpr Count inclusion(int n, int i, Count total) {
    Count one = 0, both = 0;
    for (int j = 0; j < 2; ++j) {
        one += choose[i+j][j] * choose[2*n-1-i-j][n-j];
        for (int k = 0; k < 2; ++k)
            both += shuffle(i,j,k) * shuffle(n-i-1,n-j,n-k);
    }
    return total + both - 2 * one * choose[3*n][n];
}

template<class Counter>
inline Losses solve(const Streams &s, Counter count) {
    if (s.rows < 1 || s.rows > max_rows)
        throw std::invalid_argument("expected 1..13 data rows per producer");
    const int n = s.rows + 1;
    Losses out{};
    out.schedules = shuffle(n,n,n);
    const int frontier = *std::min_element(s.marks.begin(),s.marks.end());
    // The first record precedes its own mark. Each later position has a
    // common multiplicity across producers by symmetry. Skip closed-form
    // evaluation altogether if no end is below the common frontier.
    for (int j = 1; j < s.rows; ++j) {
        const bool a = s.window_end[0][j] <= frontier;
        const bool b = s.window_end[1][j] <= frontier;
        const bool c = s.window_end[2][j] <= frontier;
        if (!(a || b || c)) continue;
        const Count lost = count(n,j+1,out.schedules);
        out.dropped[0][j] = a ? lost : 0;
        out.dropped[1][j] = b ? lost : 0;
        out.dropped[2][j] = c ? lost : 0;
    }
    return out;
}
} // namespace detail

inline Losses losses(const Streams &s) {
    return detail::solve(s,detail::inclusion);
}

// Shape constants only. No marks, window boundaries or record outcomes
// from the caller are cached. Position zero precedes its own mark.
namespace detail {
inline constexpr auto multiplicity = [] {
    std::array<std::array<Count, max_rows>, max_rows+1> a{};
    for (int rows=1; rows<=max_rows; ++rows) {
        const int n = rows+1;
        a[rows][0] = shuffle(n,n,n);
        for (int j=1; j<rows; ++j)
            a[rows][j] = inclusion(n,j+1,a[rows][0]);
    }
    return a;
}();
} // namespace detail

inline Losses indexed(const Streams &s) {
    if (s.rows < 1 || s.rows > max_rows)
        throw std::invalid_argument("expected 1..13 data rows per producer");
    const auto &counts = detail::multiplicity[s.rows];
    const int frontier = *std::min_element(s.marks.begin(), s.marks.end());
    Losses out{};
    out.schedules = counts[0];
    for (int j=1; j<s.rows; ++j) {
        const auto n = counts[j];
        if (s.window_end[0][j] <= frontier) out.dropped[0][j] = n;
        if (s.window_end[1][j] <= frontier) out.dropped[1][j] = n;
        if (s.window_end[2][j] <= frontier) out.dropped[2][j] = n;
    }
    return out;
}
} // namespace single_mark
