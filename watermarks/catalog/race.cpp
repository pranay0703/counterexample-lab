// Use the same caller, branch pruning, input layout and output for each kernel.
#include "one_mark.hpp"

#include <chrono>
#include <cstdio>
#include <cstring>
#include <vector>

using namespace single_mark;

namespace {
// The original positive sum, now using binomial products rather than
// factorial division. This works beyond the previous six-step limit.
Count positive(int n, int i, Count) {
    Count lost = 0;
    for (int a=2; a<=n; ++a)
        for (int b=2; b<=n; ++b)
            lost += shuffle(i,a,b) * shuffle(n-1-i,n-a,n-b);
    return lost;
}

using Algorithm = Losses (*)(const Streams &);

Losses reference(const Streams &s) {
    return detail::solve(s,positive);
}

using Clock = std::chrono::steady_clock;

// The caller uses a volatile function pointer to prevent elimination of
// repeated invocations. Each routine receives one stream tuple per call.
long long measure(Algorithm fn, const std::vector<Streams> &batch, int count) {
    Algorithm volatile selected = fn;
    const auto start = Clock::now();
    for (int k=0; k<count; ++k)
        for (const auto &s : batch) {
            const auto output = selected(s);
            // An opaque call above may have observable side effects. Observe
            // the result as well to make the data dependency explicit.
            if (!output.schedules) throw std::runtime_error("zero schedules");
        }
    return std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now()-start).count();
}

bool read(Streams &s) {
    if (std::scanf("%d",&s.rows)!=1 || s.rows<1 || s.rows>max_rows) return false;
    for (int k=0; k<3; ++k) {
        if (std::scanf("%d%d",&s.window_end[k][0],&s.marks[k])!=2) return false;
        for (int j=1; j<s.rows; ++j)
            if (std::scanf("%d",&s.window_end[k][j])!=1) return false;
    }
    return true;
}

void write(const Losses &r, int rows) {
    std::printf("%llu",static_cast<unsigned long long>(r.schedules));
    for (const auto &row : r.dropped)
        for (int j=0; j<rows; ++j)
            std::printf(" %llu",static_cast<unsigned long long>(row[j]));
    std::printf("\n");
}
} // namespace

int main(int argc, char **argv) {
    if (argc != 2) return 1;
    int size{};
    if (std::scanf("%d",&size)!=1 || size<1 || size>256) return 1;
    std::vector<Streams> batch(size);
    for (auto &s : batch)
        if (!read(s)) return 1;
    if (!std::strcmp(argv[1],"time")) {
        for (const auto &s : batch) {
            const auto a=losses(s), b=reference(s);
            if (a.schedules!=b.schedules || a.dropped!=b.dropped) return 2;
        }
        const int loops = 100000/size;
        for (int i=0; i<=16; ++i) {
            const auto first = measure(i%2 ? reference : losses, batch, loops);
            const auto second = measure(i%2 ? losses : reference, batch, loops);
            if (i) std::printf("%d %lld %lld\n",loops,i%2 ? second : first,i%2 ? first : second);
        }
        return 0;
    }
    Algorithm fn = !std::strcmp(argv[1],"positive") ? reference :
                   !std::strcmp(argv[1],"losses") ? losses : nullptr;
    if (!fn) return 1;
    for (const auto &s : batch) write(fn(s),s.rows);
    return 0;
}
