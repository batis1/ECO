// Persistent exact-count driver for prepared flat Loghub archives.
#include <clp_s/ArchiveReader.hpp>
#include <clp_s/Triage.hpp>
#include <chrono>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <string>
#include <nlohmann/json.hpp>

using namespace clp_s;
using json=nlohmann::json;
using Clock=std::chrono::steady_clock;

static uint32_t numeric(json const& q,char const* key) {
    auto const& n=q.at(key);
    if (!n.is_number_unsigned() || n.get<uint64_t>()>=UINT32_MAX)
        throw std::invalid_argument("expected an unsigned integer below UINT32_MAX");
    return n.get<uint32_t>();
}

int main(int argc,char** argv) try {
    if (argc!=2) throw std::invalid_argument("usage: at-query DATASET.json");
    std::filesystem::path input{argv[1]};
    auto meta=json::parse(std::ifstream(input));
    auto root=input.parent_path()/input.stem();
    auto t=Clock::now();
    TriageIndex db{numeric(meta,"rows")};
    for (auto const& entry:meta.at("archives")) {
        auto name=entry.at("path").get<std::string>();
        if (name.empty() || name.find('/')!=std::string::npos)
            throw std::invalid_argument("expected archive filename");
        auto file=root/name;
        if (std::filesystem::file_size(file)!=entry.at("bytes").get<uint64_t>())
            throw std::runtime_error("archive length changed");
        ArchiveReader reader;
        reader.open(Path{InputSource::Filesystem,file.string()},NetworkAuthOption{});
        reader.append_triage(db);
        reader.close();
    }
    db.finish();
    std::cerr<<"Ready: "<<db.bytes()<<" array bytes; "
             <<std::chrono::duration<double>(Clock::now()-t).count()<<" s setup\n";
    std::string line;
    while (std::getline(std::cin,line)) {
        try {
            auto q=json::parse(line);
            Bound bound{numeric(q,"event"),numeric(q,"lo"),numeric(q,"hi"),numeric(q,"size")};
            auto method=q.value("plan",std::string("local"));
            Plan plan;
            if (method=="local") plan=Plan::Local;
            else if (method=="packed") plan=Plan::Packed;
            else if (method=="blocked") plan=Plan::Block;
            else if (method=="tile_scan") plan=Plan::TileScan;
            else if (method=="tile_block") plan=Plan::TileBlock;
            else throw std::invalid_argument("unknown plan");
            auto result=db.count(bound,plan,{0,0});
            std::cout<<json{{"count",result.count},{"kernel",std::string(1,result.method)},
                            {"candidates",result.candidates}}<<std::endl;
        } catch (std::exception const& e) {
            std::cout<<json{{"error",e.what()}}<<std::endl;
        }
    }
} catch (std::exception const& e) {
    std::cerr<<e.what()<<'\n';
    return 1;
}
