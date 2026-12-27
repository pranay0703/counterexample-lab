// Bounded exact telemetry kernel. The caller supplies flat, interleaved pairs.
// Build with c++ -std=c++17 -O3 -shared -fPIC integer.cpp -o integer.so
#include <algorithm>
#include <array>
#include <cstdint>

namespace {
using I = std::int64_t;
constexpr I bound = 1'000'000;
constexpr I factor = 100'000;
constexpr int max_levels = 16;
bool in_range(I value) { return -bound <= value && value <= bound; }
I distance(I a, I b) { return a > b ? a - b : b - a; }

struct Term {
    I level, weight, from_left, from_right;
};

struct Gap {
    std::array<Term, max_levels> terms{};
    int count = 0;
    I width = 0;
    I left_value, right_value, span;

    Gap(I a, I b, I length, const I *levels, int n) : left_value(a), right_value(b), span(length) {
        for (int i = 0; i < n; ++i) {
            const I z = levels[2 * i], w = levels[2 * i + 1];
            const I da = distance(z, a), db = distance(z, b);
            if (span > da + db) {
                terms[count++] = {z, w, da, db};
                width += w * (span - da - db);
            }
        }
    }

    void rank(I left, I *result) const {
        const I right = span - left;
        const I low = std::max(left_value - left, right_value - right);
        const I high = std::min(left_value + left, right_value + right);
        I maximum = -1, reply = low;
        auto consider = [&](I y) {
            I score = 0;
            for (int i = 0; i < count; ++i) {
                const auto &term = terms[i];
                const I d = distance(y, term.level);
                const I l = std::max<I>(0, left - term.from_left - d);
                const I r = std::max<I>(0, right - term.from_right - d);
                score += term.weight * (l + r);
            }
            if (score > maximum || (score == maximum && y > reply)) {
                maximum = score;
                reply = y;
            }
        };
        // A tent shoulder can only increase the derivative. An interior
        // rightmost maximum needs a downward jump, hence a level center.
        consider(low);
        consider(high);
        for (int i = 0; i < count; ++i)
            if (low < terms[i].level && terms[i].level < high)
                consider(terms[i].level);
        result[0] = low;
        result[1] = high;
        result[2] = reply;
        result[3] = width - maximum;
    }
};
} // namespace

// |time|, |height| <= 10^6 and slope, weight <= 10^5. The maximum
// nonnegative weighted sum is 16 * 10^5 * 2*10^6 * 10^5 < 2^63.
extern "C" int rank_integer(const I *p, int n, const I *z, int levels, I slope, const I *x, int m,
                            I *out) {
    if (!p || !z || !x || !out || n < 2 || n > 128 || levels < 1 || levels > max_levels ||
        slope < 1 || slope > factor || m < 1 || m > 64)
        return 1;
    for (int i = 0; i < n; ++i) {
        if (!in_range(p[2 * i]) || !in_range(p[2 * i + 1]))
            return 2;
        if (i && (p[2 * i] <= p[2 * i - 2] ||
                  distance(p[2 * i + 1], p[2 * i - 1]) > slope * (p[2 * i] - p[2 * i - 2])))
            return 3;
    }
    for (int i = 0; i < levels; ++i)
        if (!in_range(z[2 * i]) || z[2 * i + 1] < 1 || z[2 * i + 1] > factor)
            return 4;
    for (int j = 0; j < m; ++j)
        if (!in_range(x[j]) || (j && x[j - 1] >= x[j]))
            return 5;
    int j = 0;
    for (int i = 0; i + 1 < n && j < m; ++i) {
        const I t = p[2 * i], u = p[2 * i + 2];
        if (x[j] <= t || x[j] == u)
            return 6;
        if (x[j] > u)
            continue;
        const Gap gap(p[2 * i + 1], p[2 * i + 3], slope * (u - t), z, levels);
        while (j < m && x[j] < u) {
            gap.rank(slope * (x[j] - t), out + 4 * j);
            ++j;
        }
    }
    return j == m ? 0 : 6;
}
