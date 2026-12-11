// CPU-only first-ID replay. Each split starts with its document count;
// each document starts with its token count, followed by decimal IDs.
#include <algorithm>
#include <array>
#include <chrono>
#include <cstdint>
#include <iostream>
#include <stdexcept>
#include <unordered_map>
#include <vector>

namespace {
constexpr int vocab = 248320, depth = 16;
using IDs = std::vector<int>;
using Clock = std::chrono::steady_clock;

int read_number(int limit) {
    int x;
    if (!(std::cin >> x) || x < 0 || x > limit) throw std::runtime_error("invalid input");
    return x;
}

struct Index {
    IDs ids;
    std::unordered_map<uint64_t, IDs> pairs;
    std::unordered_map<int, std::unordered_map<int, int>> singles;

    uint64_t key() const {
        return uint64_t(ids[ids.size()-2])*vocab + ids.back();
    }

    void append(int id) {
        if (!ids.empty() && ids.back() >= 0) {
            ++singles[ids.back()][id];
            if (ids.size() >= 2 && ids[ids.size()-2] >= 0)
                pairs[key()].push_back(int(ids.size()));
        }
        ids.push_back(id);
    }
};

struct Draft {
    Index train;
    int fallback = 0;
    struct Summary { int total = 0, winner = 0; };
    std::unordered_map<int, Summary> summary;
    std::array<std::unordered_map<int, int>, depth+1> counts;
    std::vector<double> scores = std::vector<double>(vocab);
    IDs touched;

    void fit() {
        IDs freq(vocab);
        int used = 0;
        for (int d = read_number(10000); d; --d) {
            for (int n = read_number(2000000); n; --n) {
                const int id = read_number(vocab-1);
                if (used == 2000000) continue;
                ++used;
                ++freq[id];
                train.append(id);
            }
            train.ids.push_back(-1);
        }
        if (!used) throw std::runtime_error("empty training split");
        fallback = int(std::max_element(freq.begin(), freq.end()) - freq.begin());
        for (const auto & [prefix, row] : train.singles) {
            auto & s = summary[prefix];
            int best = 0;
            for (auto [id, count] : row) {
                s.total += count;
                if (count > best || (count == best && id < s.winner)) {
                    s.winner = id;
                    best = count;
                }
            }
        }
    }

    void gather(const Index & source, const Index & past, int weight) {
        const int n = int(past.ids.size());
        if (n < 2) return;
        auto pairs = source.pairs.find(past.key());
        if (pairs == source.pairs.end()) return;
        for (int pos : pairs->second) {
            for (int k = 2; k <= std::min({pos, n, depth}); ++k) {
                if (source.ids[pos-k] != past.ids[n-k]) break;
                counts[k][source.ids[pos]] += weight;
            }
        }
    }

    int predict(const Index & past) {
        if (past.ids.empty()) return fallback;
        gather(train, past, 1);
        gather(past, past, 8);
        // Expand the interpolation from longest suffix to shortest so each
        // shorter order receives the remaining backoff mass only once.
        double mass = 1;
        for (int k = depth; k >= 2; --k) {
            auto & row = counts[k];
            if (row.empty()) continue;
            const double prior = 2.0 + row.size();
            double total = prior;
            for (auto entry : row) total += entry.second;
            for (auto [id, count] : row) {
                if (!scores[id]) touched.push_back(id);
                scores[id] += mass*count/total;
            }
            mass *= prior/total;
            row.clear();
        }
        // Every longer suffix also occurs at order one. Outside those
        // candidates and local continuations only the global winner matters.
        const int prefix = past.ids.back();
        auto & local = counts[1];
        auto add = [&](int id, int count) {
            if (!scores[id]) touched.push_back(id);
            local[id] = count;
        };
        const auto global = train.singles.find(prefix);
        double denom = 2;
        if (global != train.singles.end()) {
            const auto & s = summary.at(prefix);
            denom += s.total + global->second.size();
            add(s.winner, 0);
        }
        auto recent = past.singles.find(prefix);
        if (recent != past.singles.end()) {
            for (auto [id, count] : recent->second) {
                if (!local.count(id)) add(id, 0);
                local[id] = 8*count;
                denom += 8*count;
                if (global == train.singles.end() || !global->second.count(id)) ++denom;
            }
        }
        int next = fallback;
        double best = 0;
        for (int id : touched) {
            int count = local.count(id) ? local.at(id) : 0;
            if (global != train.singles.end() && global->second.count(id))
                count += global->second.at(id);
            scores[id] += mass*count/denom;
            if (scores[id] > best || (scores[id] == best && id < next)) {
                next = id;
                best = scores[id];
            }
            scores[id] = 0;
        }
        touched.clear();
        local.clear();
        return next;
    }
};
} // namespace

int main() {
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    Draft draft;
    auto start = Clock::now();
    draft.fit();
    std::cerr << std::chrono::duration<double>(Clock::now()-start).count() << '\n';
    for (int d = read_number(10000); d; --d) {
        IDs doc(read_number(2000000));
        for (int & id : doc) id = read_number(vocab-1);
        Index past;
        IDs predictions;
        predictions.reserve(doc.size());
        start = Clock::now();
        for (int id : doc) {
            predictions.push_back(draft.predict(past));
            past.append(id);
        }
        std::cerr << std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now()-start).count() << '\n';
        for (int id : predictions) std::cout << id << ' ';
        std::cout << '\n';
    }
}
