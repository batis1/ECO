#include <clp_s/ArchiveReader.hpp>
#include <clp_s/Triage.hpp>

#include <algorithm>
#include <charconv>
#include <stdexcept>
#include <string>
#include <variant>

namespace clp_s {
TriageIndex::TriageIndex(uint32_t n) : events(n,UINT32_MAX), sizes(n) {
    if (!n || n==UINT32_MAX) throw std::invalid_argument("invalid row count");
}

void ArchiveReader::append_triage(TriageIndex& index) {
    if (index.ready) throw std::logic_error("sealed projection");
    read_dictionaries_and_metadata();
    open_packed_streams();
    for (auto schema : get_schema_ids()) {
        auto& table=read_schema_table(schema,false,false);
        BaseColumnReader *seq=nullptr, *event=nullptr, *size=nullptr;
        for (auto* col : table.m_columns) {
            auto key=get_schema_tree()->get_node(col->get_id()).get_key_name();
            if (key=="seq") seq=col;
            if (key=="event") event=col;
            if (key=="size") size=col;
        }
        if (!seq || !event || !size) throw std::runtime_error("missing required column");
        for (uint64_t i=0; i<table.get_num_messages(); ++i) {
            auto row=std::get<int64_t>(seq->extract_value(i));
            auto length=std::get<int64_t>(size->extract_value(i));
            auto code=std::get<std::string>(event->extract_value(i));
            if (row<=0 || uint64_t(row)>index.events.size() || length<0 || length>UINT32_MAX ||
                code.size()<2 || code[0]!='E' || (code.size()>2 && code[1]=='0'))
                throw std::runtime_error("unexpected flat log schema");
            uint32_t id{};
            auto [end,ec]=std::from_chars(code.data()+1,code.data()+code.size(),id);
            if (ec!=std::errc{} || end!=code.data()+code.size() || id==UINT32_MAX ||
                index.events[row-1]!=UINT32_MAX) throw std::runtime_error("invalid event or duplicate row");
            index.events[row-1]=id;
            index.sizes[row-1]=static_cast<uint32_t>(length);
        }
    }
}

void TriageIndex::finish() {
    if (ready) throw std::logic_error("already sealed");
    std::map<uint32_t,size_t> histogram;
    for (auto id:events) {
        if (id==UINT32_MAX) throw std::runtime_error("incomplete row inventory");
        ++histogram[id];
    }
    for (auto const& [id,n] : histogram) postings[id].rows.reserve(n);
    for (uint32_t i=0; i<events.size(); ++i) {
        auto& p=postings.at(events[i]);
        p.rows.push_back(i);
        p.smallest=std::min(p.smallest,sizes[i]);
        p.largest=std::max(p.largest,sizes[i]);
    }
    for (auto& [id,p]:postings) {
        p.lengths.reserve(p.rows.size());
        p.bounds.reserve((p.rows.size()+block-1)/block);
        for (auto i:p.rows) {
            if (p.lengths.size()%block==0) p.bounds.push_back({UINT32_MAX,0});
            auto& range=p.bounds.back();
            range.min=std::min(range.min,sizes[i]);
            range.max=std::max(range.max,sizes[i]);
            p.lengths.push_back(sizes[i]);
        }
        for (size_t j=0;j<p.bounds.size();++j) {
            if (j%group==0) p.tiles.emplace_back();
            auto& tile=p.tiles.back();
            auto r=p.bounds[j];
            tile.min=std::min(tile.min,r.min);
            tile.max=std::max(tile.max,r.max);
            tile.max_of_mins=std::max(tile.max_of_mins,r.min);
            tile.min_of_maxes=std::min(tile.min_of_maxes,r.max);
        }
    }
    ready=true;
}

auto TriageIndex::bytes() const -> uint64_t {
    uint64_t n=events.capacity()+sizes.capacity();
    for (auto const& [key,p] : postings)
        n+=p.rows.capacity()+p.lengths.capacity()+2*p.bounds.capacity()+4*p.tiles.capacity();
    return n*sizeof(uint32_t);
}

auto TriageIndex::count(Bound q, Plan plan, Estimate cost) const -> Answer {
    if (!ready || !q.lo || q.hi<q.lo) throw std::invalid_argument("invalid query");
    auto it=postings.find(q.event);
    if (it==postings.end() || q.lo>events.size() || q.min_size>it->second.largest)
        return {0,0,'M'};
    auto const& p=it->second;
    uint32_t start=q.lo-1, stop=std::min(q.hi,static_cast<uint32_t>(events.size()));
    auto first=std::lower_bound(p.rows.begin(),p.rows.end(),start);
    auto last=std::lower_bound(first,p.rows.end(),stop);
    auto k=static_cast<uint32_t>(last-first);
    if (!k || q.min_size<=p.smallest) return {k,k,'M'};
    if (plan==Plan::Packed || plan==Plan::Block || plan==Plan::Hybrid ||
        plan==Plan::Local || plan==Plan::TileScan || plan==Plan::TileBlock) {
        size_t l=first-p.rows.begin(), r=l+k;
        auto scan=[&](size_t a,size_t b) -> uint64_t {
            uint64_t n=0;
            for (size_t i=a; i<b; ++i) n+=p.lengths[i]>=q.min_size;
            return n;
        };
        auto ambiguous=[&](size_t j) {
            auto z=p.bounds[j];
            return z.min<q.min_size && z.max>=q.min_size;
        };
        auto begin=l/block, end=(r-1)/block+1;
        if (plan==Plan::Local || plan==Plan::TileScan || plan==Plan::TileBlock) {
            uint64_t n=0;
            bool packed=false, blocked=false;
            for (size_t t=begin/group;t<=(end-1)/group;++t) {
                auto a=std::max(l,t*group*block), b=std::min(r,(t+1)*group*block);
                auto const& tile=p.tiles[t];
                if (q.min_size<=tile.min) { n+=b-a; continue; }
                if (q.min_size>tile.max) continue;
                // For every leaf to require a scan, its min must fail and its max must pass.
                // Then consulting leaf metadata cannot reduce the number of rows read.
                bool no_savings=q.min_size>tile.max_of_mins && q.min_size<=tile.min_of_maxes;
                if (plan==Plan::TileScan || (plan==Plan::Local && no_savings)) {
                    packed=true;
                    n+=scan(a,b);
                } else {
                    blocked=true;
                    for (size_t j=a/block;j<=(b-1)/block;++j) {
                        size_t x=std::max(a,j*block),y=std::min(b,(j+1)*block);
                        if (p.bounds[j].min>=q.min_size) n+=y-x;
                        else if (p.bounds[j].max>=q.min_size) n+=scan(x,y);
                    }
                }
            }
            return {n,k,packed?(blocked?'X':'P'):(blocked?'B':'T')};
        }
        bool skip=plan==Plan::Block;
        if (plan==Plan::Hybrid && k>=cost.offset) {
            // Estimate bytes saved from a bounded, evenly spaced sample of local blocks.
            auto samples=std::min<size_t>(12,end-begin);
            size_t resolved=0;
            for (size_t t=0;t<samples;++t)
                resolved+=!ambiguous(begin+((2*t+1)*(end-begin))/(2*samples));
            skip=resolved>=cost.ratio*samples;
        }
        if (!skip) return {scan(l,r),k,'P'};
        uint64_t n=0;
        for (size_t j=begin;j<end;++j) {
            size_t a=std::max(l,j*block), b=std::min(r,(j+1)*block);
            if (p.bounds[j].min>=q.min_size) n+=b-a;
            else if (p.bounds[j].max>=q.min_size) n+=scan(a,b);
        }
        return {n,k,'B'};
    }
    bool dense=plan==Plan::Dense ||
               (plan==Plan::Adaptive && cost.ratio*(stop-start)<=k+cost.offset);
    uint64_t matches=0;
    if (dense) {
        for (uint32_t i=start; i<stop; ++i)
            matches+=static_cast<uint64_t>((events[i]==q.event) & (sizes[i]>=q.min_size));
    } else {
        for (; first!=last; ++first) matches+=sizes[*first]>=q.min_size;
    }
    return {matches,k,dense?'D':'I'};
}
}
