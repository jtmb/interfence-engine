// Direct driver-call attribution; no GGML/model/server/shader compilation.
#include <vulkan/vulkan.h>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>
#include "native_retirement_policy.hpp"

static void require(bool ok,const char * text) { if (!ok) throw std::runtime_error(text); }
static void check(VkResult result,const char * text) {
    if (result!=VK_SUCCESS) throw std::runtime_error(std::string(text)+": VkResult="+std::to_string(result));
}
static uint32_t memory_type(const VkPhysicalDeviceMemoryProperties & properties,uint32_t bits,
                            VkMemoryPropertyFlags required,VkMemoryPropertyFlags forbidden=0) {
    for (uint32_t i=0;i<properties.memoryTypeCount;++i)
        if ((bits&(1u<<i)) && (properties.memoryTypes[i].propertyFlags&required)==required &&
            !(properties.memoryTypes[i].propertyFlags&forbidden)) return i;
    throw std::runtime_error("No compatible explicit native memory type; unsupported, not silently substituted");
}

static void transfer_check(VkDevice device,VkQueue queue,uint32_t family,VkBuffer source,VkDeviceSize bytes,
                           const VkPhysicalDeviceMemoryProperties & properties) {
    VkBuffer staging=VK_NULL_HANDLE;VkDeviceMemory memory=VK_NULL_HANDLE;
    VkCommandPool pool=VK_NULL_HANDLE;VkFence fence=VK_NULL_HANDLE;void * mapped=nullptr;
    try {
        VkBufferCreateInfo info{VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO};info.size=16;
        info.usage=VK_BUFFER_USAGE_TRANSFER_DST_BIT;info.sharingMode=VK_SHARING_MODE_EXCLUSIVE;
        check(vkCreateBuffer(device,&info,nullptr,&staging),"create tiny transfer staging");
        VkMemoryRequirements requirements{};vkGetBufferMemoryRequirements(device,staging,&requirements);
        VkMemoryAllocateInfo allocation{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO};allocation.allocationSize=requirements.size;
        allocation.memoryTypeIndex=memory_type(properties,requirements.memoryTypeBits,
            VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT|VK_MEMORY_PROPERTY_HOST_COHERENT_BIT);
        check(vkAllocateMemory(device,&allocation,nullptr,&memory),"allocate tiny transfer staging");
        check(vkBindBufferMemory(device,staging,memory,0),"bind tiny transfer staging");
        VkCommandPoolCreateInfo pool_info{VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO};pool_info.queueFamilyIndex=family;
        check(vkCreateCommandPool(device,&pool_info,nullptr,&pool),"create transfer pool");
        VkCommandBufferAllocateInfo command_info{VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO};
        command_info.commandPool=pool;command_info.level=VK_COMMAND_BUFFER_LEVEL_PRIMARY;command_info.commandBufferCount=1;
        VkCommandBuffer command=VK_NULL_HANDLE;check(vkAllocateCommandBuffers(device,&command_info,&command),"allocate transfer command");
        VkCommandBufferBeginInfo begin{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};begin.flags=VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT;
        check(vkBeginCommandBuffer(command,&begin),"begin transfer");
        vkCmdFillBuffer(command,source,0,bytes,0xABCD1234u);
        VkMemoryBarrier barrier{VK_STRUCTURE_TYPE_MEMORY_BARRIER};barrier.srcAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT;
        barrier.dstAccessMask=VK_ACCESS_TRANSFER_READ_BIT;
        vkCmdPipelineBarrier(command,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT,0,1,&barrier,0,nullptr,0,nullptr);
        const VkBufferCopy copies[]={{0,0,4},{bytes-4,4,4}};vkCmdCopyBuffer(command,source,staging,2,copies);
        barrier.dstAccessMask=VK_ACCESS_HOST_READ_BIT;
        vkCmdPipelineBarrier(command,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_HOST_BIT,0,1,&barrier,0,nullptr,0,nullptr);
        check(vkEndCommandBuffer(command),"end transfer");
        VkFenceCreateInfo fence_info{VK_STRUCTURE_TYPE_FENCE_CREATE_INFO};check(vkCreateFence(device,&fence_info,nullptr,&fence),"create transfer fence");
        VkSubmitInfo submit{VK_STRUCTURE_TYPE_SUBMIT_INFO};submit.commandBufferCount=1;submit.pCommandBuffers=&command;
        check(vkQueueSubmit(queue,1,&submit,fence),"submit transfer");
        check(vkWaitForFences(device,1,&fence,VK_TRUE,30ULL*1000*1000*1000),"bounded transfer completion");
        check(vkMapMemory(device,memory,0,VK_WHOLE_SIZE,0,&mapped),"map tiny readback");
        const auto words=static_cast<uint32_t *>(mapped);
        require(words[0]==0xABCD1234u && words[1]==0xABCD1234u,"GPU fill/copy endpoint verification failed");
    } catch (...) {
        // The parent owns the child Job and its deadline; no unrelated device/process is controlled.
        vkDeviceWaitIdle(device);
        if (mapped) vkUnmapMemory(device,memory);
        if (fence) vkDestroyFence(device,fence,nullptr);
        if (pool) vkDestroyCommandPool(device,pool,nullptr);
        if (staging) vkDestroyBuffer(device,staging,nullptr);
        if (memory) vkFreeMemory(device,memory,nullptr);
        throw;
    }
    vkUnmapMemory(device,memory);vkDestroyFence(device,fence,nullptr);
    vkDestroyCommandPool(device,pool,nullptr);vkDestroyBuffer(device,staging,nullptr);vkFreeMemory(device,memory,nullptr);
}

