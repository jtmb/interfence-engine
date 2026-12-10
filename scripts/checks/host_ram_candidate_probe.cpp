// Bind the existing allocation fixture to the freshly approved Windows adapter.
#include <vulkan/vulkan.h>
#include <array>
#include <charconv>
#include <cstdlib>
#include <filesystem>
#include "ggml-backend.h"

static void load_pinned_vulkan(const char * directory) {
    const auto dll = std::filesystem::path(directory) / "ggml-vulkan.dll";
    if (!ggml_backend_load(dll.string().c_str())) {
        throw std::runtime_error("Could not load the pinned Vulkan backend");
    }
}

#define ggml_backend_load_all_from_path load_pinned_vulkan
#define main host_commit_probe
#include "host_commit_native_probe.cpp"
#undef main
#undef ggml_backend_load_all_from_path

template <typename Integer>
static bool parse_integer(const char * input, Integer & value) {
    const auto end = input + std::strlen(input);
    const auto result = std::from_chars(input, end, value);
    return result.ec == std::errc() && result.ptr == end;
}

int main(int argc, char ** argv) {
    int32_t high = 0;
    uint32_t low = 0;
    const char * visible = std::getenv("GGML_VK_VISIBLE_DEVICES");
    if (argc != 5 || !parse_integer(argv[3], high) || !parse_integer(argv[4], low) ||
            !visible || std::strcmp(visible, "0") != 0) {
        return 2;
    }
    VkApplicationInfo app{};
    app.sType = VK_STRUCTURE_TYPE_APPLICATION_INFO;
    app.apiVersion = VK_API_VERSION_1_3;
    VkInstanceCreateInfo create{};
    create.sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO;
    create.pApplicationInfo = &app;
    VkInstance instance = VK_NULL_HANDLE;
    if (vkCreateInstance(&create, nullptr, &instance) != VK_SUCCESS) {
        return 3;
    }
    std::array<VkPhysicalDevice, 16> devices{};
    uint32_t count = static_cast<uint32_t>(devices.size());
    bool matches = false;
    if (vkEnumeratePhysicalDevices(instance, &count, devices.data()) == VK_SUCCESS && count) {
        VkPhysicalDeviceIDProperties id{};
        id.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_ID_PROPERTIES;
        VkPhysicalDeviceProperties2 props{};
        props.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2;
        props.pNext = &id;
        vkGetPhysicalDeviceProperties2(devices[0], &props);
        std::array<unsigned char, VK_LUID_SIZE> expected{};
        static_assert(VK_LUID_SIZE == sizeof(low) + sizeof(high));
        std::memcpy(expected.data(), &low, sizeof(low));
        std::memcpy(expected.data() + sizeof(low), &high, sizeof(high));
        matches = id.deviceLUIDValid && id.deviceNodeMask == 1 &&
                props.properties.vendorID == 0x1002 &&
                std::strcmp(props.properties.deviceName, "AMD Radeon RX 7900 XT") == 0 &&
                std::memcmp(id.deviceLUID, expected.data(), expected.size()) == 0;
    }
    vkDestroyInstance(instance, nullptr);
    if (!matches) {
        std::fputs("Vulkan index zero differs from the approved Windows adapter\n", stderr);
        return 4;
    }
    std::puts("{\"approved_vulkan_luid_matched\":true}");
    std::fflush(stdout);
    return host_commit_probe(3, argv);
}
