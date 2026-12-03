#include <android/log.h>
#include <arpa/inet.h>
#include <dlfcn.h>
#include <jni.h>
#include <link.h>
#include <netinet/in.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>

#define LOG_TAG "MWOffline"
#define LOGI(...) __android_log_print(ANDROID_LOG_INFO, LOG_TAG, __VA_ARGS__)
#define LOGE(...) __android_log_print(ANDROID_LOG_ERROR, LOG_TAG, __VA_ARGS__)

// Verified IL2CPP RVAs for Modern Warships v0.43.4 (arm64-v8a)
static constexpr uintptr_t RVA_UIENDROUND_ONSETUP           = 0x1325224;
static constexpr uintptr_t RVA_BACKEND_GETPLAYERDATA        = 0x12edadc;
static constexpr uintptr_t RVA_BACKEND_GETPLAYERINVENTORY   = 0x12edc20;
static constexpr uintptr_t RVA_BACKEND_GETPLAYERSTATISTICS  = 0x12efadc;
static constexpr uintptr_t RVA_UISHIPCUST_CLASS_FILTER      = 0x139d660; // b.ne 0x139d618 (0x54fffdc1)
static constexpr uintptr_t RVA_UNITBOT_SETUPCOMBAT          = 0x13cef0c;
static constexpr uintptr_t RVA_MAPCONSTRAIN_SETSIZE         = 0x1309830;
static constexpr uintptr_t RVA_SPAWNSYSTEM_GETSPAWNPOINT    = 0x130d998;

static JavaVM* g_vm = nullptr;
static void* g_backend_manager = nullptr;

typedef void (*fn_OnSetup_t)(void* self, void* method);
typedef void (*fn_GetPlayerData_t)(void* self, void* callback, void* method);
typedef void (*fn_GetPlayerInventory_t)(void* self, void* callback, void* method);
typedef void (*fn_GetPlayerStatistics_t)(void* self, void* callback, void* method);
typedef void (*fn_UnitBotSetupCombat_t)(void* self, void* method);
typedef void (*fn_SetConstrainSize_t)(void* self, float size, void* method);
typedef void* (*fn_GetSpawnPoint_t)(void* self, int32_t index, void* method);

static fn_OnSetup_t orig_OnSetup = nullptr;
static fn_GetPlayerData_t orig_GetPlayerData = nullptr;
static fn_GetPlayerInventory_t fn_GetPlayerInventory = nullptr;
static fn_GetPlayerStatistics_t fn_GetPlayerStatistics = nullptr;
static fn_UnitBotSetupCombat_t orig_UnitBotSetupCombat = nullptr;
static fn_SetConstrainSize_t orig_SetConstrainSize = nullptr;
static fn_GetSpawnPoint_t orig_GetSpawnPoint = nullptr;

// IL2CPP API types
typedef void* (*il2cpp_domain_get_t)();
typedef void* (*il2cpp_thread_attach_t)(void* domain);
typedef void** (*il2cpp_domain_get_assemblies_t)(void* domain, size_t* size);
typedef void* (*il2cpp_assembly_get_image_t)(void* assembly);
typedef const char* (*il2cpp_image_get_name_t)(void* image);
typedef void* (*il2cpp_class_from_name_t)(void* image, const char* namespaze, const char* name);
typedef void* (*il2cpp_class_get_property_from_name_t)(void* klass, const char* name);
typedef void* (*il2cpp_property_get_set_method_t)(void* prop);
typedef void* (*il2cpp_string_new_t)(const char* str);
typedef const uint16_t* (*il2cpp_string_chars_t)(void* str);
typedef int32_t (*il2cpp_string_length_t)(void* str);
typedef void* (*il2cpp_class_get_method_from_name_t)(void* klass, const char* name, int argsCount);
typedef void* (*il2cpp_class_get_field_from_name_t)(void* klass, const char* name);
typedef void (*il2cpp_field_static_get_value_t)(void* field, void* value);
typedef void (*il2cpp_field_get_value_t)(void* obj, void* field, void* value);
typedef void* (*il2cpp_object_unbox_t)(void* obj);
typedef void* (*il2cpp_runtime_invoke_t)(void* method, void* obj, void** params, void** exc);

struct Vec3 { float x, y, z; };
struct Quat { float x, y, z, w; };

typedef void* (*fn_InstantiateShip_t)(
    void* self, void* shipName, void* equipmentDict, void* upgrades,
    void* shipCustomization, void* consumables, Vec3 position, Quat rotation,
    bool networkSpawn, bool bot, void* method);
typedef void (*fn_InstallSubsystem_t)(void* self, void* subsystemName, void* upgrades, void* method);

static fn_InstantiateShip_t orig_InstantiateShip = nullptr;
static fn_InstallSubsystem_t orig_InstallSubsystem = nullptr;
static il2cpp_string_new_t g_string_new = nullptr;
static il2cpp_string_chars_t g_string_chars = nullptr;
static il2cpp_string_length_t g_string_length = nullptr;
static il2cpp_runtime_invoke_t g_runtime_invoke = nullptr;
static il2cpp_object_unbox_t g_object_unbox = nullptr;
static void* g_get_active_scene_method = nullptr;
static void* g_scene_get_name_method = nullptr;

