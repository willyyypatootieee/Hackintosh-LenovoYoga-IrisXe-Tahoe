#!/bin/bash
# Run in macOS Terminal to collect WhateverXe state. Writes wex-diag.txt next to
# the script when the EFI volume is writable, otherwise to /tmp.
if [ -w /Volumes/EFI ]; then
	OUT=/Volumes/EFI/wex-diag.txt
else
	OUT=/tmp/wex-diag.txt
fi
exec >"$OUT" 2>&1

echo "== sw_vers"; sw_vers; uname -a
echo "== nvram"
nvram 7C436110-AB2A-4BBB-A880-FE41995C9F82:boot-args
nvram 7C436110-AB2A-4BBB-A880-FE41995C9F82:csr-active-config
echo "== csrutil"; csrutil status
echo "== pkg receipts"; pkgutil --pkgs | grep -i b00t0x
echo "== /Library/Extensions"
ls -la /Library/Extensions 2>/dev/null | grep -iE 'TGL|Xe|Intel'
echo "== /Library/GPUBundles"
ls -la /Library/GPUBundles 2>/dev/null
echo "== /Library/KernelCollections"
ls -la /Library/KernelCollections
echo "== kmutil showloaded"
kmutil showloaded 2>/dev/null | grep -iE 'Lilu|WhateverXe|YogaWexGMS|AMFIAnchor|AppleIntelTGL|AppleIntelGraphicsShared|XELP|TGLCompat'
echo "== kextstat"
kextstat 2>/dev/null | grep -iE 'Lilu|WhateverXe|AMFIAnchor|AppleIntel|XELP' || true
echo "== AMFIAnchor"
ioreg -r -c AMFIAnchor -l | grep -E 'InstallStatus|LoadedAnchors|IOClass|CFBundleIdentifier' | head -40
echo "== WEX ioreg properties"
ioreg -l -w0 | grep -iE 'WhateverXeDeviceSelection|WhateverXePhysicalGGC|fw-dvmt|WEXHost|XELPSharedProbeBound|WhateverXeFirmware|WhateverXeBacklight|TGLVDEncReady|YogaWexGMS|N97DVMTCalcPolicy|N97Memory' | head -100
echo "== GPU PCI"
ioreg -rc IOPCIDevice -l -w0 | grep -E '"(device-id|vendor-id|model|IOName|AAPL,ig-platform-id|class-code)"' | head -60
echo "== accelerator"
ioreg -rc IntelAccelerator -l | head -80
echo "== displays"
system_profiler SPDisplaysDataType
echo "== kernel log"
log show --last boot --style compact --predicate 'process == "kernel" AND (eventMessage CONTAINS[c] "Lilu" OR eventMessage CONTAINS[c] "WhateverXe" OR eventMessage CONTAINS[c] "igfx" OR eventMessage CONTAINS[c] "AMFIAnchor" OR eventMessage CONTAINS[c] "XELP" OR eventMessage CONTAINS[c] "WEX")' 2>/dev/null | tail -250
echo "== install.log"
grep -iE 'whateverxe|kmutil|auxiliary|b00t0x' /var/log/install.log 2>/dev/null | tail -100
echo "== done -> $OUT"
