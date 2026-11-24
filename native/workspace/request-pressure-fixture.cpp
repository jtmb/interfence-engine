// Real server queue/readers and loopback HTTP, with an explicitly simulated model adapter.
#include "server_request_pressure.hpp"
#include "server-queue.h"
#include "httplib.h"
#include <array>
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <future>
#include <iostream>
#include <mutex>
#include <stdexcept>
#include <thread>

static void require(bool value,const char * error) {if (!value) throw std::runtime_error(error);}
struct boundary_result : server_task_result {
    json body;
    json to_json() override {return body;}
};
struct pressure_fixture {
    server_queue queue;server_response responses;httplib::Server http;
    std::thread queue_thread,http_thread;
    std::mutex mutex;std::condition_variable changed;
    std::atomic<bool> stopping{false};std::array<std::atomic<bool>,2> stop_request{};
    std::atomic<int> pressure{0};
    std::atomic<uint64_t> waits{0},synchronizations{0};
    struct slot {int owner=-1;bool active=false;std::vector<int> committed{11,22,33,44};uint64_t writes=0;};
    std::array<slot,2> slots;
    server_request_pressure gate;
    uint64_t submitted=0,cancelled=0,completed=0;
    int port=0;
    pressure_fixture() {for (auto & value:stop_request) value.store(false);}
    ~pressure_fixture() {
        stopping=true;http.stop();
        if (http_thread.joinable()) http_thread.join();
        queue.terminate();if (queue_thread.joinable()) queue_thread.join();
        responses.terminate();
    }
    server_pressure_observation observe() {
        const auto mode=pressure.load();const uint64_t G=1024ULL*1024*1024;
        if (mode==0) return {true,G,8*G};
        if (mode==1) return {true,8*G,G};
        if (mode==2) return {};
        if (mode==3) return {true,server_request_pressure::pause_bytes+1024*1024,8*G};
        return {true,8*G,8*G};
    }
    void next() {server_task task(SERVER_TASK_TYPE_NEXT_RESPONSE);task.id=queue.get_new_id();queue.post(std::move(task));}
    void send(int id,json body) {auto r=std::make_unique<boundary_result>();r->id=id;r->body=std::move(body);responses.send(std::move(r));}
    void start() {
        queue.on_new_task([&](server_task && task,bool yielding) {
            require(!yielding,"Pre-prepare fixture unexpectedly entered a compute yield");
            std::lock_guard<std::mutex> lock(mutex);
            if (task.type==SERVER_TASK_TYPE_COMPLETION) {
                require(task.id_slot>=0 && task.id_slot<2 && !slots[task.id_slot].active,"Wrong or already owned request slot");
                auto & s=slots[task.id_slot];s.owner=task.id;s.active=true;
            } else if (task.type==SERVER_TASK_TYPE_CANCEL) {
                for (auto & s:slots) if (s.active && s.owner==task.id_target) {++synchronizations;s.active=false;++cancelled;}
            } else if (task.type==SERVER_TASK_TYPE_METRICS) {
                send(task.id,{{"submitted",submitted},{"cancelled",cancelled},{"completed",completed},{"waits",waits.load()}});
            } else require(task.type==SERVER_TASK_TYPE_NEXT_RESPONSE,"Unexpected fixture task");
            changed.notify_all();return true;
        });
        queue.on_update_slots([&]() {
            bool active=false;{std::lock_guard<std::mutex> lock(mutex);for (const auto & s:slots) active|=s.active;}
            if (stopping) return;
            if (gate.defer(active,observe(),[&]() {++synchronizations;++waits;changed.notify_all();},[&]() {queue.wait_for_tasks(50);},[&]() {next();})) return;
            std::lock_guard<std::mutex> lock(mutex);
            for (auto & s:slots) if (s.active) {
                ++submitted;++s.writes;s.committed.push_back(55);s.active=false;++completed;send(s.owner,{{"owner",s.owner},{"simulated_completion",true}});
            }
            changed.notify_all();
        });
        queue_thread=std::thread([&]() {queue.start_loop();});
        auto auth=[](const httplib::Request & r,httplib::Response & response) {
            if (r.get_header_value("Authorization")=="Bearer boundary-fixture-only") return true;
            response.status=401;return false;
        };
        http.Post(R"(/work/([AB]))",[&,auth](const httplib::Request & r,httplib::Response & response) {
            if (!auth(r,response)) return;
            const int which=r.matches[1].str()=="A"?0:1;
            server_response_reader reader(queue,responses,1);server_task task(SERVER_TASK_TYPE_COMPLETION);
            task.id=reader.get_new_id();task.id_slot=which;reader.post_task(std::move(task));
            auto result=reader.next([&]() {return stopping || stop_request[which].load();});
            if (!result) {response.status=409;response.set_content("cancelled","text/plain");return;}
            response.set_content(result->to_json().dump(),"application/json");
        });
        http.Get("/metrics",[&,auth](const httplib::Request & r,httplib::Response & response) {
            if (!auth(r,response)) return;
            server_response_reader reader(queue,responses,1);server_task task(SERVER_TASK_TYPE_METRICS);task.id=reader.get_new_id();reader.post_task(std::move(task));
            auto result=reader.next([&]() {return stopping.load();});require(bool(result),"Metrics response missing");
            response.set_content(result->to_json().dump(),"application/json");
        });
        port=http.bind_to_any_port("127.0.0.1");require(port>0 && port!=8082 && port!=19082,"Owned ephemeral fixture port unavailable");
        http_thread=std::thread([&]() {http.listen_after_bind();});
    }
    template<class Predicate> void until(Predicate predicate) {
        std::unique_lock<std::mutex> lock(mutex);
        require(changed.wait_for(lock,std::chrono::seconds(10),predicate),"Bounded fixture event did not arrive");
    }
    auto work(const char * path) {
        return std::async(std::launch::async,[&,path]() {
            httplib::Client client("127.0.0.1",port);client.set_read_timeout(15);client.set_connection_timeout(5);
            return client.Post(path,httplib::Headers{{"Authorization","Bearer boundary-fixture-only"}},"fixture","text/plain");
        });
    }
    void stale_cancel(int owner) {
        server_task task(SERVER_TASK_TYPE_CANCEL);task.id=queue.get_new_id();task.id_target=owner;queue.post(std::move(task),true);
    }
};
int main() {
    try {
        const auto * flag=std::getenv("STRATA_REQUEST_PRESSURE_FIXTURE");require(flag && !std::strcmp(flag,"1"),"Explicit CPU boundary fixture required");
        server_request_pressure pure;require(!pure.admit({}),"Unknown telemetry admitted");
        require(!pure.defer(false,{},[](){},[](){},[](){}) && pure.blocked,"Idle boundary forgot existing pressure hysteresis");
        require(!pure.admit({true,pure.pause_bytes,pure.resume_bytes}),"Blocked gate ignored recovery hysteresis");
        require(pure.admit({true,pure.resume_bytes,pure.resume_bytes}),"Healthy recovery not admitted");
        pressure_fixture fixture;fixture.start();auto A=fixture.work("/work/A"),B=fixture.work("/work/B");
        fixture.until([&]() {return fixture.slots[0].active && fixture.slots[1].active && fixture.waits>0;});
        int old_owner=0;{std::lock_guard<std::mutex> lock(fixture.mutex);old_owner=fixture.slots[0].owner;require(fixture.submitted==0 && fixture.slots[1].committed==std::vector<int>({11,22,33,44}),"Pressure submitted work or changed committed peer state");}
        httplib::Client metrics("127.0.0.1",fixture.port);metrics.set_read_timeout(5);
        auto rejected=metrics.Get("/metrics");require(rejected && rejected->status==401,"Fixture authentication bypassed");
        auto m=metrics.Get("/metrics",httplib::Headers{{"Authorization","Bearer boundary-fixture-only"}});require(m && m->status==200 && json::parse(m->body)["submitted"]==0,"Metrics blocked or decode ran under pressure");
        fixture.stop_request[0]=true;auto cancelled=A.get();require(cancelled && cancelled->status==409,"Request-reader stop not propagated");
        fixture.until([&]() {return !fixture.slots[0].active && fixture.cancelled==1;});
        {std::lock_guard<std::mutex> lock(fixture.mutex);require(fixture.slots[1].active && fixture.slots[1].writes==0,"Cancelling one owner released another");}
        fixture.stop_request[0]=false;auto A2=fixture.work("/work/A");
        fixture.until([&]() {return fixture.slots[0].active && fixture.slots[0].owner!=old_owner;});fixture.stale_cancel(old_owner);
        uint64_t previous=fixture.waits;
        for (int mode:{1,2,3}) {
            fixture.pressure=mode;fixture.next();fixture.until([&]() {return fixture.waits>previous;});previous=fixture.waits;
            std::lock_guard<std::mutex> lock(fixture.mutex);
            require(fixture.submitted==0 && fixture.cancelled==1 && fixture.slots[0].active && fixture.slots[1].active && fixture.slots[1].committed==std::vector<int>({11,22,33,44}),"Commit/unknown/hysteresis pressure or stale cancel changed ownership/state");
        }
        fixture.pressure=4;fixture.next();auto a=A2.get(),b=B.get();require(a && b && a->status==200 && b->status==200,"Pressure recovery did not finish live requests");
        fixture.until([&]() {return fixture.completed==2;});
        {std::lock_guard<std::mutex> lock(fixture.mutex);require(fixture.submitted==2 && fixture.cancelled==1 && fixture.slots[0].writes==1 && fixture.slots[1].writes==1 && !fixture.slots[0].active && !fixture.slots[1].active,"Duplicate submission or owner leak");}
        fixture.stale_cancel(old_owner);fixture.http.stop();if (fixture.http_thread.joinable()) fixture.http_thread.join();fixture.queue.terminate();if (fixture.queue_thread.joinable()) fixture.queue_thread.join();
        std::cout<<json({{"state","passed_CPU_native_queue_HTTP_with_simulated_model"},{"native_server_queue",true},{"native_response_reader_stop",true},{"HTTP_loopback",true},{"RAM_commit_unknown_and_hysteresis_waits",true},{"committed_state_preserved_while_blocked",true},{"cancel_only_exact_owner",true},{"stale_cancel_does_not_release_reused_slot",true},{"submissions_after_recovery",2},{"duplicate_submissions",0},{"remaining_active_owners",0},{"real_model_loaded",false},{"post_submission_abort_recovery_qualified",false}}).dump()<<std::endl;
        std::string command;std::getline(std::cin,command);require(command=="quit","Owned observer retirement command required");return 0;
    } catch (const std::exception & error) {std::cerr<<"REQUEST_PRESSURE_FIXTURE_FAILED "<<error.what()<<std::endl;return 1;}
}
