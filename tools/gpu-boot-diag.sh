#!/bin/bash
set -u
umask 077
if [ "$(uname -s)" != Darwin ]; then
    echo 'Run this in macOS. No changes made.'
    exit 1
fi
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd -P)" || exit 1
OUT="$(cd "$SCRIPT_DIR/.." && pwd -P)" || exit 1
case "$SCRIPT_DIR" in
    /Volumes/*/BuildTools/tools) ;;
    *) echo 'Run the copy in the external EFI: BuildTools/tools/gpu-boot-diag.sh'; exit 1 ;;
esac
[ -d "$OUT/../EFI/OC" ] && [ -w "$OUT" ] || {
    echo 'The existing BuildTools folder must be on a mounted, writable EFI.'
    exit 1
}
[ -x /usr/bin/perl ] || { echo 'Built-in Perl is required for command time limits.'; exit 1; }
FREE_KB=$(df -k "$OUT" | awk 'END {print $4}')
if ! [[ "$FREE_KB" =~ ^[0-9]+$ ]] || [ "$FREE_KB" -lt 32768 ]; then
    echo 'At least 32 MiB free on EFI is required. No logs collected.'
    exit 1
fi
echo 'Updating the last capture in EFI/BuildTools; no Desktop or timestamped folders.'
date >"$OUT/status.txt"
bounded() {
    local seconds="$1" file="$2"
    shift 2
    (
        ulimit -f 16384 || exit 1
        /usr/bin/perl -e 'my $t=shift @ARGV; alarm $t; exec @ARGV or die "exec: $!";' \
            "$seconds" "$@"
    ) >"$OUT/$file" 2>"$OUT/$file.stderr"
    echo "$file exit=$?" >>"$OUT/status.txt"
}
bounded 5 version.txt /usr/bin/sw_vers
bounded 5 bootargs.txt /usr/sbin/sysctl -n kern.bootargs
bounded 5 boottime.txt /usr/sbin/sysctl kern.boottime
bounded 15 loaded-kexts.txt /usr/bin/kmutil showloaded
bounded 20 displays.txt /usr/sbin/system_profiler SPDisplaysDataType
bounded 15 framebuffers.txt /usr/sbin/ioreg -l -w0 -r -c AppleIntelFramebuffer
bounded 15 accelerators.txt /usr/sbin/ioreg -l -w0 -r -c IOAccelerator
bounded 10 power-settings.txt /usr/bin/pmset -g custom
bounded 10 thermal-state.txt /usr/bin/pmset -g therm
bounded 10 cpu-processes.txt /usr/bin/top -l 1 -n 20 -o cpu
bounded 10 memory-pressure.txt /usr/bin/vm_stat
bounded 15 kernel-ring.txt /sbin/dmesg
bounded 15 cpu-power-registry.txt /usr/sbin/ioreg -l -w0 -r -c X86PlatformPlugin
bounded 15 pci-devices.txt /usr/sbin/ioreg -l -w0 -r -c IOPCIDevice
bounded 10 cpu-settings.txt /usr/sbin/sysctl machdep.cpu
bounded 90 boot-display-log.txt /usr/bin/log show --last boot --style compact --info \
    --predicate '(process == "kernel" AND (eventMessage CONTAINS[c] "ngreen" OR eventMessage CONTAINS[c] "XeNG" OR eventMessage CONTAINS[c] "GPU" OR eventMessage CONTAINS[c] "framebuffer" OR eventMessage CONTAINS[c] "IOConsole" OR eventMessage CONTAINS[c] "stall" OR eventMessage CONTAINS[c] "cursor")) OR process == "WindowServer" OR process == "loginwindow"'
REPORTS="$OUT/reports"
[ -d "$REPORTS" ] || REPORTS="$OUT"
for dir in /Library/Logs/DiagnosticReports "$HOME/Library/Logs/DiagnosticReports"; do
    [ -d "$dir" ] || continue
    find "$dir" -maxdepth 1 -type f -mtime -2 -size -4096k \( -name '*.gpuRestart' -o -name 'WindowServer*.ips' -o -name '*panic*.ips' -o -name '*Safari*.ips' -o -name '*WebKit*.ips' \) \
        -exec cp -n '{}' "$REPORTS/" \; 2>>"$OUT/status.txt"
done
echo "Saved: $OUT"
echo 'No settings were changed. Logs may contain private information; review before sharing.'
