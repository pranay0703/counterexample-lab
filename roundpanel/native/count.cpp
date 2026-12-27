#include "intervals.hpp"

#include <charconv>
#include <iostream>
#include <string>

namespace {

sums::Word read_number() {
    std::string token;
    if (!(std::cin >> token) || token.size() != 16)
        throw std::invalid_argument("expected a 16-digit hexadecimal word");
    sums::Word word;
    const char* end = token.data() + token.size();
    auto status = std::from_chars(token.data(), end, word, 16);
    if (status.ec != std::errc{} || status.ptr != end)
        throw std::invalid_argument("invalid binary64 encoding");
    return word;
}

std::vector<sums::Observation> input() {
    int rows, width;
    if (!(std::cin >> rows >> width) || rows < 1 || rows > 32 || width < 2 || width > 37)
        throw std::invalid_argument("expected 1..32 rows and 2..37 columns");
    std::vector<sums::Observation> panel(rows);
    for (auto& row : panel) {
        for (int i = 0; i < width; ++i)
            row.x.push_back(sums::value(read_number()));
        row.sum = sums::value(read_number());
    }
    return panel;
}

void emit(const sums::Report& r) {
    std::cout << "{\"searched\":" << r.searched
              << ",\"compatible_count\":" << r.compatible_count
              << ",\"states\":" << r.states
              << ",\"combinations\":" << r.combinations
              << ",\"root_signatures\":" << r.root_signatures
              << ",\"prefix_matches\":[";
    for (std::size_t i = 0; i < r.prefix_matches.size(); ++i) {
        if (i)
            std::cout << ',';
        std::cout << r.prefix_matches[i];
    }
    std::cout << "],\"postfix\":[";
    for (std::size_t i = 0; i < r.postfix.size(); ++i)
        std::cout << (i ? "," : "") << r.postfix[i];
    std::cout << "]}";
}

}  // namespace

int main(int argc, char** argv) {
    try {
        const bool batch = argc == 2 && std::string(argv[1]) == "--batch";
        if (argc != 1 && !batch)
            throw std::invalid_argument("usage: count [--batch]");
        const auto panel = input();
        int extra = 0;
        if (batch && (!(std::cin >> extra) || extra < 0 || extra > 31))
            throw std::invalid_argument("expected 0..31 additional targets");
        std::vector<std::vector<double>> targets(extra);
        for (auto& row : targets)
            for (std::size_t j = 0; j < panel.size(); ++j)
                row.push_back(sums::value(read_number()));
        std::cin >> std::ws;
        if (!std::cin.eof())
            throw std::invalid_argument("extra input after the panel");
        const auto results = sums::count_many(panel, targets);
        if (batch)
            std::cout << '[';
        for (std::size_t i = 0; i < results.size(); ++i) {
            if (i)
                std::cout << ',';
            emit(results[i]);
        }
        if (batch)
            std::cout << ']';
        std::cout << '\n';
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
