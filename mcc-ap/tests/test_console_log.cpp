// Plain C++ tests for the DLL console tee's pure rules (console_log_logic.h): log folder policy + line stamp.
#include "console_log_logic.h"

#include <cstdio>
#include <string>

using namespace haloap;

static int g_checks = 0;
static int g_failures = 0;
#define CHECK(cond) do { ++g_checks; if (!(cond)) { ++g_failures; \
    std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); } } while (0)

int main() {
    const std::string exe = "D:\\Games\\steamapps\\common\\Halo The Master Chief Collection\\MCC\\Binaries\\Win64";
    // the real run: HaloAP.dll sits beside the game exe -> never write there
    CHECK(LogDirInsideMccInstall(exe, exe));
    CHECK(LogDirInsideMccInstall("d:/games/steamapps/common/halo the master chief collection/MCC/Binaries/Win64/", exe));
    CHECK(LogDirInsideMccInstall("D:\\Games\\steamapps\\common\\Halo The Master Chief Collection\\halo1", exe));
    CHECK(LogDirInsideMccInstall("", exe));
    // a dev / dist folder is fine
    CHECK(!LogDirInsideMccInstall("C:\\Users\\x\\Claude Root\\halo-ap\\dist\\HaloAP-release", exe));
    CHECK(!LogDirInsideMccInstall("D:\\Games\\steamapps\\common\\Other", exe));
    CHECK(LogDirInsideMccInstall("C:\\Program Files\\WindowsApps\\Foo\\Bin", "C:\\Program Files\\WindowsApps\\Foo\\MCC\\Binaries\\Win64"));
    CHECK(LogStamp(1, 2, 3, 4) == "01:02:03.004 ");
    CHECK(LogStamp(23, 59, 59, 999) == "23:59:59.999 ");
    std::printf("test_console_log: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures ? 1 : 0;
}
