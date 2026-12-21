#include <Headers/kern_api.hpp>
#include <Headers/kern_devinfo.hpp>
#include <Headers/kern_iokit.hpp>
#include <Headers/plugin_start.hpp>

static bool eligible;
static const char *disableArgs[] = {"-yogawexgmsoff"};
static const char *paths[] = {
    "/Library/Extensions/AppleIntelTGLGraphics.kext/Contents/MacOS/AppleIntelTGLGraphics"
};
static KernelPatcher::KextInfo target {
    "com.apple.driver.AppleIntelTGLGraphics", paths, 1, {true, false, false, true}
};
static const uint8_t original[] = {
    0x44,0x0f,0xb7,0xf0,0x41,0x81,0xe6,0x00,0xff,0x00,0x00,0x49,0xc1,0xe6,0x11
};
static const uint8_t replacement[] = {
    0x49,0xc7,0xc6,0x00,0x00,0xc0,0x03,0x90,0x90,0x90,0x90,0x90,0x90,0x90,0x90
};
static_assert(sizeof(original) == sizeof(replacement), "patch length");

static void checkHardware(void *, KernelPatcher &) {
    eligible = false;
    if (getKernelVersion() != KernelVersion::Tahoe || getKernelMinorVersion() != 6) return;
    auto *info = DeviceInfo::create();
    if (!info) return;
    if (auto *gpu = info->videoBuiltin) {
        const auto vendor = WIOKit::readPCIConfigValue(gpu, WIOKit::kIOPCIConfigVendorID, 0, 16);
        const auto device = WIOKit::readPCIConfigValue(gpu, WIOKit::kIOPCIConfigDeviceID, 0, 16);
        const auto ggc = WIOKit::readPCIConfigValue(gpu, WIOKit::kIOPCIConfigGraphicsControl, 0, 16);
        eligible = vendor == 0x8086 && device == 0x46a6 && ggc == 0xfec1;
        gpu->setProperty("YogaWexGMSHardwareEligible", eligible);
        SYSLOG("yogawexgms", "vendor=%04x device=%04x GGC=%04x eligible=%d", vendor, device, ggc, eligible);
    }
    DeviceInfo::deleter(info);
}

static void patchLoaded(void *, KernelPatcher &patcher, size_t index, mach_vm_address_t address, size_t size) {
    if (!eligible || target.loadIndex == KernelPatcher::KextInfo::Unloaded || index != target.loadIndex) return;
    auto *root = IORegistryEntry::getRegistryRoot();
    root->setProperty("YogaWexGMSApplied", false);
    patcher.clearError();
    const auto function = patcher.solveSymbol(index, "__ZN15IGMemoryManager12initSegmentsEv", address, size);
    const bool resolved = function && patcher.getError() == KernelPatcher::Error::NoError;
    patcher.clearError();
    constexpr size_t offset = 0x40;
    constexpr size_t length = sizeof(original);
    if (!resolved || size < offset + length + 1 || function < address ||
        function - address > size - offset - length - 1) {
        SYSLOG("yogawexgms", "symbol/range mismatch; no write");
        return;
    }
    auto *site = reinterpret_cast<uint8_t *>(function + offset);
    bool verified = !memcmp(site, replacement, length);
    if (!verified) {
        if (memcmp(site, original, length)) {
            SYSLOG("yogawexgms", "instruction mismatch; no write");
            return;
        }
        KernelPatcher::LookupPatch patch {&target, original, replacement, length, 1};
        patcher.applyLookupPatch(&patch, site, length + 1);
        verified = patcher.getError() == KernelPatcher::Error::NoError && !memcmp(site, replacement, length);
        patcher.clearError();
    }
    root->setProperty("YogaWexGMSApplied", verified);
    if (verified) root->setProperty("YogaWexGMSBytes", 0x03c00000ULL, 64);
    SYSLOG("yogawexgms", "accelerator 60MiB reservation verified=%d", verified);
}

PluginConfiguration ADDPR(config) {
    xStringify(PRODUCT_NAME), parseModuleVersion(xStringify(MODULE_VERSION)),
    LiluAPI::AllowNormal, disableArgs, 1, nullptr, 0, nullptr, 0,
    KernelVersion::Tahoe, KernelVersion::Tahoe,
    []() {
        lilu.onPatcherLoadForce(checkHardware);
        lilu.onKextLoadForce(&target, 1, patchLoaded);
    }
};

extern "C" {
extern kern_return_t _start(kmod_info_t *, void *);
extern kern_return_t _stop(kmod_info_t *, void *);
extern kern_return_t YogaWexGMS_kern_start(kmod_info_t *, void *);
extern kern_return_t YogaWexGMS_kern_stop(kmod_info_t *, void *);
__attribute__((visibility("default"))) KMOD_EXPLICIT_DECL(org.yoga.YogaWexGMS, "1.0.0", _start, _stop)
__attribute__((visibility("hidden"))) kmod_start_func_t *_realmain = YogaWexGMS_kern_start;
__attribute__((visibility("hidden"))) kmod_stop_func_t *_antimain = YogaWexGMS_kern_stop;
__attribute__((visibility("hidden"))) int _kext_apple_cc = __APPLE_CC__;
}
