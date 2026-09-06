"""Prepare only custom-controller native closure from hash-pinned official releases.
Place archives in --archives, or explicitly use --download to fetch missing official archives.
"""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile
import urllib.request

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
    parser.add_argument('--download',action='store_true',help='Fetch missing archives from pinned official release URLs')
    args=parser.parse_args()
    manifest={'version':'5.12.2','source':'https://github.com/MaaXYZ/MaaFramework/tree/v5.12.2','license':'LGPL-3.0','license_url':'https://github.com/MaaXYZ/MaaFramework/blob/v5.12.2/LICENSE.md','page_size_note':'Upstream binaries are not verified on 16KiB-page devices','releases':{}}
    for abi,(arch,digest) in RELEASES.items():
        name=f'MAA-android-{arch}-v5.12.2.zip'
        archive=args.archives/name
        if not archive.exists() and args.download:
            url=f'https://github.com/MaaXYZ/MaaFramework/releases/download/v5.12.2/{name}'
            with urllib.request.urlopen(url,timeout=120) as response:
                data=response.read()
            if hashlib.sha256(data).hexdigest()!=digest:
                raise ValueError(f'Download hash mismatch: {name}')
            args.archives.mkdir(parents=True,exist_ok=True)
            with archive.open('xb') as out:
                out.write(data)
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