int main(int argc,char ** argv) {
    if (argc!=7) return 2;
    VkInstance instance=VK_NULL_HANDLE;VkDevice device=VK_NULL_HANDLE;VkBuffer buffer=VK_NULL_HANDLE;
    VkDeviceMemory memory=VK_NULL_HANDLE;void * mapped=nullptr;int result=1;
    try {
        const VkDeviceSize bytes=std::stoull(argv[2]);require(bytes>=64ULL*1024*1024 && bytes<=256ULL*1024*1024 && !(bytes&(bytes-1)),"Explicit bounded64..256MiB unit required");
        const std::string kind=argv[3],address_mode=argv[4];
        require(kind=="device-local" || kind=="host-visible","Unknown memory type policy");
        require(address_mode=="on" || address_mode=="off","Explicit device-address feature required");
        const bool address=address_mode=="on";
        const std::string residency=argv[5];require(residency=="default" || residency=="pageable","Unknown residency feature policy");
        const bool pageable_enabled=residency=="pageable";
        const std::string retirement=argv[6];
        require(retirement=="direct" || retirement=="explicit-destroy-first" || retirement=="implicit-destroy-first" ||
            retirement=="explicit-memory-first" || retirement=="implicit-memory-first","Unknown retirement policy");
        const bool hold_mapping=retirement!="direct";
        require(!hold_mapping || kind=="host-visible","Persistent mapping requires actual host-visible memory");
        const native_retirement::policy release_policy{
            retirement=="direct" || retirement=="explicit-destroy-first" || retirement=="explicit-memory-first",
            retirement=="explicit-memory-first" || retirement=="implicit-memory-first"};
        VkApplicationInfo application{VK_STRUCTURE_TYPE_APPLICATION_INFO};application.pApplicationName="OwnedAllocationAttribution";
        application.apiVersion=VK_API_VERSION_1_2;
        VkInstanceCreateInfo create{VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO};create.pApplicationInfo=&application;
        check(vkCreateInstance(&create,nullptr,&instance),"vkCreateInstance");
        uint32_t count=0;check(vkEnumeratePhysicalDevices(instance,&count,nullptr),"enumerate physical devices");
        std::vector<VkPhysicalDevice> devices(count);check(vkEnumeratePhysicalDevices(instance,&count,devices.data()),"read physical devices");
        VkPhysicalDevice physical=VK_NULL_HANDLE;VkPhysicalDeviceProperties properties{};unsigned matches=0;
        for (auto candidate:devices) {
            VkPhysicalDeviceProperties p{};vkGetPhysicalDeviceProperties(candidate,&p);
            if (std::strcmp(p.deviceName,argv[1])==0) {physical=candidate;properties=p;++matches;}
        }
        require(matches==1,"Exact unambiguous physical adapter identity required");
        VkPhysicalDeviceMemoryProperties memory_properties{};vkGetPhysicalDeviceMemoryProperties(physical,&memory_properties);
        VkPhysicalDeviceBufferDeviceAddressFeatures supported{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_BUFFER_DEVICE_ADDRESS_FEATURES};
        VkPhysicalDevicePageableDeviceLocalMemoryFeaturesEXT pageable_feature{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PAGEABLE_DEVICE_LOCAL_MEMORY_FEATURES_EXT};
        VkPhysicalDeviceMemoryPriorityFeaturesEXT priority_feature{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_MEMORY_PRIORITY_FEATURES_EXT};
        supported.pNext=&pageable_feature;pageable_feature.pNext=&priority_feature;
        VkPhysicalDeviceFeatures2 features{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2};features.pNext=&supported;
        vkGetPhysicalDeviceFeatures2(physical,&features);require(!address || supported.bufferDeviceAddress,"Device-address feature unsupported");
        count=0;vkGetPhysicalDeviceQueueFamilyProperties(physical,&count,nullptr);
        std::vector<VkQueueFamilyProperties> families(count);vkGetPhysicalDeviceQueueFamilyProperties(physical,&count,families.data());
        uint32_t family=UINT32_MAX;
        for (uint32_t i=0;i<count;++i) if (families[i].queueCount && (families[i].queueFlags&VK_QUEUE_TRANSFER_BIT)) {family=i;break;}
        require(family!=UINT32_MAX,"Transfer queue unavailable");
        count=0;check(vkEnumerateDeviceExtensionProperties(physical,nullptr,&count,nullptr),"enumerate device extensions");
        std::vector<VkExtensionProperties> extensions(count);check(vkEnumerateDeviceExtensionProperties(physical,nullptr,&count,extensions.data()),"read device extensions");
        bool pageable=false,priority=false;
        for (const auto & ext:extensions) {
            pageable|=std::strcmp(ext.extensionName,"VK_EXT_pageable_device_local_memory")==0;
            priority|=std::strcmp(ext.extensionName,"VK_EXT_memory_priority")==0;
        }
        require(!pageable_enabled || (pageable && priority && pageable_feature.pageableDeviceLocalMemory && priority_feature.memoryPriority),
                "Pageable residency and dependency features unsupported; no substitution");
        const float weight=1.0f;VkDeviceQueueCreateInfo queue_info{VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO};
        queue_info.queueFamilyIndex=family;queue_info.queueCount=1;queue_info.pQueuePriorities=&weight;
        VkPhysicalDeviceBufferDeviceAddressFeatures enabled{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_BUFFER_DEVICE_ADDRESS_FEATURES};enabled.bufferDeviceAddress=address;
        VkPhysicalDevicePageableDeviceLocalMemoryFeaturesEXT enable_pageable{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PAGEABLE_DEVICE_LOCAL_MEMORY_FEATURES_EXT};enable_pageable.pageableDeviceLocalMemory=pageable_enabled;
        VkPhysicalDeviceMemoryPriorityFeaturesEXT enable_priority{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_MEMORY_PRIORITY_FEATURES_EXT};enable_priority.memoryPriority=pageable_enabled;
        const char * extension_names[]={VK_EXT_PAGEABLE_DEVICE_LOCAL_MEMORY_EXTENSION_NAME,VK_EXT_MEMORY_PRIORITY_EXTENSION_NAME};
        if (pageable_enabled) {enabled.pNext=&enable_pageable;enable_pageable.pNext=&enable_priority;}
        VkDeviceCreateInfo device_info{VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO};device_info.queueCreateInfoCount=1;device_info.pQueueCreateInfos=&queue_info;device_info.pNext=&enabled;
        if (pageable_enabled) {device_info.enabledExtensionCount=2;device_info.ppEnabledExtensionNames=extension_names;}
        check(vkCreateDevice(physical,&device_info,nullptr,&device),"vkCreateDevice");
        VkQueue queue=VK_NULL_HANDLE;vkGetDeviceQueue(device,family,0,&queue);
        VkMemoryRequirements requirements{};uint32_t type=UINT32_MAX;bool bound=false,verified=false;
        bool mapped_at_release=false,unmap_performed=false;
        auto frame=[&](const std::string & phase) {
            const auto flags=type==UINT32_MAX ? 0 : memory_properties.memoryTypes[type].propertyFlags;
            const auto heap=type==UINT32_MAX ? UINT32_MAX : memory_properties.memoryTypes[type].heapIndex;
            std::printf("{\"phase\":\"%s\",\"requested_bytes\":%llu,\"allocation_bytes\":%llu,\"memory_type\":%u,\"memory_flags\":%u,\"heap\":%u,\"buffer_alive\":%s,\"memory_alive\":%s,\"device_alive\":%s,\"bound\":%s,\"mapped\":%s,\"GPU_endpoint_check\":%s,\"device_address_enabled\":%s,\"pageable_extension_supported\":%s,\"priority_extension_supported\":%s,\"vendor_id\":%u,\"device_id\":%u,\"driver_version\":%u,\"memory_types\":[",
                phase.c_str(),(unsigned long long)bytes,(unsigned long long)requirements.size,type,flags,heap,
                buffer ? "true":"false",memory ? "true":"false",device ? "true":"false",bound ? "true":"false",
                mapped ? "true":"false",verified ? "true":"false",address ? "true":"false",pageable ? "true":"false",priority ? "true":"false",properties.vendorID,properties.deviceID,properties.driverVersion);
            for (uint32_t i=0;i<memory_properties.memoryTypeCount;++i)
                std::printf("%s{\"index\":%u,\"heap\":%u,\"flags\":%u}",i ? ",":"",i,memory_properties.memoryTypes[i].heapIndex,memory_properties.memoryTypes[i].propertyFlags);
            std::printf("],\"pageable_feature_enabled\":%s,\"memory_priority_enabled\":%s,\"hold_mapping\":%s,\"explicit_unmap_policy\":%s,\"memory_first_policy\":%s,\"mapped_at_release\":%s,\"explicit_unmap_performed\":%s}\n",
                pageable_enabled ? "true":"false",pageable_enabled ? "true":"false",hold_mapping ? "true":"false",
                release_policy.explicit_unmap ? "true":"false",release_policy.memory_first ? "true":"false",
                mapped_at_release ? "true":"false",unmap_performed ? "true":"false");std::fflush(stdout);
        };
        frame("baseline");std::string command;
        while (std::getline(std::cin,command)) {
            if (command=="quit") break;
            require(device!=VK_NULL_HANDLE || command=="idle","Device already retired");
            if (command=="create") {
                require(!buffer && !memory,"Previous resource not released");
                VkBufferCreateInfo info{VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO};info.size=bytes;info.sharingMode=VK_SHARING_MODE_EXCLUSIVE;
                info.usage=VK_BUFFER_USAGE_STORAGE_BUFFER_BIT|VK_BUFFER_USAGE_TRANSFER_DST_BIT|VK_BUFFER_USAGE_TRANSFER_SRC_BIT;
                if (address) info.usage|=VK_BUFFER_USAGE_SHADER_DEVICE_ADDRESS_BIT;
                check(vkCreateBuffer(device,&info,nullptr,&buffer),"vkCreateBuffer");
                vkGetBufferMemoryRequirements(device,buffer,&requirements);
                type=memory_type(memory_properties,requirements.memoryTypeBits,
                    VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT|(kind=="host-visible" ? VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT|VK_MEMORY_PROPERTY_HOST_COHERENT_BIT : 0),
                    kind=="device-local" ? VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT : 0);
                verified=false;
            } else if (command=="allocate") {
                require(buffer && !memory,"Create buffer before allocating");
                VkMemoryAllocateFlagsInfo flags{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_FLAGS_INFO};flags.flags=address ? VK_MEMORY_ALLOCATE_DEVICE_ADDRESS_BIT : 0;
                VkMemoryPriorityAllocateInfoEXT priority_info{VK_STRUCTURE_TYPE_MEMORY_PRIORITY_ALLOCATE_INFO_EXT};priority_info.priority=0.5f;
                if (pageable_enabled) flags.pNext=&priority_info;
                VkMemoryAllocateInfo info{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO};info.allocationSize=requirements.size;info.memoryTypeIndex=type;
                if (address) info.pNext=&flags;
                else if (pageable_enabled) info.pNext=&priority_info;
                check(vkAllocateMemory(device,&info,nullptr,&memory),"vkAllocateMemory");
            } else if (command=="bind") {
                require(buffer && memory && !bound,"One unbound buffer/memory pair required");
                check(vkBindBufferMemory(device,buffer,memory,0),"vkBindBufferMemory");bound=true;
            } else if (command=="map") {
                require(memory && !mapped,"One unmapped allocation required");
                require(memory_properties.memoryTypes[type].propertyFlags&VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT,"Explicit mapping unsupported for this memory type");
                check(vkMapMemory(device,memory,0,VK_WHOLE_SIZE,0,&mapped),"vkMapMemory");
            } else if (command=="unmap") {
                require(mapped!=nullptr,"No mapped allocation");vkUnmapMemory(device,memory);mapped=nullptr;
            } else if (command=="fill-check") {
                // Keeping coherent memory mapped is legal; the CPU must not
                // access it concurrently. This fixture performs no such access.
                require(bound,"Bound buffer required for independent transfer check");
                transfer_check(device,queue,family,buffer,bytes,memory_properties);verified=true;
            } else if (command=="release") {
                require(buffer && memory && bound,"One exact live resource pair required for retirement");
                check(vkDeviceWaitIdle(device),"quiescent release");
                mapped_at_release=mapped!=nullptr;unmap_performed=false;
                struct operations {
                    VkDevice device;VkBuffer & buffer;VkDeviceMemory & memory;void * & mapped;bool & unmap_performed;
                    void unmap() {vkUnmapMemory(device,memory);mapped=nullptr;unmap_performed=true;}
                    void free_memory() {vkFreeMemory(device,memory,nullptr);memory=VK_NULL_HANDLE;mapped=nullptr;}
                    void destroy_buffer() {vkDestroyBuffer(device,buffer,nullptr);buffer=VK_NULL_HANDLE;}
                } actions{device,buffer,memory,mapped,unmap_performed};
                native_retirement::retire(release_policy,mapped_at_release,actions);
                bound=false;
            } else if (command=="flush-deferred") {
                // No memory allocation, graph reset, model data or device teardown.
                // Tests the observed driver's deferred-free progress at a benign
                // buffer API call after quiescent release of an owned allocation.
                require(!buffer && !memory && !mapped,"Flush only after synthetic resource retirement");
                VkBuffer temporary=VK_NULL_HANDLE;
                VkBufferCreateInfo info{VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO};info.size=256;
                info.usage=VK_BUFFER_USAGE_TRANSFER_DST_BIT;info.sharingMode=VK_SHARING_MODE_EXCLUSIVE;
                check(vkCreateBuffer(device,&info,nullptr,&temporary),"deferred-free progress buffer");
                vkDestroyBuffer(device,temporary,nullptr);
            } else if (command=="device-destroy") {
                require(!buffer && !memory,"Release resource before destroying synthetic device");
                vkDestroyDevice(device,nullptr);device=VK_NULL_HANDLE;
            } else require(command=="idle","Unsupported direct-driver operation");
            frame(command);
        }
        result=0;
    } catch (const std::exception & error) {std::fprintf(stderr,"Direct Vulkan allocation probe failed: %s\n",error.what());}
    if (device) {
        vkDeviceWaitIdle(device);if (mapped) vkUnmapMemory(device,memory);
        if (buffer) vkDestroyBuffer(device,buffer,nullptr);
        if (memory) vkFreeMemory(device,memory,nullptr);
        vkDestroyDevice(device,nullptr);
    }
    if (instance) vkDestroyInstance(instance,nullptr);
    return result;
}