// Built-in popup (UI.UIOverlay.Instance.OverlayMessage.ShowMessage) & mode hooks
typedef void (*fn_EnterGame_t)(void* self, bool online, void* method);
typedef void (*fn_CreateCustomGame_t)(void* self, bool forceOffline, void* method);

static fn_EnterGame_t orig_EnterGame = nullptr;
static fn_CreateCustomGame_t orig_CreateCustomGame = nullptr;
static il2cpp_field_static_get_value_t g_field_static_get_value = nullptr;
static il2cpp_field_get_value_t g_field_get_value = nullptr;
static void* g_overlay_instance_field = nullptr;
static void* g_overlay_msg_field = nullptr;
static void* g_show_message_method = nullptr;

static void show_private_server_popup() {
    if (!g_runtime_invoke || !g_field_static_get_value || !g_field_get_value ||
        !g_overlay_instance_field || !g_overlay_msg_field || !g_show_message_method || !g_string_new) {
        LOGE("Cannot show UIOverlayMessage popup: missing IL2CPP refs");
        return;
    }
    void* overlay_instance = nullptr;
    g_field_static_get_value(g_overlay_instance_field, &overlay_instance);
    if (!overlay_instance) {
        LOGE("UIOverlay.Instance is null");
        return;
    }
    void* overlay_msg = nullptr;
    g_field_get_value(overlay_instance, g_overlay_msg_field, &overlay_msg);
    if (!overlay_msg) {
        LOGE("UIOverlay.OverlayMessage is null");
        return;
    }
    uint8_t state = 1;
    uint8_t possible_leave = 1;
    void* hdr = g_string_new("Private Server");
    void* msg = g_string_new("Mode ini tidak tersedia dalam private server.");
    void* btn = g_string_new("OK");
    void* params[6] = { &state, hdr, msg, nullptr, btn, &possible_leave };
    void* exc = nullptr;
    g_runtime_invoke(g_show_message_method, overlay_msg, params, &exc);
    if (exc) {
        LOGE("Exception invoking UIOverlayMessage.ShowMessage");
    } else {
        LOGI("Displayed built-in UIOverlayMessage popup for unavailable mode");
    }
}

static void hook_PhotonMatchmaking_EnterGame(void* self, bool online, void* method) {
    if (online) {
        LOGI("Blocked Online Mode -> showing built-in popup");
        show_private_server_popup();
        return;
    }
    if (orig_EnterGame) {
        orig_EnterGame(self, online, method);
    }
}

static void hook_PhotonMatchmaking_CreateCustomGame(void* self, bool forceOffline, void* method) {
    LOGI("Blocked Custom Room -> showing built-in popup");
    show_private_server_popup();
}

static bool is_storm_scene() {
    if (!g_runtime_invoke || !g_object_unbox || !g_get_active_scene_method ||
        !g_scene_get_name_method || !g_string_chars || !g_string_length) {
        return false;
    }
    void* exc = nullptr;
    void* boxed_scene = g_runtime_invoke(g_get_active_scene_method, nullptr, nullptr, &exc);
    if (exc || !boxed_scene) return false;
    void* unboxed_scene = g_object_unbox(boxed_scene);
    if (!unboxed_scene) return false;
    void* exc2 = nullptr;
    void* name_str = g_runtime_invoke(g_scene_get_name_method, unboxed_scene, nullptr, &exc2);
    if (exc2 || !name_str) return false;
    int32_t len = g_string_length(name_str);
    const uint16_t* chars = g_string_chars(name_str);
    if (!chars || len <= 0 || len >= 127) return false;
    char buf[128];
    for (int32_t i = 0; i < len; i++) {
        char c = static_cast<char>(chars[i] & 0xFF);
        if (c >= 'A' && c <= 'Z') c = static_cast<char>(c + ('a' - 'A'));
        buf[i] = c;
    }
    buf[len] = '\0';
    return strstr(buf, "storm") != nullptr;
}
static thread_local bool g_spawning_bot = false;
static uint32_t g_rng_state = 0;

static uint32_t next_rand() {
    if (g_rng_state == 0) {
        struct timespec ts;
        clock_gettime(CLOCK_MONOTONIC, &ts);
        g_rng_state = static_cast<uint32_t>(ts.tv_nsec ^ (ts.tv_sec << 16) ^ getpid());
        if (g_rng_state == 0) g_rng_state = 0x12345678U;
    }
    uint32_t x = g_rng_state;
    x ^= x << 13;
    x ^= x >> 17;
    x ^= x << 5;
    g_rng_state = x;
    return x;
}

