import hashlib
import json
import platform
import plistlib
import subprocess
import tempfile
from pathlib import Path


def run(*args, **kwargs):
    return subprocess.run([str(arg) for arg in args], check=True, **kwargs)


def main():
    if platform.system() != 'Darwin':
        raise SystemExit('Run this command in macOS, not Linux. No EFI files were changed.')
    run('xcrun', '--sdk', 'macosx', '--find', 'clang++')
    root = Path(__file__).resolve().parents[1]
    output = Path(tempfile.mkdtemp(prefix='tahoe-kexts-', dir=Path.home()))
    sources = output / 'sources'
    sources.mkdir()
    pins = {
        'Lilu': ('acidanthera/Lilu', '05001c3997eb2d7f342ebf006068702732710e37'),
        'MacKernelSDK': ('acidanthera/MacKernelSDK', '3f750085caa17ec3a7880f11c11bf4f48cd6a164'),
        'IntelHybridCores': ('rodgod-rr/IntelHybridCores', '6d2631bd4701dce9cdac17f56bc959c9e7236228'),
        'CASyncFix': ('trungkiengrxer/CASyncFix', '187e7c5c6581ab1d607ce96670438fee09f90a0b'),
        'SharedCacheWire': ('trungkiengrxer/SharedCacheWire', '4fc429e8a8e370bb130cc0097af32c814ed891b6'),
    }
    for name, (repo, commit) in pins.items():
        dest = sources / name
        run('git', 'init', '-q', dest)
        run('git', '-C', dest, 'fetch', '--depth', '1', f'https://github.com/{repo}.git', commit)
        run('git', '-C', dest, 'checkout', '--detach', 'FETCH_HEAD')
        actual = subprocess.check_output(['git', '-C', str(dest), 'rev-parse', 'HEAD'], text=True).strip()
        if actual != commit:
            raise RuntimeError(f'Unexpected source revision for {name}')
    sdk = sources / 'MacKernelSDK'
    lilu = sources / 'Lilu/Lilu'
    artifacts = output / 'Kexts'
    artifacts.mkdir()
    flags = ['-target', 'x86_64-apple-macos10.14', '-mkernel', '-nostdinc',
             '-fno-builtin', '-fno-common', '-fno-stack-protector', '-mno-red-zone',
             '-DKERNEL', '-DKERNEL_PRIVATE', '-DDRIVER_PRIVATE', '-DAPPLE', '-DNeXT',
             '-I' + str(sdk / 'Headers'), '-I' + str(lilu), '-O2']
    cxx = ['-std=gnu++17', '-nostdinc++', '-fno-exceptions', '-fno-rtti',
           '-fapple-kext', '-fno-c++-static-destructors', '-Wno-deprecated-declarations']

    def build(name, identifier, version, src, info):
        work = output / 'objects' / name
        work.mkdir(parents=True)
        lifecycle = work / 'kmod.c'
        lifecycle.write_text(f'''#include <mach/mach_types.h>
extern kern_return_t _start(kmod_info_t *, void *);
extern kern_return_t _stop(kmod_info_t *, void *);
extern kern_return_t {name}_kern_start(kmod_info_t *, void *);
extern kern_return_t {name}_kern_stop(kmod_info_t *, void *);
__attribute__((visibility("default"))) KMOD_EXPLICIT_DECL({identifier}, "{version}", _start, _stop)
__private_extern__ kmod_start_func_t *_realmain = {name}_kern_start;
__private_extern__ kmod_stop_func_t *_antimain = {name}_kern_stop;
__private_extern__ int _kext_apple_cc = __APPLE_CC__;
''')
        local = flags + [f'-DPRODUCT_NAME={name}', f'-DMODULE_VERSION={version}']
        objects = []
        for i, source in enumerate([lifecycle, src, lilu / 'Library/plugin_start.cpp']):
            obj = work / f'{i}.o'
            compiler, extra = ('clang', []) if source.suffix == '.c' else ('clang++', cxx)
            run('xcrun', compiler, *local, *extra, '-c', source, '-o', obj)
            objects.append(obj)
        contents = artifacts / f'{name}.kext/Contents'
        (contents / 'MacOS').mkdir(parents=True)
        binary = contents / 'MacOS' / name
        run('xcrun', 'clang++', '-target', 'x86_64-apple-macos10.14', '-nostdlib',
            '-Xlinker', '-kext', '-Xlinker', '-undefined', '-Xlinker', 'dynamic_lookup',
            *objects, sdk / 'Library/x86_64/libkmod.a', '-lcc_kext', '-o', binary)
        info.update(CFBundleExecutable=name, CFBundleName=name, CFBundleIdentifier=identifier,
                    CFBundleVersion=version, CFBundleShortVersionString=version,
                    CFBundlePackageType='KEXT', CFBundleInfoDictionaryVersion='6.0')
        data = plistlib.dumps(info).decode()
        replacements = {'PRODUCT_NAME': name, 'PRODUCT_NAME:rfc1034identifier': name,
                        'PRODUCT_BUNDLE_IDENTIFIER': identifier, 'DEVELOPMENT_LANGUAGE': 'en'}
        for key, value in replacements.items():
            data = data.replace('$(' + key + ')', value)
        if '$(' in data:
            raise RuntimeError(f'Unresolved plist build setting in {name}')
        (contents / 'Info.plist').write_text(data)
        run('plutil', '-lint', contents / 'Info.plist')
        symbols = subprocess.check_output(['xcrun', 'nm', str(binary)], text=True)
        for symbol in ['_kmod_info', '__start', '__stop', '__realmain', '__antimain']:
            if not any(line.endswith(' ' + symbol) and ' U ' not in line for line in symbols.splitlines()):
                raise RuntimeError(f'Missing lifecycle symbol {symbol} in {name}')
        imports = subprocess.check_output(['xcrun', 'nm', '-u', str(binary)], text=True)
        (work / 'imports.txt').write_text(imports)
        if any(item in imports for item in ['___cxa_atexit', '___stack_chk', '___memcpy_chk']):
            raise RuntimeError(f'Unexpected runtime import in {name}')
        run('codesign', '--force', '--sign', '-', contents.parent)
        run('codesign', '--verify', contents.parent)

    def load(path):
        return plistlib.loads(path.read_bytes())

    cursor = root / 'research/yoga/yoga-soft-cursor/SoftCursorFix.cpp'
    cursor_info = dict(OSBundleRequired='Root',
        OSBundleLibraries={'as.vit9696.Lilu': '1.7.0', 'com.StezzaPilot.NootedGreen': '1.0.0',
                           **{f'com.apple.kpi.{k}': '12.0.0' for k in ['bsd', 'dsep', 'iokit', 'libkern', 'mach', 'unsupported']}},
        IOKitPersonalities={'SoftCursorFix': dict(CFBundleIdentifier='local.yoga.driver.SoftCursorFix',
            IOClass='SoftCursorFix', IOMatchCategory='SoftCursorFix', IOProviderClass='IOResources', IOResourceMatch='IOKit')})
    build('SoftCursorFix', 'local.yoga.driver.SoftCursorFix', '0.1.0', cursor, cursor_info)
    ihc = sources / 'IntelHybridCores'
    info = load(ihc / 'Info.plist')
    build('IntelHybridCores', info['CFBundleIdentifier'], info['CFBundleVersion'], ihc / 'src/IntelHybridCores.cpp', info)
    ca = sources / 'CASyncFix'
    run('zsh', ca / 'CASyncFix/freeze_blob/build_blob.sh')
    info = load(ca / 'CASyncFix/Info.plist')
    build('CASyncFix', info['CFBundleIdentifier'], info['CFBundleVersion'], ca / 'CASyncFix/kern_start.cpp', info)
    scw = sources / 'SharedCacheWire'
    build('SharedCacheWire', 'com.trungkien.SharedCacheWire', '0.1.1',
          scw / 'SharedCacheWire/kern_start.cpp', load(scw / 'SharedCacheWire/Info.plist'))
    hashes = {str(p.relative_to(output)): hashlib.sha256(p.read_bytes()).hexdigest()
              for p in artifacts.rglob('*') if p.is_file()}
    (output / 'manifest.json').write_text(json.dumps(dict(sources=pins,
        cursor_source_sha256=hashlib.sha256(cursor.read_bytes()).hexdigest(), sha256=hashes), indent=2) + '\n')
    print(f'\nBuilt four kexts: {artifacts}\nNo EFI, NVRAM, or system extensions were changed.')


if __name__ == '__main__':
    main()
