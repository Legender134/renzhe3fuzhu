"""Prepare only custom-controller native closure from hash-pinned official releases.
Download archives from the URLs below into --archives first; this script has no network access.
"""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

ROOT=Path(__file__).resolve().parents[1]
RELEASES={
    'arm64-v8a':('aarch64','2d7e67b75482b7c582fce5ff08de55a5d5efa6721bd36d78fbc1bc72f31f90fa'),
    'x86_64':('x86_64','f81e5ef1dbd01e59910ea482cc59a7ebbd03f41771e8cc55c3d906adf4be290a'),
}
LIBRARIES=('libMaaFramework.so','libMaaUtils.so','libMaaCustomControlUnit.so',
           'libopencv_world4.so','libonnxruntime.so','libfastdeploy_ppocr.so','libc++_shared.so')

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--archives',type=Path,default=ROOT/'.local/downloads')
    args=parser.parse_args()
    manifest={'version':'5.12.2','page_size_note':'Upstream binaries are not verified on 16KiB-page devices','releases':{}}
    for abi,(arch,digest) in RELEASES.items():
        name=f'MAA-android-{arch}-v5.12.2.zip'
        archive=args.archives/name
        if hashlib.sha256(archive.read_bytes()).hexdigest()!=digest:
            raise ValueError(f'Archive hash mismatch: {name}')
        out=ROOT/'app/src/main/jniLibs'/abi;out.mkdir(parents=True,exist_ok=True)
        files={}
        with zipfile.ZipFile(archive) as z:
            for lib in LIBRARIES:
                data=z.read('bin/'+lib);(out/lib).write_bytes(data)
                files[lib]=hashlib.sha256(data).hexdigest()
        manifest['releases'][abi]={'url':f'https://github.com/MaaXYZ/MaaFramework/releases/download/v5.12.2/{name}',
                                  'sha256':digest,'libraries':files}
    destination=ROOT/'app/src/main/assets/native-provenance.json'
    destination.parent.mkdir(parents=True,exist_ok=True)
    destination.write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
    print('Prepared hash-verified custom-controller native libraries for arm64-v8a and x86_64')

if __name__=='__main__':main()
