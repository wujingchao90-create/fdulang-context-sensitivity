// CPU microbenchmark for the unmodified Lab3 library. Input is a fixed TSV list.
// Parsing, cross-check export, calibration and file I/O are outside measured batches.
#include "fdulang/analysis.hpp"
#include "fdulang/frontend.hpp"
#include "fdulang/ir.hpp"
#include <chrono>
#include <fstream>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <vector>

using namespace fdulang;
using Clock = std::chrono::steady_clock;
struct Case { std::string id; ProgramCfg cfg; };
struct Group { std::string name; std::vector<Case> programs; };
struct Job {
    const Group* group;
    DomainFactory domain;
    AnalysisOptions opts;
    int repeats = 1;
    std::uint64_t work = 0;
};

long long batch(const Job& job) {
    std::uint64_t sum = 0;
    auto start = Clock::now();
    for (int i = 0; i < job.repeats; ++i) {
        for (const auto& p : job.group->programs) {
            auto result = analyze_inter(p.cfg, job.domain, job.opts);
            if (result.status != AnalysisStatus::Success) throw std::runtime_error(result.code);
            sum += result.stats.iterations + result.may_abort.size();
        }
    }
    auto end = Clock::now();
    if (sum != job.work * job.repeats) throw std::runtime_error("batch checksum changed");
    return std::chrono::duration_cast<std::chrono::nanoseconds>(end - start).count();
}

int main(int argc, char** argv) try {
    if (argc != 3) throw std::runtime_error("usage: bench list.tsv audit.csv");
    std::ifstream list(argv[1]);
    std::ofstream audit(argv[2]);
    if (!list || !audit) throw std::runtime_error("cannot open list or audit file");
    std::vector<Group> groups;
    std::string line;
    while (std::getline(list, line)) {
        std::istringstream row(line);
        std::string name, id, path;
        std::getline(row, name, '\t'); std::getline(row, id, '\t'); std::getline(row, path);
        std::ifstream src(path);
        if (!src) throw std::runtime_error(path);
        std::ostringstream buf; buf << src.rdbuf();
        if (groups.empty() || groups.back().name != name) groups.push_back({name, {}});
        groups.back().programs.push_back({id, lower_to_cfg(parse_and_check(path, buf.str()))});
    }
    if (groups.size() != 4) throw std::runtime_error("expected four fixed groups");
    audit << "group,domain,k,id,may_abort,contexts,iterations\n";
    std::vector<Job> jobs;
    for (std::size_t k = 0; k <= 2; ++k) {
        for (const auto& group : groups) {
            for (auto domain : {interval_domain(), octagon_domain()}) {
                Job j{&group, domain, {}};
                j.opts.context_depth = k;
                for (const auto& p : group.programs) {
                    auto r = analyze_inter(p.cfg, domain, j.opts);
                    if (r.status != AnalysisStatus::Success) throw std::runtime_error(r.code);
                    j.work += r.stats.iterations + r.may_abort.size();
                    audit << group.name << ',' << domain.name << ',' << k << ',' << p.id << ',';
                    for (int a : r.may_abort) audit << " A" << a;
                    audit << ',' << r.stats.contexts << ',' << r.stats.iterations << '\n';
                }
                // Warm the configuration, then fix the same batch size for all 24 rounds.
                while (batch(j) < 5000000 && j.repeats < 65536) j.repeats *= 2;
                jobs.push_back(j);
            }
        }
    }
    audit.close();
    std::cout << "round,position,group,domain,k,programs,repeats,elapsed_ns\n";
    // The cyclic permutation puts each job in each position once.
    for (std::size_t round = 0; round < jobs.size(); ++round) {
        for (std::size_t pos = 0; pos < jobs.size(); ++pos) {
            const auto& j = jobs[(pos + round) % jobs.size()];
            auto elapsed = batch(j);
            std::cout << round + 1 << ',' << pos + 1 << ',' << j.group->name << ','
                      << j.domain.name << ',' << j.opts.context_depth << ','
                      << j.group->programs.size() << ',' << j.repeats << ',' << elapsed << '\n';
        }
    }
    return 0;
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
