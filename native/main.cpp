#include <clp_s/ArchiveReader.hpp>
#include <clp_s/Triage.hpp>

#include <algorithm>
#include <array>
#include <chrono>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <numeric>
#include <random>
#include <sys/resource.h>
#include <nlohmann/json.hpp>

using namespace clp_s;
using Clock=std::chrono::steady_clock;
using json=nlohmann::json;
using std::filesystem::path;

static double elapsed(Clock::time_point t) {
    return std::chrono::duration<double>(Clock::now()-t).count();
}

int main(int argc,char** argv) try {
    if (argc!=4) throw std::runtime_error("usage: triage DATASET.json WORKLOAD.json MODEL.json");
    path input{argv[1]};
    auto meta=json::parse(std::ifstream(input));
    auto jobs=json::parse(std::ifstream(argv[2]));
    auto model=json::parse(std::ifstream(argv[3]));
    auto root=input.parent_path()/input.stem();
    auto start=Clock::now();
    TriageIndex db{meta.at("rows").get<uint32_t>()};
    for (auto const& a:meta.at("archives")) {
        auto file=root/a.at("path").get<std::string>();
        if (std::filesystem::file_size(file)!=a.at("bytes").get<uint64_t>())
            throw std::runtime_error("archive length changed");
        ArchiveReader reader;
        reader.open(Path{InputSource::Filesystem,file.string()},NetworkAuthOption{});
        reader.append_triage(db);
        reader.close();
    }
    auto decode=elapsed(start);
    start=Clock::now();
    db.finish();
    auto index_time=elapsed(start);
    struct rusage rss{};
    getrusage(RUSAGE_SELF,&rss);
    std::cerr<<json{{"read_s",decode},{"build_s",index_time},{"arrays",db.bytes()},
                    {"peak_kib",rss.ru_maxrss},{"rows",meta.at("rows")}}<<'\n';
    std::array<Estimate,3> costs{};
    for (int i=0;i<3;++i) {
        auto const& m=model.at("bins").at(i);
        costs[i]={m.at(0).get<double>(),m.at(1).get<double>()};
    }
    const Estimate global{model.at("global").get<double>(),0};
    std::mt19937 rng(49631);
    const Estimate hybrid{model.at("hybrid").at(0),model.at("hybrid").at(1)};
    std::array<char,6> plans{'P','B','H','C','S','T'};
    std::vector<size_t> todo(jobs.size());
    std::iota(todo.begin(),todo.end(),0);
    for (int rep=-1;rep<9;++rep) {
        std::shuffle(todo.begin(),todo.end(),rng);
        for (auto j:todo) {
            auto const& r=jobs.at(j);
            Bound q{r.at("event"),r.at("lo"),r.at("hi"),r.at("size")};
            std::shuffle(plans.begin(),plans.end(),rng);
            for (auto method:plans) {
                auto t=Clock::now();
                auto plan=method=='D'?Plan::Dense:(method=='I'?Plan::Index:Plan::Adaptive);
                if (method=='P') plan=Plan::Packed;
                if (method=='B') plan=Plan::Block;
                if (method=='H') plan=Plan::Hybrid;
                if (method=='C') plan=Plan::TileScan;
                if (method=='S') plan=Plan::TileBlock;
                if (method=='T') plan=Plan::Local;
                auto width=q.hi-q.lo+1;
                auto a=db.count(q,plan,method=='H'?hybrid:(method=='G'?global:costs[width<=8192?0:width<=131072?1:2]));
                auto ns=std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now()-t).count();
                std::cout<<rep<<','<<j<<','<<method<<','<<a.method<<','<<a.candidates<<','
                         <<a.count<<','<<ns<<'\n';
            }
        }
    }
    return 0;
} catch (std::exception const& e) {
    std::cerr<<"fatal: "<<e.what()<<'\n';
    return 1;
}