static const char* pick_random_bot_subsystem(const char* orig_name) {
    if (!orig_name || !orig_name[0]) return orig_name;

    static const char* kMissiles[] = {
        "CJ10", "CJ20", "EMPMissile", "HJ10", "Harpoon", "HellFire", "Kalibr",
        "MK208", "Moskit", "Onix", "P700Granit", "PTUR", "R77", "RIM161",
        "RUM139", "Tomahawk", "X35", "YJ18"
    };
    static const char* kCannons[] = {
        "A190", "AK100", "AK130", "AK130Buckshot", "AK176MA", "Bofos57",
        "EMRG", "HPJ26", "HPJ38", "Koalitsiya", "Mark45", "Mark45Mod4",
        "OTOMelara", "Railgun", "Type210", "Yamato155mm", "Yamato460mm", "Yamato52mm"
    };
    static const char* kAntiAir[] = {
        "9K502", "AK630", "AK6302", "ANSEQ3", "Gibka", "HHQ10", "HQ7",
        "HitroleG", "Kashtan", "KashtanM", "M242", "Phalax", "RIM116",
        "RIM7", "SeaRAM", "Type1130", "Type730", "Uragan", "YamatoAA27mm"
    };
    static const char* kGrenades[] = {
        "PLAB100", "RBU1000", "RBU12000", "RBU6000", "RUR5ASROC", "RUR5BSROC"
    };
    static const char* kHelicopters[] = {
        "AH64", "BlackHawk", "Harbin", "Invictus", "KA27", "KA52",
        "KA58", "Osprey", "RAH66", "S97Raider", "Z10", "Z19"
    };
    static const char* kFighters[] = {
        "F18", "F22", "J10", "MIG29"
    };
    static const char* kStrikeFighters[] = {
        "F15", "F35", "F37", "Harrier", "J15", "SU34", "SU57B", "YamatoAircraft"
    };
    static const char* kTorpedoes[] = {
        "HUWS", "Mark50", "Shkval", "TA5356"
    };
    static const char* kAutocannons[] = {
        "DP65", "MK19", "MK46", "OerlikonKCB", "OerlikonMillenium", "Yamato127mm", "Yamato13mm"
    };
    static const char* kDrones[] = {
        "C70", "MQ9", "X47B"
    };

    struct Pool { const char* const* items; size_t count; };
    static const Pool kPools[] = {
        { kMissiles, sizeof(kMissiles) / sizeof(kMissiles[0]) },
        { kCannons, sizeof(kCannons) / sizeof(kCannons[0]) },
        { kAntiAir, sizeof(kAntiAir) / sizeof(kAntiAir[0]) },
        { kGrenades, sizeof(kGrenades) / sizeof(kGrenades[0]) },
        { kHelicopters, sizeof(kHelicopters) / sizeof(kHelicopters[0]) },
        { kFighters, sizeof(kFighters) / sizeof(kFighters[0]) },
        { kStrikeFighters, sizeof(kStrikeFighters) / sizeof(kStrikeFighters[0]) },
        { kTorpedoes, sizeof(kTorpedoes) / sizeof(kTorpedoes[0]) },
        { kAutocannons, sizeof(kAutocannons) / sizeof(kAutocannons[0]) },
        { kDrones, sizeof(kDrones) / sizeof(kDrones[0]) },
    };

    for (size_t p = 0; p < sizeof(kPools) / sizeof(kPools[0]); p++) {
        for (size_t i = 0; i < kPools[p].count; i++) {
            if (strcmp(orig_name, kPools[p].items[i]) == 0) {
                return kPools[p].items[next_rand() % kPools[p].count];
            }
        }
    }
    return orig_name;
}

static void* hook_ShipManager_InstantiateShip(
        void* self, void* shipName, void* equipmentDict, void* upgrades,
        void* shipCustomization, void* consumables, Vec3 position, Quat rotation,
        bool networkSpawn, bool bot, void* method) {
    if (is_storm_scene()) {
        // Spread all ships (player & bots) 2.8x further apart across the expanded Storm ocean
        position.x *= 2.8f;
        position.z *= 2.8f;
    }
    bool prev = g_spawning_bot;
    g_spawning_bot = bot;
    void* res = orig_InstantiateShip
        ? orig_InstantiateShip(self, shipName, equipmentDict, upgrades, shipCustomization,
                               consumables, position, rotation, networkSpawn, bot, method)
        : nullptr;
    g_spawning_bot = prev;
    return res;
}

static void hook_UnitHardpoint_InstallSubsystem(void* self, void* subsystemName, void* upgrades, void* method) {
    void* targetName = subsystemName;
    if (g_spawning_bot && subsystemName && g_string_chars && g_string_length && g_string_new) {
        int32_t len = g_string_length(subsystemName);
        const uint16_t* chars = g_string_chars(subsystemName);
        if (chars && len > 0 && len < 63) {
            char ascii[64];
            for (int32_t i = 0; i < len; i++) {
                ascii[i] = static_cast<char>(chars[i] & 0xFF);
            }
            ascii[len] = '\0';
            const char* picked = pick_random_bot_subsystem(ascii);
            if (picked && strcmp(picked, ascii) != 0) {
                void* replacement = g_string_new(picked);
                if (replacement) {
                    targetName = replacement;
                }
            }
        }
    }
    if (orig_InstallSubsystem) {
        orig_InstallSubsystem(self, targetName, upgrades, method);
    }
}

static uintptr_t find_il2cpp_base() {
    uintptr_t base = 0;
    dl_iterate_phdr([](struct dl_phdr_info* info, size_t, void* data) -> int {
        if (info->dlpi_name && strstr(info->dlpi_name, "libil2cpp.so")) {
            *reinterpret_cast<uintptr_t*>(data) = static_cast<uintptr_t>(info->dlpi_addr);
            return 1;
        }
        return 0;
    }, &base);
    return base;
}

