#include <errno.h>
#include <limits.h>
#include <mach-o/dyld.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

// TLSFix is injected before an application's main() and breaks this server's
// handshake. Re-exec only this app without injected tweaks; preserve its PID so
// SpringBoard continues to own and monitor the normal application process.
int main(int argc, char **argv) {
    char executable[PATH_MAX];
    uint32_t length = sizeof(executable);
    if (_NSGetExecutablePath(executable, &length) != 0) return 1;
    char *name = strrchr(executable, '/');
    if (!name || (size_t)(name - executable) + sizeof("/MumbleCore") > sizeof(executable)) return 1;
    strcpy(name, "/MumbleCore");
    if (setenv("_MSSafeMode", "1", 1) != 0 || unsetenv("DYLD_INSERT_LIBRARIES") != 0) return 1;
    argv[0] = executable;
    execv(executable, argv);
    fprintf(stderr, "Cannot start MumbleCore: %s\n", strerror(errno));
    return 1;
}
