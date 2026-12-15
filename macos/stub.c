/* Ausführbare Datei des App-Bundles: startet Resources/start.sh. Ein echtes Mach-O statt eines Skripts als
 * CFBundleExecutable, damit Signatur (Hardened Runtime) und Notarisierung sauber gelten. */
#include <libgen.h>
#include <limits.h>
#include <mach-o/dyld.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

int main(void) {
    char exe[PATH_MAX], real[PATH_MAX], script[PATH_MAX];
    uint32_t size = sizeof exe;
    if (_NSGetExecutablePath(exe, &size) != 0 || !realpath(exe, real)) return 1;
    snprintf(script, sizeof script, "%s/../Resources/start.sh", dirname(real));
    char *args[] = {"/bin/bash", script, NULL};
    execv(args[0], args);
    return 1;
}
