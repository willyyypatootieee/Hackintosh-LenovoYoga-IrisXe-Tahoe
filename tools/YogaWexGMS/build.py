import argparse
import hashlib
import json
from pathlib import Path
import subprocess

p = argparse.ArgumentParser()
p.add_argument('--sdk', type=Path, required=True)
p.add_argument('--lilu', type=Path, required=True)
p.add_argument('--ld', type=Path, required=True)
p.add_argument('--output', type=Path, required=True)
a = p.parse_args()
source = Path(__file__).resolve().with_name('YogaWexGMS.cpp')
a.output.mkdir(parents=True, exist_ok=True)
flags = ['clang++', '-target', 'x86_64-apple-macos10.6', '-std=c++17', '-O2',
         '-fapple-kext', '-fno-exceptions', '-fno-rtti', '-fno-stack-protector',
         '-fno-builtin', '-fno-asynchronous-unwind-tables', '-fno-c++-static-destructors',
         '-mno-red-zone', '-nostdinc', '-DKERNEL', '-DKERNEL_PRIVATE',
         '-DAPPLE_KEXT_ASSERTIONS=1', '-DDRIVER_PRIVATE', '-DAPPLE', '-DNeXT',
         '-fno-common', '-I' + str(a.sdk / 'Headers'), '-I' + str(a.lilu),
         '-DPRODUCT_NAME=YogaWexGMS', '-DMODULE_VERSION=1.0.0', '-Wno-deprecated-declarations']
objects = []
for src in [source, a.lilu / 'Library/plugin_start.cpp']:
    obj = a.output / (src.stem + '.o')
    subprocess.run(flags + ['-c', str(src), '-o', str(obj)], check=True)
    objects.append(str(obj))
exe = a.output / 'YogaWexGMS'
subprocess.run([str(a.ld), '-arch', 'x86_64', '-kext', '-undefined', 'dynamic_lookup',
                '-macos_version_min', '10.6', '-o', str(exe), *objects,
                str(a.sdk / 'Library/x86_64/libkmod.a')], check=True)
symbols = subprocess.check_output(['llvm-nm', str(exe)], text=True)
for symbol in ['_kmod_info', '__realmain', '__antimain', '__start', '__stop']:
    assert any(line.endswith(' ' + symbol) and ' U ' not in line for line in symbols.splitlines()), symbol
imports = subprocess.check_output(['llvm-nm', '-u', str(exe)], text=True)
assert not any(x in imports for x in ['___cxa_atexit', 'chkstk', 'DispatchE5IORPC', '___memcpy_chk'])
manifest = {'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
            'binary_sha256': hashlib.sha256(exe.read_bytes()).hexdigest(),
            'compiler': subprocess.check_output(['clang++', '--version'], text=True).splitlines()[0]}
(a.output / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
print(json.dumps(manifest, indent=2))
