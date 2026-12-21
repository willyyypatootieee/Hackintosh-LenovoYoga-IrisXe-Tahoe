import argparse
import hashlib
import json
from pathlib import Path
import plistlib
import subprocess

p = argparse.ArgumentParser()
p.add_argument('--sdk', type=Path, required=True)
p.add_argument('--lilu', type=Path, required=True)
p.add_argument('--ld', type=Path, required=True)
p.add_argument('--output', type=Path, required=True)
a = p.parse_args()
root = Path(__file__).resolve().parents[1]
source = root / 'research/yoga/yoga-soft-cursor/SoftCursorFix.cpp'
stage = a.output / 'objects'
stage.mkdir(parents=True, exist_ok=True)
unit = stage / 'SoftCursorFix.cpp'
unit.write_text(source.read_text() + '''
extern "C" {
extern kern_return_t _start(kmod_info_t *, void *);
extern kern_return_t _stop(kmod_info_t *, void *);
extern kern_return_t SoftCursorFix_kern_start(kmod_info_t *, void *);
extern kern_return_t SoftCursorFix_kern_stop(kmod_info_t *, void *);
__attribute__((visibility("default"))) KMOD_EXPLICIT_DECL(local.yoga.driver.SoftCursorFix, "0.1.0", _start, _stop)
__attribute__((visibility("hidden"))) kmod_start_func_t *_realmain = SoftCursorFix_kern_start;
__attribute__((visibility("hidden"))) kmod_stop_func_t *_antimain = SoftCursorFix_kern_stop;
__attribute__((visibility("hidden"))) int _kext_apple_cc = __APPLE_CC__;
}
''')
flags = ['clang++', '-target', 'x86_64-apple-macos10.6', '-std=c++17', '-O2',
         '-fapple-kext', '-fno-exceptions', '-fno-rtti', '-fno-stack-protector',
         '-fno-builtin', '-fno-asynchronous-unwind-tables', '-fno-c++-static-destructors',
         '-mno-red-zone', '-nostdinc', '-DKERNEL', '-DKERNEL_PRIVATE',
         '-DAPPLE_KEXT_ASSERTIONS=1', '-DDRIVER_PRIVATE', '-DAPPLE', '-DNeXT',
         '-fno-common', '-I' + str(a.sdk / 'Headers'), '-I' + str(a.lilu),
         '-DPRODUCT_NAME=SoftCursorFix', '-DMODULE_VERSION=0.1.0', '-Wno-deprecated-declarations']
objects = []
for src in [unit, a.lilu / 'Library/plugin_start.cpp']:
    obj = stage / (src.stem + '.o')
    subprocess.run(flags + ['-c', str(src), '-o', str(obj)], check=True)
    objects.append(str(obj))
contents = a.output / 'SoftCursorFix.kext/Contents'
(contents / 'MacOS').mkdir(parents=True, exist_ok=True)
exe = contents / 'MacOS/SoftCursorFix'
subprocess.run([str(a.ld), '-arch', 'x86_64', '-kext', '-undefined', 'dynamic_lookup',
                '-macos_version_min', '10.6', '-o', str(exe), *objects,
                str(a.sdk / 'Library/x86_64/libkmod.a')], check=True)
symbols = subprocess.check_output(['llvm-nm', str(exe)], text=True)
for symbol in ['_kmod_info', '__realmain', '__antimain', '__start', '__stop']:
    assert any(line.endswith(' ' + symbol) and ' U ' not in line for line in symbols.splitlines()), symbol
imports = subprocess.check_output(['llvm-nm', '-u', str(exe)], text=True)
assert not any(x in imports for x in ['___cxa_atexit', 'chkstk', 'DispatchE5IORPC', '___memcpy_chk'])
info = dict(CFBundleExecutable='SoftCursorFix', CFBundleIdentifier='local.yoga.driver.SoftCursorFix',
            CFBundleName='SoftCursorFix', CFBundleInfoDictionaryVersion='6.0', CFBundlePackageType='KEXT',
            CFBundleVersion='0.1.0', CFBundleShortVersionString='0.1.0', OSBundleRequired='Root',
            OSBundleLibraries={'as.vit9696.Lilu': '1.7.0', 'com.StezzaPilot.NootedGreen': '1.0.0',
                               **{f'com.apple.kpi.{k}': '12.0.0' for k in ['bsd', 'dsep', 'iokit', 'libkern', 'mach', 'unsupported']}},
            IOKitPersonalities={'SoftCursorFix': dict(CFBundleIdentifier='local.yoga.driver.SoftCursorFix',
                IOClass='SoftCursorFix', IOMatchCategory='SoftCursorFix', IOProviderClass='IOResources', IOResourceMatch='IOKit')})
(contents / 'Info.plist').write_bytes(plistlib.dumps(info))
manifest = {'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
            'binary_sha256': hashlib.sha256(exe.read_bytes()).hexdigest(),
            'compiler': subprocess.check_output(['clang++', '--version'], text=True).splitlines()[0]}
(a.output / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
print(json.dumps(manifest, indent=2))
