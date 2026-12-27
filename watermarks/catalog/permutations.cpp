// Independent exhaustive baseline for this corpus: 3 producers, 4 events each.
// Each sends data, a mark, then two further records. All values are counts.
#include <algorithm>
#include <array>
#include <iostream>
#include <string>

struct Producer {
    std::array<int, 3> end{};
    int mark{};
};

int main() {
    std::array<Producer, 3> streams{};
    for (auto &s : streams) {
        if (!(std::cin >> s.end[0] >> s.mark >> s.end[1] >> s.end[2]))
            return 1;
    }
    std::array<int, 12> order{0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2};
    std::array<int, 9> missed{};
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
            } else if (marked == 3 && streams[source].end[step - 1] <= frontier) {
                ++missed[3 * source + step - 1];
            }
        }
        ++count;
    } while (std::next_permutation(order.begin(), order.end()));
    std::cout << count;
    for (int x : missed)
        std::cout << ' ' << x;
    std::cout << '\n';
}
