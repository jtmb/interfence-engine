// Persistent GPU capacity/backing isolation. No GGUF, server, shader or model.
#include <vulkan/vulkan.h>
#include "sparse_capacity_policy.hpp"
#include <algorithm>
#include <cstdio>
#include <cstring>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

static void require(bool value,const char * text) {if (!value) throw std::runtime_error(text);}
static void check(VkResult value,const char * text) {
    if (value!=VK_SUCCESS) throw std::runtime_error(std::string(text)+": "+std::to_string(value));
}
static uint32_t find_type(const VkPhysicalDeviceMemoryProperties & properties,uint32_t bits,VkMemoryPropertyFlags flags) {
    for (uint32_t i=0;i<properties.memoryTypeCount;++i)
        if ((bits&(1u<<i)) && (properties.memoryTypes[i].propertyFlags&flags)==flags) return i;
    throw std::runtime_error("Explicit memory type unsupported; no placement substitution");
}

int main(int argc,char ** argv) {
    if (argc!=3) return 2;
    VkInstance instance=VK_NULL_HANDLE;VkDevice device=VK_NULL_HANDLE;
    VkBuffer buffer=VK_NULL_HANDLE,readback=VK_NULL_HANDLE;VkDeviceMemory read_memory=VK_NULL_HANDLE;
    VkCommandPool pool=VK_NULL_HANDLE;VkFence fence=VK_NULL_HANDLE;void * mapped=nullptr;
    std::vector<VkDeviceMemory> allocations;int result=1;
    try {
        const std::string mode=argv[2];require(mode=="dense" || mode=="sparse","Explicit capacity adapter required");
        const bool sparse=mode=="sparse";
        constexpr VkDeviceSize capacity=256ULL*1024*1024,unit=64ULL*1024*1024,read_size=4ULL*1024*1024;
        VkApplicationInfo application{VK_STRUCTURE_TYPE_APPLICATION_INFO};application.apiVersion=VK_API_VERSION_1_2;
        application.pApplicationName="OwnedPersistentCapacity";
        VkInstanceCreateInfo ic{VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO};ic.pApplicationInfo=&application;
        check(vkCreateInstance(&ic,nullptr,&instance),"create instance");
        uint32_t count=0;check(vkEnumeratePhysicalDevices(instance,&count,nullptr),"enumerate device count");
        std::vector<VkPhysicalDevice> devices(count);check(vkEnumeratePhysicalDevices(instance,&count,devices.data()),"enumerate devices");
        VkPhysicalDevice physical=VK_NULL_HANDLE;unsigned matches=0;
        for (auto candidate:devices) {VkPhysicalDeviceProperties p{};vkGetPhysicalDeviceProperties(candidate,&p);
            if (std::strcmp(p.deviceName,argv[1])==0) {physical=candidate;++matches;}}
        require(matches==1,"Exact physical adapter identity required");
        VkPhysicalDeviceBufferDeviceAddressFeatures address{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_BUFFER_DEVICE_ADDRESS_FEATURES};
        VkPhysicalDeviceFeatures2 features{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2};features.pNext=&address;
        vkGetPhysicalDeviceFeatures2(physical,&features);
        require(address.bufferDeviceAddress,"Buffer device address unavailable");
        require(!sparse || (features.features.sparseBinding && features.features.sparseResidencyBuffer),"Sparse buffer residency unsupported");
        count=0;vkGetPhysicalDeviceQueueFamilyProperties(physical,&count,nullptr);
        std::vector<VkQueueFamilyProperties> families(count);vkGetPhysicalDeviceQueueFamilyProperties(physical,&count,families.data());
        uint32_t family=UINT32_MAX;
        for (uint32_t i=0;i<count;++i) if (families[i].queueCount && (families[i].queueFlags&VK_QUEUE_TRANSFER_BIT) &&
            (!sparse || (families[i].queueFlags&VK_QUEUE_SPARSE_BINDING_BIT))) {family=i;break;}
        require(family!=UINT32_MAX,"Requested transfer/sparse queue unavailable");
        const float priority=1;VkDeviceQueueCreateInfo qc{VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO};qc.queueFamilyIndex=family;qc.queueCount=1;qc.pQueuePriorities=&priority;
        address.bufferDeviceAddress=VK_TRUE;address.bufferDeviceAddressCaptureReplay=VK_FALSE;address.bufferDeviceAddressMultiDevice=VK_FALSE;
        VkPhysicalDeviceFeatures enabled{};enabled.sparseBinding=sparse;enabled.sparseResidencyBuffer=sparse;
        VkDeviceCreateInfo dc{VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO};dc.pNext=&address;dc.pEnabledFeatures=&enabled;dc.queueCreateInfoCount=1;dc.pQueueCreateInfos=&qc;
        check(vkCreateDevice(physical,&dc,nullptr,&device),"create device");VkQueue queue;vkGetDeviceQueue(device,family,0,&queue);
        VkPhysicalDeviceMemoryProperties properties{};vkGetPhysicalDeviceMemoryProperties(physical,&properties);
        VkBufferCreateInfo bc{VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO};bc.size=read_size;bc.usage=VK_BUFFER_USAGE_TRANSFER_DST_BIT;bc.sharingMode=VK_SHARING_MODE_EXCLUSIVE;
        check(vkCreateBuffer(device,&bc,nullptr,&readback),"create readback");VkMemoryRequirements rr{};vkGetBufferMemoryRequirements(device,readback,&rr);
        VkMemoryAllocateInfo ra{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO};ra.allocationSize=rr.size;
        ra.memoryTypeIndex=find_type(properties,rr.memoryTypeBits,VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT|VK_MEMORY_PROPERTY_HOST_COHERENT_BIT);
        check(vkAllocateMemory(device,&ra,nullptr,&read_memory),"allocate readback");check(vkBindBufferMemory(device,readback,read_memory,0),"bind readback");
        check(vkMapMemory(device,read_memory,0,VK_WHOLE_SIZE,0,&mapped),"map readback");
        VkCommandPoolCreateInfo pc{VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO};pc.queueFamilyIndex=family;pc.flags=VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT;
        check(vkCreateCommandPool(device,&pc,nullptr,&pool),"create command pool");
        VkCommandBufferAllocateInfo ca{VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO};ca.commandPool=pool;ca.level=VK_COMMAND_BUFFER_LEVEL_PRIMARY;ca.commandBufferCount=1;
        VkCommandBuffer command;check(vkAllocateCommandBuffers(device,&ca,&command),"allocate command");
        VkFenceCreateInfo fc{VK_STRUCTURE_TYPE_FENCE_CREATE_INFO};check(vkCreateFence(device,&fc,nullptr,&fence),"create fence");
        auto begin=[&]() {check(vkResetCommandBuffer(command,0),"reset command");VkCommandBufferBeginInfo bi{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};bi.flags=VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT;check(vkBeginCommandBuffer(command,&bi),"begin command");};
        auto submit=[&]() {check(vkEndCommandBuffer(command),"end command");check(vkResetFences(device,1,&fence),"reset fence");VkSubmitInfo si{VK_STRUCTURE_TYPE_SUBMIT_INFO};si.commandBufferCount=1;si.pCommandBuffers=&command;check(vkQueueSubmit(queue,1,&si,fence),"submit command");check(vkWaitForFences(device,1,&fence,VK_TRUE,30ULL*1000000000),"bounded command wait");};
        VkMemoryRequirements requirements{};uint32_t type=UINT32_MAX;VkDeviceSize backed=0,initialized=0;
        VkDeviceAddress stable_address=0;uint64_t verified_bytes=0,hash=0;
        auto frame=[&](const std::string & phase) {
            std::printf("{\"phase\":\"%s\",\"mode\":\"%s\",\"capacity_bytes\":%llu,\"backed_bytes\":%llu,\"initialized_bytes\":%llu,\"verified_bytes\":%llu,\"full_data_hash\":%llu,\"memory_type\":%u,\"memory_flags\":%u,\"page_alignment_bytes\":%llu,\"device_address\":%llu,\"model_loaded\":false}\n",
                phase.c_str(),mode.c_str(),(unsigned long long)capacity,(unsigned long long)backed,(unsigned long long)initialized,
                (unsigned long long)verified_bytes,(unsigned long long)hash,type,type==UINT32_MAX?0:properties.memoryTypes[type].propertyFlags,
                (unsigned long long)requirements.alignment,(unsigned long long)stable_address);std::fflush(stdout);
        };
        auto allocate=[&](VkDeviceSize target) {
            require(target>backed && target<=capacity,"Invalid backing growth");
            require(sparse_capacity::grow(capacity,backed,target,requirements.alignment)==target,"Unaligned sparse target");
            VkMemoryAllocateFlagsInfo af{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_FLAGS_INFO};af.flags=VK_MEMORY_ALLOCATE_DEVICE_ADDRESS_BIT;
            VkMemoryAllocateInfo ai{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO};ai.pNext=&af;ai.allocationSize=target-backed;ai.memoryTypeIndex=type;
            VkDeviceMemory memory;check(vkAllocateMemory(device,&ai,nullptr,&memory),"allocate persistent backing");allocations.push_back(memory);
            if (sparse) {
                VkSparseMemoryBind bind{};bind.resourceOffset=backed;bind.size=target-backed;bind.memory=memory;
                VkSparseBufferMemoryBindInfo buffer_bind{};buffer_bind.buffer=buffer;buffer_bind.bindCount=1;buffer_bind.pBinds=&bind;
                VkBindSparseInfo info{VK_STRUCTURE_TYPE_BIND_SPARSE_INFO};info.bufferBindCount=1;info.pBufferBinds=&buffer_bind;
                check(vkQueueBindSparse(queue,1,&info,VK_NULL_HANDLE),"bind sparse backing");check(vkQueueWaitIdle(queue),"complete sparse binding");
            } else check(vkBindBufferMemory(device,buffer,memory,0),"bind dense backing");
            backed=target;VkBufferDeviceAddressInfo address_info{VK_STRUCTURE_TYPE_BUFFER_DEVICE_ADDRESS_INFO};address_info.buffer=buffer;
            const auto current=vkGetBufferDeviceAddress(device,&address_info);require(current && (!stable_address || current==stable_address),"Persistent virtual address changed");stable_address=current;
        };
        frame("baseline");std::string operation;
        while (std::getline(std::cin,operation)) {
            if (operation=="quit") break;
            if (operation=="create") {
                require(!buffer,"Duplicate persistent buffer");bc.size=capacity;
                bc.usage=VK_BUFFER_USAGE_STORAGE_BUFFER_BIT|VK_BUFFER_USAGE_TRANSFER_SRC_BIT|VK_BUFFER_USAGE_TRANSFER_DST_BIT|VK_BUFFER_USAGE_SHADER_DEVICE_ADDRESS_BIT;
                bc.flags=sparse?VK_BUFFER_CREATE_SPARSE_BINDING_BIT|VK_BUFFER_CREATE_SPARSE_RESIDENCY_BIT:0;
                check(vkCreateBuffer(device,&bc,nullptr,&buffer),"create persistent capacity");vkGetBufferMemoryRequirements(device,buffer,&requirements);
                require(requirements.size==capacity && unit%requirements.alignment==0,"Unexpected persistent capacity/alignment");
                type=find_type(properties,requirements.memoryTypeBits,VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT|VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT|VK_MEMORY_PROPERTY_HOST_COHERENT_BIT);
            } else if (operation=="allocate") {
                require(buffer && !backed,"Create before initial backing");allocate(sparse?unit:capacity);
            } else if (operation=="grow") {
                require(sparse && initialized==backed,"Growth requires verified previous prefix");allocate(std::min(capacity,backed+unit));
            } else if (operation=="verify") {
                require(buffer && backed,"No backed persistent data");
                if (initialized<backed) {begin();for (VkDeviceSize offset=initialized;offset<backed;offset+=unit)
                    vkCmdFillBuffer(command,buffer,offset,unit,0x12345670u+uint32_t(offset/unit));submit();initialized=backed;}
                verified_bytes=0;hash=1469598103934665603ULL;
                for (VkDeviceSize offset=0;offset<backed;offset+=read_size) {
                    begin();VkMemoryBarrier available{VK_STRUCTURE_TYPE_MEMORY_BARRIER};
                    available.srcAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT|VK_ACCESS_HOST_READ_BIT;
                    available.dstAccessMask=VK_ACCESS_TRANSFER_READ_BIT|VK_ACCESS_TRANSFER_WRITE_BIT;
                    vkCmdPipelineBarrier(command,VK_PIPELINE_STAGE_TRANSFER_BIT|VK_PIPELINE_STAGE_HOST_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT,0,1,&available,0,nullptr,0,nullptr);
                    VkBufferCopy copy{offset,0,std::min(read_size,backed-offset)};vkCmdCopyBuffer(command,buffer,readback,1,&copy);
                    VkMemoryBarrier barrier{VK_STRUCTURE_TYPE_MEMORY_BARRIER};barrier.srcAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT;barrier.dstAccessMask=VK_ACCESS_HOST_READ_BIT;
                    vkCmdPipelineBarrier(command,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_HOST_BIT,0,1,&barrier,0,nullptr,0,nullptr);submit();
                    const auto words=static_cast<const uint32_t *>(mapped);
                    for (size_t i=0;i<copy.size/4;++i) {const uint32_t expected=0x12345670u+uint32_t((offset+i*4)/unit);require(words[i]==expected,"Persistent prefix/data mismatch");hash=(hash^words[i])*1099511628211ULL;}
                    verified_bytes+=copy.size;
                }
            } else if (operation=="release") {
                check(vkDeviceWaitIdle(device),"quiescent persistent release");vkDestroyBuffer(device,buffer,nullptr);buffer=VK_NULL_HANDLE;
                for (auto memory:allocations) vkFreeMemory(device,memory,nullptr);allocations.clear();backed=initialized=0;
            } else require(operation=="idle","Unsupported capacity operation");
            frame(operation);
        }
        result=0;
    } catch (const std::exception & error) {std::fprintf(stderr,"Persistent capacity probe failed: %s\n",error.what());}
    if (device) {
        vkDeviceWaitIdle(device);if (buffer) vkDestroyBuffer(device,buffer,nullptr);
        for (auto memory:allocations) vkFreeMemory(device,memory,nullptr);
        if (mapped) vkUnmapMemory(device,read_memory);if (readback) vkDestroyBuffer(device,readback,nullptr);
        if (read_memory) vkFreeMemory(device,read_memory,nullptr);if (fence) vkDestroyFence(device,fence,nullptr);
        if (pool) vkDestroyCommandPool(device,pool,nullptr);vkDestroyDevice(device,nullptr);
    }
    if (instance) vkDestroyInstance(instance,nullptr);return result;
}