static int get_page_prot(uintptr_t addr) {
    FILE* f = fopen("/proc/self/maps", "r");
    if (!f) return PROT_READ | PROT_EXEC;
    char line[512];
    int prot = PROT_READ | PROT_EXEC;
    while (fgets(line, sizeof(line), f)) {
        uintptr_t start = 0, end = 0;
        char perms[8] = {0};
        if (sscanf(line, "%lx-%lx %7s", &start, &end, perms) == 3) {
            if (addr >= start && addr < end) {
                prot = 0;
                if (perms[0] == 'r') prot |= PROT_READ;
                if (perms[1] == 'w') prot |= PROT_WRITE;
                if (perms[2] == 'x') prot |= PROT_EXEC;
                break;
            }
        }
    }
    fclose(f);
    return prot;
}

static bool is_arm64_pc_relative(uint32_t insn) {
    // ADR / ADRP: op0 = 10000 (mask 0x1F000000 == 0x10000000)
    if ((insn & 0x1F000000U) == 0x10000000U) return true;
    // B / BL: (insn & 0x7C000000) == 0x14000000
    if ((insn & 0x7C000000U) == 0x14000000U) return true;
    // B.cond: (insn & 0xFF000010) == 0x54000000
    if ((insn & 0xFF000010U) == 0x54000000U) return true;
    // CBZ / CBNZ: (insn & 0x7E000000) == 0x34000000
    if ((insn & 0x7E000000U) == 0x34000000U) return true;
    // TBZ / TBNZ: (insn & 0x7E000000) == 0x36000000
    if ((insn & 0x7E000000U) == 0x36000000U) return true;
    // LDR (literal): (insn & 0x3B000000) == 0x18000000
    if ((insn & 0x3B000000U) == 0x18000000U) return true;
    return false;
}

static size_t get_system_page_size() {
    long ps = sysconf(_SC_PAGESIZE);
    return ps > 0 ? static_cast<size_t>(ps) : 4096;
}

static bool patch_uint32(uintptr_t addr, uint32_t expected, uint32_t replacement) {
    uint32_t cur = *reinterpret_cast<uint32_t*>(addr);
    if (cur != expected) {
        LOGE("Patch mismatch at %p: expected 0x%08x, found 0x%08x", (void*)addr, expected, cur);
        return false;
    }
    size_t page_sz = get_system_page_size();
    uintptr_t page = addr & ~(static_cast<uintptr_t>(page_sz) - 1ULL);
    int orig_prot = get_page_prot(page);
    if (mprotect(reinterpret_cast<void*>(page), page_sz, PROT_READ | PROT_WRITE | PROT_EXEC) != 0) {
        LOGE("mprotect failed at %p", (void*)page);
        return false;
    }
    *reinterpret_cast<uint32_t*>(addr) = replacement;
    __builtin___clear_cache(reinterpret_cast<char*>(addr), reinterpret_cast<char*>(addr + 4));
    mprotect(reinterpret_cast<void*>(page), page_sz, orig_prot);
    return true;
}

