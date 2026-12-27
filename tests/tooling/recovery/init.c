// Minimal PID 1 for the disposable boot test. No host files or services.
#include <stdio.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/stat.h>
#include <sys/utsname.h>
#include <unistd.h>

static int read_line(const char *path, char *line, size_t size) {
    FILE *file = fopen(path, "r");
    if (!file) return 0;
    int ok = fgets(line, size, file) != NULL;
    fclose(file);
    return ok;
}

int main(void) {
    char args[4096], marker[128], entry[128], options[256];
    struct utsname kernel;
    mkdir("/dev", 0755);
    mkdir("/proc", 0755);
    mkdir("/root", 0755);
    mount("devtmpfs", "/dev", "devtmpfs", 0, NULL);
    mount("proc", "/proc", "proc", 0, NULL);
    FILE *console = fopen("/dev/ttyS0", "w");
    if (!console) goto done;
    if (!read_line("/proc/cmdline", args, sizeof(args))) goto done;
    char *flags = strstr(args, "rootflags=");
    char *id = strstr(args, "pentad.entry=");
    if (!flags || !id || sscanf(flags, "rootflags=%255s", options) != 1 ||
        sscanf(id, "pentad.entry=%127s", entry) != 1) goto done;
    if (strstr(entry, "-rescue") &&
        (!strstr(args, "pentad.recovery=1 ") || !strstr(args, "systemd.unit=multi-user.target ")))
        goto done;
    for (int i = 0; i < 50 && access("/dev/vda", F_OK); i++) usleep(100000);
    if (mount("/dev/vda", "/root", "btrfs", MS_RDONLY, options)) {
        fprintf(console, "Mount failed for %s: %m\n", options);
    } else if (read_line("/root/generation", marker, sizeof(marker))) {
        uname(&kernel);
        fprintf(console, "PENTAD_BOOT %s %s %s\n", entry, marker, kernel.release);
    }
    fclose(console);
done:
    // End the trial without recording a successful boot.
    reboot(RB_POWER_OFF);
    return 1;
}
