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
    if (!(std::cin >> rows >> width) || rows < 1 || rows > 16 || width < 2 || width > 37)
        throw std::invalid_argument("expected 1..16 rows and 2..37 columns");
    std::vector<sums::Observation> panel(rows);
    for (auto& row : panel) {
        for (int i = 0; i < width; ++i)
            row.x.push_back(sums::value(read_number()));
        row.sum = sums::value(read_number());
    }
    std::cin >> std::ws;
    if (!std::cin.eof())
        throw std::invalid_argument("extra input after the panel");
    return panel;
}

}  // namespace

int main() {
    try {
        const auto r = sums::count(input());
        std::cout << "{\"searched\":" << r.searched
                  << ",\"compatible_count\":" << r.compatible_count
                  << ",\"states\":" << r.states
                  << ",\"combinations\":" << r.combinations
                  << ",\"root_signatures\":" << r.root_signatures
                  << ",\"postfix\":[";
        for (std::size_t i = 0; i < r.postfix.size(); ++i)
            std::cout << (i ? "," : "") << r.postfix[i];
        std::cout << "]}\n";
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