static void* install_arm64_hook16(uintptr_t target, void* hook_fn) {
    size_t page_sz = get_system_page_size();
    // W^X compliant: allocate RW first, write trampoline, then switch to RX
    void* tramp = mmap(nullptr, page_sz, PROT_READ | PROT_WRITE,
                       MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (tramp == MAP_FAILED) {
        LOGE("mmap trampoline failed");
        return nullptr;
    }

    // Copy original 4 instructions (16 bytes) and warn if any PC-relative instruction is present
    const uint32_t* orig_insns = reinterpret_cast<const uint32_t*>(target);
    for (int i = 0; i < 4; i++) {
        if (is_arm64_pc_relative(orig_insns[i])) {
            LOGE("WARNING: PC-relative ARM64 instruction 0x%08x at %p+%d cannot be safely relocated by 16-byte trampoline",
                 orig_insns[i], (void*)target, i * 4);
        }
    }
    memcpy(tramp, reinterpret_cast<void*>(target), 16);
    uint32_t* t_code = reinterpret_cast<uint32_t*>(reinterpret_cast<uintptr_t>(tramp) + 16);
    t_code[0] = 0x58000050; // ldr x16, #8
    t_code[1] = 0xd61f0200; // br x16
    uint64_t ret_addr = static_cast<uint64_t>(target + 16);
    memcpy(&t_code[2], &ret_addr, sizeof(ret_addr));
    __builtin___clear_cache(reinterpret_cast<char*>(tramp), reinterpret_cast<char*>(tramp) + 32);
    if (mprotect(tramp, page_sz, PROT_READ | PROT_EXEC) != 0) {
        LOGE("mprotect trampoline RX failed");
        munmap(tramp, page_sz);
        return nullptr;
    }

    uintptr_t page_mask = ~(static_cast<uintptr_t>(page_sz) - 1ULL);
    uintptr_t page_start = target & page_mask;
    uintptr_t page_end = (target + 15) & page_mask;
    size_t prot_len = (page_end - page_start) + page_sz;
    int orig_prot = get_page_prot(page_start);
    if (mprotect(reinterpret_cast<void*>(page_start), prot_len, PROT_READ | PROT_WRITE | PROT_EXEC) != 0) {
        LOGE("mprotect target failed at %p", (void*)target);
        munmap(tramp, page_sz);
        return nullptr;
    }

    uint32_t patch[4];
    patch[0] = 0x58000050; // ldr x16, #8
    patch[1] = 0xd61f0200; // br x16
    uint64_t hk_addr = reinterpret_cast<uint64_t>(hook_fn);
    memcpy(&patch[2], &hk_addr, sizeof(hk_addr));
    memcpy(reinterpret_cast<void*>(target), patch, 16);

    __builtin___clear_cache(reinterpret_cast<char*>(target), reinterpret_cast<char*>(target + 16));
    mprotect(reinterpret_cast<void*>(page_start), prot_len, orig_prot);
    return tramp;
}

static void post_offline_battle_reward() {
    int fd = socket(AF_INET, SOCK_STREAM, 0);
    if (fd < 0) {
        LOGE("socket failed");
        return;
    }
    struct timeval tv;
    tv.tv_sec = 1;
    tv.tv_usec = 0;
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
    setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof(tv));

    struct sockaddr_in addr;
    memset(&addr, 0, sizeof(addr));
    addr.sin_family = AF_INET;
    addr.sin_port = htons(18080);
    addr.sin_addr.s_addr = inet_addr("127.0.0.1");

    if (connect(fd, reinterpret_cast<struct sockaddr*>(&addr), sizeof(addr)) == 0) {
        const char* req =
            "POST /Client/OfflineBattleReward HTTP/1.1\r\n"
            "Host: 127.0.0.1:18080\r\n"
            "Content-Type: application/json\r\n"
            "Content-Length: 2\r\n"
            "Connection: close\r\n\r\n{}";
        send(fd, req, strlen(req), MSG_NOSIGNAL);
        char buf[512];
        ssize_t n = recv(fd, buf, sizeof(buf) - 1, 0);
        if (n > 0) {
            buf[n] = '\0';
            LOGI("OfflineBattleReward response received (%zd bytes)", n);
        }
    } else {
        LOGE("connect 127.0.0.1:18080 failed");
    }
    close(fd);
}

static void hook_GetPlayerData(void* self, void* callback, void* method) {
    if (self != nullptr) {
        g_backend_manager = self;
    }
    if (orig_GetPlayerData) {
        orig_GetPlayerData(self, callback, method);
    }
}

static void set_il2cpp_float_array(void* arr, float val) {
    if (!arr) return;
    uint32_t len = *reinterpret_cast<uint32_t*>(reinterpret_cast<char*>(arr) + 0x18);
    if (len > 16) len = 16;
    float* vec = reinterpret_cast<float*>(reinterpret_cast<char*>(arr) + 0x20);
    for (uint32_t i = 0; i < len; i++) {
        vec[i] = val;
    }
}

static void hook_UnitBot_SetupCombat(void* self, void* method) {
    if (orig_UnitBotSetupCombat) {
        orig_UnitBotSetupCombat(self, method);
    }
    if (!self) return;

    char* bot = reinterpret_cast<char*>(self);
    // Force highest BotDifficult (3)
    *reinterpret_cast<int32_t*>(bot + 0x24) = 3;

    // Set fire probabilities to 100% (1.0f) across all weapon categories
    set_il2cpp_float_array(*reinterpret_cast<void**>(bot + 0x40), 1.0f);
    set_il2cpp_float_array(*reinterpret_cast<void**>(bot + 0x48), 1.0f);
    set_il2cpp_float_array(*reinterpret_cast<void**>(bot + 0x50), 1.0f);
    set_il2cpp_float_array(*reinterpret_cast<void**>(bot + 0x58), 1.0f);
    set_il2cpp_float_array(*reinterpret_cast<void**>(bot + 0x60), 1.0f);

    // Balanced aggressive bot delay (0.45s) to keep 100% aggression without lagging mobile CPU
    set_il2cpp_float_array(*reinterpret_cast<void**>(bot + 0x68), 0.45f);
}

static void hook_MapConstrain_SetConstrainSize(void* self, float size, void* method) {
    if (orig_SetConstrainSize) {
        float scale = is_storm_scene() ? 4.0f : 2.0f;
        LOGI("MapConstrain.SetConstrainSize: base=%.1f -> %.1f (scale=%.1fx)", size, size * scale, scale);
        orig_SetConstrainSize(self, size * scale, method);
    }
}

static void* hook_SpawnSystem_GetSpawnPoint(void* self, int32_t index, void* method) {
    if (self) {
        void* list = *reinterpret_cast<void**>(reinterpret_cast<char*>(self) + 0x18);
        if (list) {
            int32_t count = *reinterpret_cast<int32_t*>(reinterpret_cast<char*>(list) + 0x18);
            if (count > 0 && (index < 0 || index >= count)) {
                index = ((index % count) + count) % count;
            }
        }
    }
    return orig_GetSpawnPoint ? orig_GetSpawnPoint(self, index, method) : nullptr;
}

