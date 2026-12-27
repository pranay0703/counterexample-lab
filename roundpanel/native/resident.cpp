// One independent panel per call. The caller owns all storage. No report,
// operand, workspace or rank from a previous call can affect the next one.
#include "ranks.hpp"

// Input shapes: operands[rows][width], sums_by_target[targets][rows].
// Output shapes: prefixes[targets][rows], witnesses[targets][2*width-1].
// Read a witness only if the last prefix count is positive. A non-null
// return is a static error message and invalidates both output buffers.
extern "C" const char* roundpanel_ranks(std::size_t rows, std::size_t width, std::size_t targets,
                                        const double* operands, const double* sums_by_target,
                                        sums::Word* prefixes, std::int32_t* witnesses) noexcept {
    if (!operands || !sums_by_target || !prefixes || !witnesses)
        return "missing buffer";
    if (!rows || rows > 32 || width < 2 || width > sums::ranks::max_width || !targets || targets > 32)
        return "invalid rank panel dimensions";
    try {
        std::vector<sums::Observation> panel;
        panel.reserve(rows);
        for (std::size_t i = 0; i < rows; ++i) {
            const double* row = operands + i * width;
            panel.push_back({std::vector<double>(row, row + width), sums_by_target[i]});
        }
        std::vector<std::vector<double>> extra;
        extra.reserve(targets - 1);
        for (std::size_t t = 1; t < targets; ++t) {
            const double* target = sums_by_target + t * rows;
            extra.emplace_back(target, target + rows);
        }
        const auto reports = sums::ranks::count(panel, extra);
        for (std::size_t t = 0; t < targets; ++t) {
            const auto& r = reports[t];
            std::copy(r.prefix_matches.begin(), r.prefix_matches.end(), prefixes + t * rows);
            std::copy(r.postfix.begin(), r.postfix.end(), witnesses + t * (2 * width - 1));
        }
        return nullptr;
    } catch (const std::invalid_argument&) {
        return "invalid operands or targets";
    } catch (const std::overflow_error&) {
        return "nonfinite intermediate result";
    } catch (const std::runtime_error&) {
        return "requires ties-to-even and gradual underflow";
    } catch (...) {
        return "rank evaluation failed";
    }
}
