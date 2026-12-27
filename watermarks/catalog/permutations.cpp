// Independent exhaustive baseline for this corpus: 3 producers, 2 to 6 actions each.
// Each sends data, a mark, then zero or more records. All values are counts.
#include <algorithm>
#include <array>
#include <iostream>
#include <string>

template <int N> struct Producer {
    std::array<int, N> end{};
    int mark{};
};

template <int N> int enumerate() {
    std::array<Producer<N>, 3> streams{};
    for (auto &s : streams) {
        if (!(std::cin >> s.end[0] >> s.mark))
            return 1;
        for (int j = 1; j < N; j++)
            if (!(std::cin >> s.end[j]))
                return 1;
    }
    std::array<int, 3 * (N + 1)> order{};
    for (int i = 0; i < 3 * (N + 1); i++)
        order[i] = i / (N + 1);
    std::array<int, N * 3> missed{};
    unsigned count = 0;
    // There is one mark per source, so no window closes before the
    // last mark arrives, and the frontier never moves again.
    const int frontier = std::min({streams[0].mark, streams[1].mark, streams[2].mark});
    do {
        int marked = 0;
        std::array<int, 3> cursors{};
        for (int source : order) {
            const int step = cursors[source]++;
            if (step == 1) {
                ++marked;
            } else if (step > 1 && marked == 3 && streams[source].end[step - 1] <= frontier) {
                ++missed[N * source + step - 1];
            }
        }
        ++count;
    } while (std::next_permutation(order.begin(), order.end()));
    std::cout << count;
    for (int x : missed)
        std::cout << ' ' << x;
    std::cout << '\n';

    return 0;
}
int main(int argc, char **argv) {
    std::string rows = argc == 1 ? "3" : argv[1];
    if (rows == "1")
        return enumerate<1>();
    if (rows == "2")
        return enumerate<2>();
    if (rows == "3")
        return enumerate<3>();
    if (rows == "4")
        return enumerate<4>();
    if (rows == "5")
        return enumerate<5>();
    return 1;
}
