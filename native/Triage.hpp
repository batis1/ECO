#pragma once
#include <cstddef>
#include <cstdint>
#include <vector>
#include <map>

namespace clp_s {
struct Bound {
    uint32_t event, lo, hi, min_size;
};
struct Estimate {
    double ratio;      // Dense scan cost divided by indexed cost per candidate.
    double offset;     // Fixed indexed cost relative to dense, in candidate units.
};
enum class Plan { Dense, Index, Adaptive, Packed, Block, Hybrid, TileScan, TileBlock, Local };
struct Answer {
    uint64_t count;
    uint32_t candidates;
    char method;
};

class TriageIndex {
    friend class ArchiveReader;
    struct Posting {
        std::vector<uint32_t> rows;
        std::vector<uint32_t> lengths;
        struct Range { uint32_t min, max; };
        std::vector<Range> bounds;
        struct Tile {
            uint32_t min{UINT32_MAX},max{},max_of_mins{},min_of_maxes{UINT32_MAX};
        };
        std::vector<Tile> tiles;
        uint32_t smallest{UINT32_MAX};
        uint32_t largest{};
    };
    static constexpr size_t block=256;
    static constexpr size_t group=32;
    std::map<uint32_t,Posting> postings;
    std::vector<uint32_t> events, sizes;
    bool ready{};
public:
    explicit TriageIndex(uint32_t count);
    void finish();
    [[nodiscard]] auto bytes() const -> uint64_t;
    [[nodiscard]] auto count(Bound q, Plan plan, Estimate cost) const -> Answer;
};
}