static void hook_UIEndRoundPanel_OnSetup(void* self, void* method) {
    LOGI("UIEndRoundPanel.OnSetup triggered!");
    if (orig_OnSetup) {
        orig_OnSetup(self, method);
    }
    post_offline_battle_reward();
    if (g_backend_manager != nullptr) {
        if (orig_GetPlayerData) {
            orig_GetPlayerData(g_backend_manager, nullptr, nullptr);
        }
        if (fn_GetPlayerInventory) {
            fn_GetPlayerInventory(g_backend_manager, nullptr, nullptr);
        }
        if (fn_GetPlayerStatistics) {
            fn_GetPlayerStatistics(g_backend_manager, nullptr, nullptr);
        }
        LOGI("Triggered BackendManager.GetPlayerData, GetPlayerInventory & GetPlayerStatistics refresh");
    } else {
        LOGI("BackendManager instance not yet captured; currency refreshes on next hangar sync");
    }
}

static void set_local_api_server(void* handle) {
    auto p_domain_get = reinterpret_cast<il2cpp_domain_get_t>(dlsym(handle, "il2cpp_domain_get"));
    auto p_thread_attach = reinterpret_cast<il2cpp_thread_attach_t>(dlsym(handle, "il2cpp_thread_attach"));
    auto p_domain_get_assemblies = reinterpret_cast<il2cpp_domain_get_assemblies_t>(dlsym(handle, "il2cpp_domain_get_assemblies"));
    auto p_assembly_get_image = reinterpret_cast<il2cpp_assembly_get_image_t>(dlsym(handle, "il2cpp_assembly_get_image"));
    auto p_image_get_name = reinterpret_cast<il2cpp_image_get_name_t>(dlsym(handle, "il2cpp_image_get_name"));
    auto p_class_from_name = reinterpret_cast<il2cpp_class_from_name_t>(dlsym(handle, "il2cpp_class_from_name"));
    auto p_class_get_prop = reinterpret_cast<il2cpp_class_get_property_from_name_t>(dlsym(handle, "il2cpp_class_get_property_from_name"));
    auto p_prop_get_set = reinterpret_cast<il2cpp_property_get_set_method_t>(dlsym(handle, "il2cpp_property_get_set_method"));
    auto p_string_new = reinterpret_cast<il2cpp_string_new_t>(dlsym(handle, "il2cpp_string_new"));
    auto p_runtime_invoke = reinterpret_cast<il2cpp_runtime_invoke_t>(dlsym(handle, "il2cpp_runtime_invoke"));

    if (!p_domain_get || !p_domain_get_assemblies || !p_assembly_get_image ||
        !p_image_get_name || !p_class_from_name || !p_class_get_prop ||
        !p_prop_get_set || !p_string_new || !p_runtime_invoke) {
        LOGE("Missing il2cpp_* symbols");
        return;
    }

    void* domain = p_domain_get();
    if (!domain) {
        LOGE("il2cpp_domain_get returned null");
        return;
    }
    if (p_thread_attach) {
        p_thread_attach(domain);
    }

    size_t count = 0;
    void** assemblies = p_domain_get_assemblies(domain, &count);
    void* target_klass = nullptr;
    for (size_t i = 0; i < count; i++) {
        void* img = p_assembly_get_image(assemblies[i]);
        if (!img) continue;
        target_klass = p_class_from_name(img, "PlayFab", "PlayFabSettings");
        if (target_klass) {
            const char* name = p_image_get_name(img);
            LOGI("Found PlayFab.PlayFabSettings in %s", name ? name : "?");
            break;
        }
    }

    if (!target_klass) {
        LOGE("PlayFab.PlayFabSettings not found");
        return;
    }

    void* prop = p_class_get_prop(target_klass, "LocalApiServer");
    void* setter = prop ? p_prop_get_set(prop) : nullptr;
    if (!setter) {
        LOGE("LocalApiServer setter not found");
        return;
    }

    void* url_str = p_string_new("http://127.0.0.1:18080");
    void* params[1] = { url_str };
    void* exc = nullptr;
    p_runtime_invoke(setter, nullptr, params, &exc);
    if (exc) {
        LOGE("Exception setting LocalApiServer");
    } else {
        LOGI("PlayFabSettings.LocalApiServer = http://127.0.0.1:18080");
    }

    // Game-level optimization: disable forced VSync stall via QualitySettings.vSyncCount = 0
    for (size_t i = 0; i < count; i++) {
        void* img = p_assembly_get_image(assemblies[i]);
        if (!img) continue;
        void* qs_klass = p_class_from_name(img, "UnityEngine", "QualitySettings");
        if (qs_klass) {
            void* vs_prop = p_class_get_prop(qs_klass, "vSyncCount");
            void* vs_set = vs_prop ? p_prop_get_set(vs_prop) : nullptr;
            if (vs_set) {
                int32_t vs_val = 0;
                void* vs_params[1] = { &vs_val };
                void* vs_exc = nullptr;
                p_runtime_invoke(vs_set, nullptr, vs_params, &vs_exc);
                if (!vs_exc) {
                    LOGI("QualitySettings.vSyncCount = 0");
                }
            }
            break;
        }
    }

    // Dynamic IL2CPP hooks for per-match AI bot armament randomization & Storm map expansion
    g_string_new = p_string_new;
    g_runtime_invoke = p_runtime_invoke;
    g_object_unbox = reinterpret_cast<il2cpp_object_unbox_t>(dlsym(handle, "il2cpp_object_unbox"));
    g_string_chars = reinterpret_cast<il2cpp_string_chars_t>(dlsym(handle, "il2cpp_string_chars"));
    g_string_length = reinterpret_cast<il2cpp_string_length_t>(dlsym(handle, "il2cpp_string_length"));
    auto p_get_method = reinterpret_cast<il2cpp_class_get_method_from_name_t>(
        dlsym(handle, "il2cpp_class_get_method_from_name"));

    if (p_get_method) {
        void* sm_klass = nullptr;
        void* sc_klass = nullptr;
        for (size_t i = 0; i < count; i++) {
            void* img = p_assembly_get_image(assemblies[i]);
            if (!img) continue;
            if (!sm_klass) sm_klass = p_class_from_name(img, "UnityEngine.SceneManagement", "SceneManager");
            if (!sc_klass) sc_klass = p_class_from_name(img, "UnityEngine.SceneManagement", "Scene");
            if (sm_klass && sc_klass) break;
        }
        if (sm_klass) g_get_active_scene_method = p_get_method(sm_klass, "GetActiveScene", 0);
        if (sc_klass) g_scene_get_name_method = p_get_method(sc_klass, "get_name", 0);
    }

    if (p_get_method && g_string_chars && g_string_length) {
        void* ship_mgr_klass = nullptr;
        void* hp_klass = nullptr;
        for (size_t i = 0; i < count; i++) {
            void* img = p_assembly_get_image(assemblies[i]);
            if (!img) continue;
            if (!ship_mgr_klass) ship_mgr_klass = p_class_from_name(img, "", "ShipManager");
            if (!hp_klass) hp_klass = p_class_from_name(img, "Units", "UnitHardpoint");
            if (ship_mgr_klass && hp_klass) break;
        }
        if (ship_mgr_klass) {
            void* m = p_get_method(ship_mgr_klass, "InstantiateShip", 9);
            void* ptr = m ? *reinterpret_cast<void**>(m) : nullptr;
            if (ptr) {
                orig_InstantiateShip = reinterpret_cast<fn_InstantiateShip_t>(
                    install_arm64_hook16(reinterpret_cast<uintptr_t>(ptr),
                                         reinterpret_cast<void*>(&hook_ShipManager_InstantiateShip)));
                LOGI("Hooked ShipManager.InstantiateShip at %p", ptr);
            }
        }
        if (hp_klass) {
            void* m = p_get_method(hp_klass, "InstallSubsystem", 2);
            void* ptr = m ? *reinterpret_cast<void**>(m) : nullptr;
            if (ptr) {
                orig_InstallSubsystem = reinterpret_cast<fn_InstallSubsystem_t>(
                    install_arm64_hook16(reinterpret_cast<uintptr_t>(ptr),
                                         reinterpret_cast<void*>(&hook_UnitHardpoint_InstallSubsystem)));
                LOGI("Hooked Units.UnitHardpoint.InstallSubsystem at %p", ptr);
            }
        }

        // Resolve UIOverlayMessage popup & PhotonMatchmaking mode hooks
        auto p_get_field = reinterpret_cast<il2cpp_class_get_field_from_name_t>(
            dlsym(handle, "il2cpp_class_get_field_from_name"));
        g_field_static_get_value = reinterpret_cast<il2cpp_field_static_get_value_t>(
            dlsym(handle, "il2cpp_field_static_get_value"));
        g_field_get_value = reinterpret_cast<il2cpp_field_get_value_t>(
            dlsym(handle, "il2cpp_field_get_value"));

        void* pm_klass = nullptr;
        void* ov_klass = nullptr;
        void* ovm_klass = nullptr;
        for (size_t i = 0; i < count; i++) {
            void* img = p_assembly_get_image(assemblies[i]);
            if (!img) continue;
            if (!pm_klass) pm_klass = p_class_from_name(img, "Multiplayer", "PhotonMatchmaking");
            if (!ov_klass) ov_klass = p_class_from_name(img, "UI", "UIOverlay");
            if (!ovm_klass) ovm_klass = p_class_from_name(img, "UI", "UIOverlayMessage");
            if (pm_klass && ov_klass && ovm_klass) break;
        }
        if (ov_klass && p_get_field) {
            g_overlay_instance_field = p_get_field(ov_klass, "Instance");
            g_overlay_msg_field = p_get_field(ov_klass, "OverlayMessage");
        }
        if (ovm_klass) {
            g_show_message_method = p_get_method(ovm_klass, "ShowMessage", 6);
        }
        if (pm_klass) {
            void* m_enter = p_get_method(pm_klass, "EnterGame", 1);
            void* ptr_enter = m_enter ? *reinterpret_cast<void**>(m_enter) : nullptr;
            if (ptr_enter) {
                orig_EnterGame = reinterpret_cast<fn_EnterGame_t>(
                    install_arm64_hook16(reinterpret_cast<uintptr_t>(ptr_enter),
                                         reinterpret_cast<void*>(&hook_PhotonMatchmaking_EnterGame)));
                LOGI("Hooked PhotonMatchmaking.EnterGame at %p", ptr_enter);
            }
            void* m_custom = p_get_method(pm_klass, "CreateCustomGame", 1);
            void* ptr_custom = m_custom ? *reinterpret_cast<void**>(m_custom) : nullptr;
            if (ptr_custom) {
                orig_CreateCustomGame = reinterpret_cast<fn_CreateCustomGame_t>(
                    install_arm64_hook16(reinterpret_cast<uintptr_t>(ptr_custom),
                                         reinterpret_cast<void*>(&hook_PhotonMatchmaking_CreateCustomGame)));
                LOGI("Hooked PhotonMatchmaking.CreateCustomGame at %p", ptr_custom);
            }
        }
    } else {
        LOGE("Missing il2cpp string/method symbols; bot armament randomization disabled");
    }
}

