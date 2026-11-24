// Actual queue/HTTP and native CPU state owners; request launch/decode adapter is simulated.
#include "server_request_pressure.hpp"
#include "server-queue.h"
#include "httplib.h"
#include <array>
#include <atomic>
#include <condition_variable>
#include <future>
#include <iostream>
#include <mutex>
#include <stdexcept>
#include <thread>

static void require(bool value,const char * error) {if (!value) throw std::runtime_error(error);}
#include "request_native_state_fixture.hpp"

struct launch_result : server_task_result {
    json body;
    json to_json() override {return body;}
};
struct launch_fixture {
    server_queue queue;server_response responses;httplib::Server http;
    request_native_state::fixture native;
    std::thread queue_thread,http_thread;
    std::mutex mutex;std::condition_variable changed;
    std::atomic<bool> stopping{false},hold_decode{true},cancel_on_pop{false};
    std::array<std::atomic<bool>,2> stop_request{};
    std::atomic<int> pressure{0};
    std::atomic<uint64_t> waits{0};
    struct slot {int owner=-1;bool active=false;uint64_t writes=0;};
    std::array<slot,2> slots;
    std::array<int,2> last_request{{-1,-1}};
    server_request_pressure gate;
    uint64_t tokenizations=0,selections=0,launches=0,idle_cache_changes=0,submissions=0,cancelled_live=0,cancel_callbacks=0;
    int port=0;
    launch_fixture() {for (auto & value:stop_request) value=false;}
    ~launch_fixture() {
        stopping=true;http.stop();responses.terminate();queue.terminate();
        if (http_thread.joinable()) http_thread.join();if (queue_thread.joinable()) queue_thread.join();
    }
    server_pressure_observation observe() const {
        const uint64_t G=1024ULL*1024*1024;const int mode=pressure;
        if (mode==0) return {true,G,8*G};if (mode==1) return {true,8*G,G};if (mode==2) return {};
        if (mode==3) return {true,server_request_pressure::pause_bytes+1024*1024,8*G};return {true,8*G,8*G};
    }
    void next() {server_task task(SERVER_TASK_TYPE_NEXT_RESPONSE);task.id=queue.get_new_id();queue.post(std::move(task));}
    void cancel(int id) {server_task task(SERVER_TASK_TYPE_CANCEL);task.id=queue.get_new_id();task.id_target=id;queue.post(std::move(task),true);}
    void send(int id,json body) {auto r=std::make_unique<launch_result>();r->id=id;r->body=std::move(body);responses.send(std::move(r));}
    void start() {
        queue.on_new_task([&](server_task && task,bool yielding) {
            require(!yielding,"Launch boundary unexpectedly in compute yield");std::lock_guard<std::mutex> lock(mutex);
            if (task.type==SERVER_TASK_TYPE_COMPLETION) {
                last_request.at(task.id_slot)=task.id;
                if (cancel_on_pop.exchange(false)) cancel(task.id);
                if (!gate.admit(observe())) {native.unchanged();queue.defer(std::move(task));changed.notify_all();return true;}
                ++tokenizations;++selections;auto & s=slots.at(task.id_slot);
                if (s.active) {queue.defer(std::move(task));changed.notify_all();return true;}
                s.owner=task.id;s.active=true;++launches;++idle_cache_changes;
            } else if (task.type==SERVER_TASK_TYPE_CANCEL) {
                ++cancel_callbacks;for (auto & s:slots) if (s.active && s.owner==task.id_target) {native.unchanged();s.active=false;++cancelled_live;}
            } else if (task.type==SERVER_TASK_TYPE_METRICS) {
                native.unchanged();send(task.id,{{"launches",launches},{"deferred",queue.queue_tasks_deferred_size()},{"submissions",submissions}});
            } else require(task.type==SERVER_TASK_TYPE_NEXT_RESPONSE,"Unexpected launch task");
            changed.notify_all();return true;
        });
        queue.on_update_slots([&]() {
            bool active=false;{std::lock_guard<std::mutex> lock(mutex);for (const auto & s:slots) active|=s.active;}
            const bool pending=queue.queue_tasks_deferred_size()>0;if (stopping) return;
            if (gate.defer(active || pending,observe(),[&]() {
                std::lock_guard<std::mutex> lock(mutex);native.unchanged();++waits;changed.notify_all();
            },[&]() {queue.wait_for_tasks(50);},[&]() {next();})) return;
            if (pending) {queue.pop_deferred_task(-1);if (!active) return;}
            if (hold_decode && active) {queue.wait_for_tasks(50);next();return;}
            std::lock_guard<std::mutex> lock(mutex);
            for (auto & s:slots) if (s.active) {++submissions;++s.writes;s.active=false;send(s.owner,{{"owner",s.owner},{"simulated_completion",true}});}
            native.unchanged();changed.notify_all();
        });
        queue_thread=std::thread([&]() {queue.start_loop();});
        auto auth=[](const httplib::Request & r,httplib::Response & response) {if (r.get_header_value("Authorization")=="Bearer launch-fixture-only") return true;response.status=401;return false;};
        http.Post(R"(/work/([AB]))",[&,auth](const httplib::Request & r,httplib::Response & response) {
            if (!auth(r,response)) return;const int which=r.matches[1].str()=="A"?0:1;
            server_response_reader reader(queue,responses,1);server_task task(SERVER_TASK_TYPE_COMPLETION);task.id=reader.get_new_id();task.id_slot=which;reader.post_task(std::move(task));
            auto result=reader.next([&]() {return stopping || stop_request[which].load();});
            if (!result) {response.status=409;return;}response.set_content(result->to_json().dump(),"application/json");
        });
        http.Get("/metrics",[&,auth](const httplib::Request & r,httplib::Response & response) {
            if (!auth(r,response)) return;server_response_reader reader(queue,responses,1);server_task task(SERVER_TASK_TYPE_METRICS);task.id=reader.get_new_id();reader.post_task(std::move(task));
            auto result=reader.next([&]() {return stopping.load();});require(bool(result),"Metrics response missing");response.set_content(result->to_json().dump(),"application/json");
        });
        port=http.bind_to_any_port("127.0.0.1");require(port>0 && port!=8082 && port!=19082,"Owned launch fixture port unavailable");http_thread=std::thread([&]() {http.listen_after_bind();});
    }
    template<class Predicate> void until(Predicate predicate) {std::unique_lock<std::mutex> lock(mutex);require(changed.wait_for(lock,std::chrono::seconds(10),predicate),"Launch fixture event deadline");}
    auto work(const char * path) {return std::async(std::launch::async,[&,path]() {httplib::Client c("127.0.0.1",port);c.set_read_timeout(30);return c.Post(path,httplib::Headers{{"Authorization","Bearer launch-fixture-only"}},"fixture","text/plain");});}
};
int main() {
    try {
        const auto * flag=std::getenv("STRATA_REQUEST_LAUNCH_FIXTURE");require(flag && !std::strcmp(flag,"1"),"Explicit native-state launch fixture required");
        launch_fixture f;f.start();auto A=f.work("/work/A"),B=f.work("/work/B");
        f.until([&]() {return f.queue.queue_tasks_deferred_size()==2 && f.waits>0;});
        int old=0;{std::lock_guard<std::mutex> lock(f.mutex);old=f.last_request[0];require(f.launches==0 && f.tokenizations==0 && f.selections==0 && f.idle_cache_changes==0 && !f.slots[0].active && !f.slots[1].active,"Pressure mutated request launch or idle cache");}
        httplib::Client metrics("127.0.0.1",f.port);metrics.set_read_timeout(5);
        auto unauthorized=metrics.Get("/metrics");require(unauthorized && unauthorized->status==401,"Metrics auth bypass");
        auto metric=metrics.Get("/metrics",httplib::Headers{{"Authorization","Bearer launch-fixture-only"}});require(metric && metric->status==200 && json::parse(metric->body)["deferred"]==2,"Deferred requests blocked metrics");
        f.stop_request[0]=true;auto ar=A.get();require(ar && ar->status==409,"Deferred HTTP reader cancellation failed");
        f.until([&]() {return f.queue.queue_tasks_deferred_size()==1 && f.cancel_callbacks>0;});
        f.stop_request[0]=false;auto A2=f.work("/work/A");f.until([&]() {return f.last_request[0]!=old && f.queue.queue_tasks_deferred_size()==2;});f.cancel(old);
        for (int mode:{1,2,3}) {
            uint64_t previous=f.waits;f.pressure=mode;f.until([&]() {return f.waits>previous;});
            std::lock_guard<std::mutex> lock(f.mutex);require(f.launches==0 && f.tokenizations==0 && f.selections==0 && f.idle_cache_changes==0 && f.submissions==0 && f.queue.queue_tasks_deferred_size()==2,"Low commit/unknown/hysteresis admitted launch or lost owner");f.native.unchanged();
        }
        // Recovery must wake idle deferred requests without posting another task.
        f.pressure=4;f.until([&]() {return f.launches==2 && f.slots[0].active && f.slots[1].active;});
        int live_old=0;{std::lock_guard<std::mutex> lock(f.mutex);live_old=f.slots[0].owner;require(f.queue.queue_tasks_deferred_size()==0,"Healthy recovery left deferred work");}
        uint64_t previous=f.waits;f.pressure=0;f.until([&]() {return f.waits>previous;});
        f.stop_request[0]=true;auto a2=A2.get();require(a2 && a2->status==409,"Active reader cancellation failed");f.until([&]() {return f.cancelled_live==1 && !f.slots[0].active;});
        f.stop_request[0]=false;auto A3=f.work("/work/A");f.until([&]() {return f.queue.queue_tasks_deferred_size()==1 && f.last_request[0]!=live_old;});f.cancel(live_old);
        previous=f.waits;f.until([&]() {return f.waits>previous;});
        {std::lock_guard<std::mutex> lock(f.mutex);require(f.slots[1].active && f.cancelled_live==1 && f.submissions==0,"Live/deferred cancellation changed peer ownership");f.native.unchanged();}
        f.hold_decode=false;f.pressure=4;auto a3=A3.get(),b=B.get();require(a3 && b && a3->status==200 && b->status==200,"Healthy recovery failed surviving requests");
        f.until([&]() {return f.submissions==2;});
        // Deterministic cancel-post/pop/defer race: cleanup must run at dispatch too.
        f.pressure=0;f.cancel_on_pop=true;auto race=f.work("/work/A");
        f.until([&]() {return !f.cancel_on_pop && f.queue.queue_tasks_deferred_size()==0 && f.last_request[0]!=live_old && f.cancel_callbacks>=5;});
        f.stop_request[0]=true;auto rr=race.get();require(rr && rr->status==409,"Race reader did not retire");
        f.http.stop();if (f.http_thread.joinable()) f.http_thread.join();f.queue.terminate();if (f.queue_thread.joinable()) f.queue_thread.join();
        f.native.unchanged();require(f.launches==3 && f.submissions==2 && f.slots[0].writes==1 && f.slots[1].writes==1 && f.queue.queue_tasks_deferred_size()==0 && !f.slots[0].active && !f.slots[1].active,"Launch duplication or ownership leak");
        f.native.qualify_sequence_retirement();
        std::cout<<json({{"state","passed_native_state_launch_boundary_not_model_inference"},{"native_queue_and_response_reader",true},{"authenticated_loopback_HTTP",true},{"deferred_idle_recovery_without_new_task",true},{"cancel_deferred_exact_ID",true},{"cancel_post_pop_defer_race",true},{"stale_cancel_preserves_reused_owner",true},{"launches",f.launches},{"submissions",f.submissions},{"remaining_active_owners",0},{"remaining_deferred_requests",0},{"native_hybrid_Q8_recurrent_and_draft_state_preserved",true},{"native_sampler_continuation_preserved",true},{"native_partial_rollback_refused_without_mutation",true},{"native_sequence_retirement_preserves_peer",true},{"native_state_bytes",f.native.original.size()},{"native_state_comparisons",f.native.checks},{"MTP_carryover_qualified",false},{"real_model_inference",false},{"post_submission_abort_qualified",false}}).dump()<<std::endl;
        std::string command;std::getline(std::cin,command);require(command=="quit","Owned retirement command required");return 0;
    } catch (const std::exception & error) {std::cerr<<"REQUEST_LAUNCH_FAILED "<<error.what()<<std::endl;return 1;}
}
