// Offline CPU reference replay, not a model loader. Input: training document
// count, then length-prefixed ID lists; same format for the held-out split.
#include <algorithm>
#include <array>
#include <chrono>
#include <cstdint>
#include <iostream>
#include <stdexcept>
#include <string_view>
#include <unordered_map>
#include <vector>

namespace {
using Clock = std::chrono::steady_clock;
using Tokens = std::vector<int>;
constexpr int vocab = 248320;
constexpr int train_limit = 2000000;

int number(int limit) {
    int x;
    if (!(std::cin >> x) || x < 0 || x > limit) throw std::runtime_error("invalid input");
    return x;
}

Tokens document() {
    Tokens doc(number(2000000));
    for (int & id : doc) id = number(vocab-1);
    return doc;
}

uint64_t pair_key(int a, int b) {
    return uint64_t(a)*vocab+b;
}

// Each posting points at a known continuation, never at a pending token.
struct Index {
    Tokens ids;
    std::unordered_map<uint64_t, Tokens> pairs;
    std::unordered_map<int, Tokens> singles;

    void append(int token, bool training) {
        const int n = int(ids.size());
        if (n >= 2 && ids[n-2] >= 0 && ids[n-1] >= 0)
            pairs[pair_key(ids[n-2], ids[n-1])].push_back(n);
        if (training && n && ids[n-1] >= 0) singles[ids[n-1]].push_back(n);
        ids.push_back(token);
    }
};

struct Draft {
    Index train;
    int fallback = 0;
    int used = 0;

    void fit() {
        Tokens freq(vocab);
        for (int count = number(10000); count; --count) {
            const auto doc = document();
            for (int id : doc) {
                if (used == train_limit) break;
                ++used;
                ++freq[id];
                train.append(id, true);
            }
            train.ids.push_back(-1);
        }
        if (!used) throw std::runtime_error("empty training split");
        fallback = int(std::max_element(freq.begin(), freq.end())-freq.begin());
    }

    std::array<int, 7> propose(const Index & past, Tokens & votes,
                               std::array<double, 7> * confidence = nullptr) const {
        Tokens context(past.ids.end()-std::min<size_t>(16, past.ids.size()), past.ids.end());
        std::array<int, 7> result{};
        for (int & next : result) {
            const int n = int(context.size());
            std::array<int, 224> touched;
            int count = 0;
            auto vote = [&](int id, int weight) {
                if (!votes[id]) touched[count++] = id;
                votes[id] += weight;
            };
            if (n) {
                auto it = train.singles.find(context.back());
                if (it != train.singles.end()) {
                    const auto & list = it->second;
                    for (int j = int(list.size())-1; j >= std::max(0, int(list.size())-32); --j)
                        vote(train.ids[list[j]], 1);
                }
            }
            if (n >= 2) {
                const auto key = pair_key(context[n-2], context[n-1]);
                auto retrieve = [&](const Index & source, int limit, int multiplier) {
                    auto it = source.pairs.find(key);
                    if (it == source.pairs.end()) return;
                    const auto & list = it->second;
                    for (int j = int(list.size())-1; j >= std::max(0, int(list.size())-limit); --j) {
                        const int pos = list[j];
                        int length = 2;
                        while (length < std::min({16, pos, n}) &&
                               source.ids[pos-length-1] == context[n-length-1]) ++length;
                        vote(source.ids[pos], multiplier << length);
                    }
                };
                retrieve(train, 128, 1);
                retrieve(past, 64, 8);
            }
            int best = 0, total = 0;
            next = fallback;
            for (int i = 0; i < count; ++i) {
                const int id = touched[i];
                total += votes[id];
                if (votes[id] > best || (votes[id] == best && id < next)) {
                    next = id;
                    best = votes[id];
                }
                votes[id] = 0;
            }
            if (confidence) {
                (*confidence)[&next - result.data()] = total ? double(best)/total : 0.0;
            }
            context.push_back(next);
        }
        return result;
    }
};

long long elapsed(Clock::time_point start) {
    return std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now()-start).count();
}
} // namespace

int main(int argc, char ** argv) {
    const bool shares = argc == 2 && std::string_view(argv[1]) == "--shares";
    const bool all_starts = shares || (argc == 2 && std::string_view(argv[1]) == "--all-starts");
    if (argc != 1 && !all_starts) return 2;
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    if (shares) std::cout.precision(17);
    Draft draft;
    auto start = Clock::now();
    draft.fit();
    const auto fit_ns = elapsed(start);
    Tokens votes(vocab);
    std::vector<long long> times;
    std::array<int,8> retained{}, matched{};
    long long total_ns = 0, tokens = 0;
    const int docs = number(10000);
    for (int d = 0; d < docs; ++d) {
        const Tokens doc = document();
        Index past;
        tokens += doc.size();
        for (int pos = 0; pos < int(doc.size());) {
            start = Clock::now();
            std::array<double, 7> confidence{};
            const auto proposal = draft.propose(past, votes, shares ? &confidence : nullptr);
            auto cost = elapsed(start);
            if (shares) {
                for (double fraction : confidence) std::cout << fraction << ' ';
            }
            int same = 0;
            while (same < 7 && pos+same < int(doc.size()) && proposal[same] == doc[pos+same]) ++same;
            const int advance = std::min(same+1, int(doc.size())-pos);
            if (all_starts) {
                // Only the offline dispatcher sees this length. Future
                // proposals still receive exactly the committed prefix.
                std::cout << advance;
                if (shares) std::cout << '\n';
                past.append(doc[pos++], false);
                continue;
            }
            ++matched[same];
            ++retained[advance-1];
            start = Clock::now();
            for (int i = 0; i < advance; ++i) past.append(doc[pos++], false);
            cost += elapsed(start);
            total_ns += cost;
            times.push_back(cost);
        }
        if (all_starts) std::cout << '\n';
    }
    if (all_starts) return tokens ? 0 : 1;
    if (times.empty()) return 1;
    const auto first = times.front();
    std::sort(times.begin(), times.end());
    std::cout << draft.used << ' ' << fit_ns << ' ' << docs << ' ' << tokens << ' '
              << times.size() << ' ' << total_ns << ' ' << first << ' '
              << times[times.size()/2] << ' ' << times[(95*times.size()-1)/100] << '\n';
    for (const auto & counts : {retained, matched}) {
        for (int n : counts) std::cout << n << ' ';
        std::cout << '\n';
    }
}