static void* worker(void*) {
    uintptr_t base = 0;
    for (int i = 0; i < 100; i++) {
        base = find_il2cpp_base();
        if (base != 0) break;
        usleep(100000); // 100ms
    }

    if (base != 0) {
        LOGI("libil2cpp.so base = %p", (void*)base);
        // 1. Unlock all armament classes in UIShipCustomization.GenerateEquipmentItems
        if (patch_uint32(base + RVA_UISHIPCUST_CLASS_FILTER, 0x54fffdc1U, 0xd503201fU)) {
            LOGI("Patched UIShipCustomization slot class filter (NOP)");
        }
        // 2. Hook BackendManager.GetPlayerData to capture BackendManager* instance
        orig_GetPlayerData = reinterpret_cast<fn_GetPlayerData_t>(
            install_arm64_hook16(base + RVA_BACKEND_GETPLAYERDATA, reinterpret_cast<void*>(&hook_GetPlayerData)));
        fn_GetPlayerInventory = reinterpret_cast<fn_GetPlayerInventory_t>(base + RVA_BACKEND_GETPLAYERINVENTORY);
        fn_GetPlayerStatistics = reinterpret_cast<fn_GetPlayerStatistics_t>(base + RVA_BACKEND_GETPLAYERSTATISTICS);
        // 3. Hook UIEndRoundPanel.OnSetup to grant offline battle rewards & refresh UI
        orig_OnSetup = reinterpret_cast<fn_OnSetup_t>(
            install_arm64_hook16(base + RVA_UIENDROUND_ONSETUP, reinterpret_cast<void*>(&hook_UIEndRoundPanel_OnSetup)));
        // 4. Hook UnitBot.SetupCombat for maximum bot aggression
        orig_UnitBotSetupCombat = reinterpret_cast<fn_UnitBotSetupCombat_t>(
            install_arm64_hook16(base + RVA_UNITBOT_SETUPCOMBAT, reinterpret_cast<void*>(&hook_UnitBot_SetupCombat)));
        // 5. Hook MapConstrain.SetConstrainSize to expand map bounds (2x)
        orig_SetConstrainSize = reinterpret_cast<fn_SetConstrainSize_t>(
            install_arm64_hook16(base + RVA_MAPCONSTRAIN_SETSIZE, reinterpret_cast<void*>(&hook_MapConstrain_SetConstrainSize)));
        // 6. Hook SpawnSystem.GetSpawnPoint to safely wrap spawn indices for 10v10 (20 players)
        orig_GetSpawnPoint = reinterpret_cast<fn_GetSpawnPoint_t>(
            install_arm64_hook16(base + RVA_SPAWNSYSTEM_GETSPAWNPOINT, reinterpret_cast<void*>(&hook_SpawnSystem_GetSpawnPoint)));
        LOGI("All MWOffline hooks installed");
    } else {
        LOGE("find_il2cpp_base timed out");
    }

    if (g_vm) {
        JNIEnv* env = nullptr;
        if (g_vm->AttachCurrentThread(&env, nullptr) == JNI_OK) {
            g_vm->DetachCurrentThread();
        }
    }

    void* handle = dlopen("libil2cpp.so", RTLD_LAZY | RTLD_LOCAL);
    if (!handle) {
        LOGE("dlopen(libil2cpp.so) failed: %s", dlerror());
        return nullptr;
    }

    auto p_domain_get = reinterpret_cast<il2cpp_domain_get_t>(dlsym(handle, "il2cpp_domain_get"));
    for (int i = 0; i < 60; i++) {
        if (p_domain_get && p_domain_get() != nullptr) break;
        usleep(250000); // 250ms
    }
    usleep(500000); // brief settle for PlayFabSettings static init

    set_local_api_server(handle);
    return nullptr;
}

extern "C" JNIEXPORT jint JNICALL JNI_OnLoad(JavaVM* vm, void*) {
    g_vm = vm;
    pthread_t tid;
    if (pthread_create(&tid, nullptr, worker, nullptr) == 0) {
        pthread_detach(tid);
    }
    return JNI_VERSION_1_6;
}
