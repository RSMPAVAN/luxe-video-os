#!/bin/bash
# Builds two small free tools for Apple chips: Rhubarb (MIT, its download is Intel only) and FriBidi (LGPL, lets Pillow
# join Telugu letters). Needs Xcode command line tools and engines/voice/setup.sh first. Takes a few minutes.
set -euo pipefail
cd "$(dirname "$0")/../.."
M="$PWD/data/models"; V="$M/venv-voice/bin/python"; T="$(mktemp -d)"; export PATH="$M/venv-voice/bin:$PATH"
"$V" -m pip install -q cmake ninja meson
cd "$T"
curl -sfL https://github.com/fribidi/fribidi/releases/download/v1.0.16/fribidi-1.0.16.tar.xz | tar xJ
curl -sfL https://github.com/DanielSWolf/rhubarb-lip-sync/archive/refs/tags/v1.14.0.tar.gz | tar xz
curl -sfL https://archives.boost.io/release/1.83.0/source/boost_1_83_0.tar.gz | tar xz
(cd fribidi-1.0.16; "$V" -m mesonbuild.mesonmain setup b -Ddocs=false -Dtests=false -Dbin=false --buildtype=release; "$V" -m ninja -C b)
mkdir -p "$M/lib" "$M/rhubarb-arm"
cp fribidi-1.0.16/b/lib/libfribidi.0.dylib "$M/lib/"; ln -sf libfribidi.0.dylib "$M/lib/libfribidi.dylib"
CM="$("$V" -c 'import cmake; print(cmake.CMAKE_BIN_DIR)')/cmake"
cd rhubarb-lip-sync-1.14.0; mkdir b; cd b
"$CM" .. -G "Unix Makefiles" -DBOOST_ROOT="$T/boost_1_83_0" -DBoost_NO_SYSTEM_PATHS=ON -DCMAKE_BUILD_TYPE=Release -DCMAKE_POLICY_VERSION_MINIMUM=3.5 -DCMAKE_OSX_ARCHITECTURES=arm64
make rhubarb -j4
cp rhubarb/rhubarb "$M/rhubarb-arm/"; cp ../LICENSE.md "$M/rhubarb-arm/"
curl -sfL https://github.com/DanielSWolf/rhubarb-lip-sync/releases/download/v1.14.0/Rhubarb-Lip-Sync-1.14.0-macOS.zip -o ../r.zip
cd ..; unzip -q r.zip; cp -R Rhubarb-Lip-Sync-1.14.0-macOS/res "$M/rhubarb-arm/"
echo "Rhubarb and FriBidi are ready"
