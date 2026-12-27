// Closed-form comparator for equal-length independent chains, one mark in
// position two on each chain. Input/output matches permutations.cpp.
#include <algorithm>
#include <array>
#include <cstdint>
#include <iostream>
#include <string>

using Count = std::uint64_t;

// With at most six steps per network, even 18! fits in 64 bits.
Count shuffles(int a, int b, int c) {
    static constexpr auto factorial = [] {
        std::array<Count, 19> f{1};
        for (int i = 1; i <= 18; ++i)
            f[i] = f[i - 1] * i;
        return f;
    }();
    return factorial[a + b + c] / factorial[a] / factorial[b] / factorial[c];
}

Count afterMarks(int length, int before) {
    Count total = 0;
    // Fix how far the other producers have advanced before the tagged
    // delivery. Prefix and suffix shuffles are then independent.
    for (int a = 2; a <= length; ++a)
        for (int b = 2; b <= length; ++b)
            total += shuffles(before, a, b) *
                     shuffles(length - 1 - before, length - a, length - b);
    return total;
}

int main(int argc, char **argv) {
    if (argc != 2 || std::string(argv[1]).size() != 1)
        return 1;
    const int rows = argv[1][0] - '0';
    if (rows < 1 || rows > 5)
        return 1;
    const int length = rows + 1;
    std::array<int, 3> marks{};
    std::array<std::array<int, 5>, 3> ends{};
    for (int source = 0; source < 3; ++source) {
        if (!(std::cin >> ends[source][0] >> marks[source]))
            return 1;
        for (int i = 1; i < rows; ++i)
            if (!(std::cin >> ends[source][i]))
                return 1;
    }
    const int frontier = *std::min_element(marks.begin(), marks.end());
    std::array<Count, 5> drops{};
    // Row zero precedes its own mark and therefore cannot drop.
    for (int i = 1; i < rows; ++i)
        drops[i] = afterMarks(length, i + 1);
    std::cout << shuffles(length, length, length);
    for (const auto &network : ends)
        for (int i = 0; i < rows; ++i)
            std::cout << ' ' << (network[i] <= frontier ? drops[i] : 0);
    std::cout << '\n';
}
