#!/usr/bin/env bash
# Found & Lost: the extra checks that need Linux (or WSL), on top of python tools/build_all.py.
#
#   tools/check_linux.sh        DSP tests under ASan/UBSan, arm32 libc-import check, native Linux .so build
#
# Run tools/build_all.py first (it makes the arm32 build this inspects). Needs g++ and readelf.
# The SDK is two folders up (<sdk>/plugins/Found & Lost) or $MPC_SDK.
# Everything it makes goes to build/linux/, so the build_all.py output in build/ stays as it is.
set -euo pipefail
PROJ="$(cd "$(dirname "$0")/.." && pwd)"
SDK="${MPC_SDK:-$(cd "$PROJ/../.." && pwd)}"
SLUG=found---lost
cd "$PROJ"
[ -f "$SDK/tools/build.py" ] || { echo "No MPC Plugin SDK at $SDK (set MPC_SDK)"; exit 1; }

echo "== DSP tests (ASan/UBSan)"
mkdir -p build/linux
g++ -std=c++17 -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer -DFL_ASAN -Wall -Wextra -Wshadow -Werror \
    -Isrc tests/dsp_test.cpp -o build/linux/dsp_test_asan
./build/linux/dsp_test_asan > build/linux/dsp_test_asan.log || { cat build/linux/dsp_test_asan.log; exit 1; }
tail -1 build/linux/dsp_test_asan.log
echo "ok"

echo "== arm32 imports that pass structs to libc (the DualBank fstat lesson)"
ARM32=$(find build -name "$SLUG-arm32.so" | head -1)
[ -n "$ARM32" ] || { echo "no arm32 build: run python tools/build_all.py first"; exit 1; }
if readelf --dyn-syms "$ARM32" | grep -E ' (fstat|stat|lstat|__fxstat|__xstat)' ; then
  echo "WARNING: struct-passing libc call in arm32 build"; else echo "none"; fi

echo "== native Linux .so (g++, warnings as errors in the plugin source; the SDK headers are system headers)"
g++ -std=c++17 -O2 -fPIC -shared -Wall -Wextra -Werror -isystem "$SDK/framework" -Isrc src/FoundLost.cpp \
    -o build/linux/$SLUG.so
echo "ok"
echo "== all Linux checks passed"
