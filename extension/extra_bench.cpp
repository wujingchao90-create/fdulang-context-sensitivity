// Fixed-input companion to scripts/bench.cpp. Parsing, calibration, and CSV
// export are outside the timed batches. All programs start with a fresh solver.
#include "fdulang/analysis.hpp"
#include "fdulang/frontend.hpp"
#include "fdulang/ir.hpp"
#include <chrono>
#include <fstream>
#include <iostream>
#include <limits>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace fdulang {
AnalysisResult analyze_selective(const ProgramCfg&, const DomainFactory&, const AnalysisOptions&);
}

namespace {
using namespace fdulang;
using Clock = std::chrono::steady_clock;
struct Case { std::string id; ProgramCfg cfg; };
struct Group { std::string name; std::vector<Case> programs; };
struct Policy {
    const char* name;
    std::size_t depth;
    decltype(&analyze_inter) solve;
};
constexpr Policy policies[] = {
    {"K0", 0, analyze_inter}, {"K1", 1, analyze_inter},
    {"K2", 2, analyze_inter}, {"K3", 3, analyze_inter},
    {"S1", 1, analyze_selective}
};
struct Job {
    Policy policy;
    DomainFactory domain;
    AnalysisOptions opts;
    std::uint64_t repeats = 1;
    std::uint64_t work = 0;
};

std::vector<Group> load(const char* filename) {
    std::ifstream list(filename);
    if (!list) throw std::runtime_error("cannot read TSV");
    std::vector<Group> groups;
    std::set<std::string> seen_groups, ids;
    std::string line;
    while (std::getline(list, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        std::istringstream row(line);
        std::string name, id, path;
        if (!std::getline(row, name, '\t') || !std::getline(row, id, '\t') ||
            !std::getline(row, path) || path.find('\t') != std::string::npos ||
            name.empty() || id.empty() || path.empty() ||
            name.find_first_of(",\"\r") != std::string::npos ||
            id.find_first_of(",\"\r") != std::string::npos)
            throw std::runtime_error("invalid TSV row: " + line);
        if (groups.empty() || groups.back().name != name) {
            if (!seen_groups.insert(name).second)
                throw std::runtime_error("noncontiguous group: " + name);
            groups.push_back({name, {}});
            ids.clear();
        }
        if (!ids.insert(id).second) throw std::runtime_error("duplicate case: " + id);
        std::ifstream src(path);
        if (!src) throw std::runtime_error("cannot open " + path);
        std::ostringstream buf;
        buf << src.rdbuf();
        groups.back().programs.push_back({id, lower_to_cfg(parse_and_check(path, buf.str()))});
    }
    if (groups.empty() || list.bad()) throw std::runtime_error("empty or unreadable TSV");
    return groups;
}

AnalysisResult analyze(const Job& job, const Case& p) {
    auto result = job.policy.solve(p.cfg, job.domain, job.opts);
    if (result.status != AnalysisStatus::Success)
        throw std::runtime_error(p.id + " " + job.domain.name + " " +
                                 job.policy.name + ": " + result.code);
    return result;
}

void audit_job(const Group& group, Job& job, std::ostream& audit) {
    for (const auto& p : group.programs) {
        auto result = analyze(job, p);
        const auto& s = result.stats;
        job.work += s.iterations + result.may_abort.size();
        audit << group.name << ',' << job.domain.name << ',' << job.policy.name << ',' << p.id << ',';
        const char* sep = "";
        for (int a : result.may_abort) {
            audit << sep << 'A' << a;
            sep = " ";
        }
        audit << ',' << s.contexts << ',' << s.iterations << ',' << s.joins << ','
              << s.widenings << ',' << s.summary_updates << ',' << s.dependency_notifications << '\n';
    }
}

long long batch(const Group& group, const Job& job) {
    std::uint64_t sum = 0;
    const auto start = Clock::now();
    for (std::uint64_t i = 0; i < job.repeats; ++i) {
        for (const auto& p : group.programs) {
            auto result = analyze(job, p);
            sum += result.stats.iterations + result.may_abort.size();
        }
    }
    const auto stop = Clock::now();
    if (sum != job.work * job.repeats) throw std::runtime_error("batch checksum changed");
    return std::chrono::duration_cast<std::chrono::nanoseconds>(stop - start).count();
}

void run_group(const Group& group, std::ostream& audit) {
    std::vector<Job> jobs;
    for (auto policy : policies) {
        for (auto domain : {interval_domain(), octagon_domain()}) {
            Job j{policy, domain, {}};
            j.opts.context_depth = policy.depth;
            audit_job(group, j, audit);
            while (batch(group, j) < 5000000) {
                if (j.repeats > std::numeric_limits<std::uint64_t>::max() / 2)
                    throw std::runtime_error("calibration overflow");
                j.repeats *= 2;
            }
            jobs.push_back(j);
        }
    }
    audit.flush();
    // Rotate within this group only. Each of the ten jobs takes each position twice.
    for (std::size_t round = 0; round < 20; ++round) {
        for (std::size_t pos = 0; pos < jobs.size(); ++pos) {
            const auto& j = jobs[(pos + round) % jobs.size()];
            const auto elapsed = batch(group, j);
            std::cout << round + 1 << ',' << pos + 1 << ',' << group.name << ','
                      << j.domain.name << ',' << j.policy.name << ',' << group.programs.size()
                      << ',' << j.repeats << ',' << elapsed << '\n';
        }
    }
    std::cout.flush();
}
} // namespace

int main(int argc, char** argv) try {
    if (argc != 3) throw std::runtime_error("usage: extra_bench list.tsv audit.csv");
    const auto groups = load(argv[1]);
    std::ofstream audit(argv[2]);
    audit.exceptions(std::ios::badbit | std::ios::failbit);
    std::cout.exceptions(std::ios::badbit | std::ios::failbit);
    audit << "group,domain,policy,id,may_abort,contexts,iterations,joins,widenings,"
             "summary_updates,dependency_notifications\n";
    std::cout << "round,position,group,domain,policy,programs,repeats,elapsed_ns\n";
    for (const auto& group : groups) run_group(group, audit);
    audit.close();
    return 0;
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
