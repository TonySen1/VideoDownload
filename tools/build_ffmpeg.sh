#!/usr/bin/env bash
# ============================================================================
# 精简 ffmpeg 构建脚本（Windows / MSYS2 UCRT64）
#
# 目的：把官方 100MB 的完整版 ffmpeg 裁剪到 ~5MB，只保留 VideoDownload
# 实际用到的能力，同时保留 x86 SIMD 汇编（性能不受影响）。
#
# 用法（在 MSYS2 UCRT64 终端里，或从 PowerShell 调 bash）：
#   MSYSTEM=UCRT64 bash tools/build_ffmpeg.sh [FFMPEG_VERSION] [WORKDIR]
#
# 依赖：
#   pacman -S --noconfirm mingw-w64-ucrt-x86_64-gcc make nasm \
#                        mingw-w64-ucrt-x86_64-lame pkgconf diffutils xz
#
# 产物：$WORKDIR/ffmpeg-<ver>/ffmpeg.exe 与 ffprobe.exe（可执行、已 strip）
#
# 保留的能力（对应 yt-dlp 的 FFmpegMerger / FFmpegExtractAudio）：
#   合并  ：-c copy 音视频 → mp4 / mov / ipod(m4a) / matroska / webm
#   音频  ：libmp3lame(mp3) / aac(m4a) / flac / pcm_s16le(wav)
#   输入  ：mp4/m4a/m4s(mov) / mkv(webm,matroska) / ts / flv / ogg / aac / mp3 / flac / wav
#   网络  ：file,pipe,concat,http,https(HLS m3u8 场景)
#   传输层：schannel（Windows 自带 TLS，无需外部库）
#
# 注意：不启用 --enable-gpl，产物是 LGPL v2.1+（比官方 GPL 构建更宽松）。
# ============================================================================
set -euo pipefail

VER="${1:-9.0.2}"
WORKDIR="${2:-$PWD/ffbuild-src}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

mkdir -p "$WORKDIR"
cd "$WORKDIR"

TARBALL="ffmpeg-${VER}.tar.xz"
if [ ! -f "$TARBALL" ]; then
    echo "==> 下载 ffmpeg ${VER}"
    curl -fL --retry 3 -o "$TARBALL" "https://ffmpeg.org/releases/${TARBALL}"
fi
if [ ! -d "ffmpeg-${VER}" ]; then
    echo "==> 解压"
    tar xf "$TARBALL"
fi

cd "ffmpeg-${VER}"

echo "==> configure（精简）"
./configure \
    --target-os=mingw32 \
    --arch=x86_64 \
    --enable-static \
    --disable-shared \
    --disable-doc \
    --disable-debug \
    --disable-autodetect \
    --disable-everything \
    --disable-avdevice \
    --disable-swscale \
    --disable-iconv \
    --disable-zlib \
    --disable-bzlib \
    --disable-lzma \
    --enable-ffmpeg \
    --enable-ffprobe \
    --enable-protocol=file,pipe,concat,data,http,https,tcp,tls,crypto \
    --enable-demuxer=mov,matroska,mpegts,flv,ogg,aac,mp3,flac,wav,hls \
    --enable-muxer=mp4,mov,ipod,matroska,webm,mp3,adts,wav,flac,null \
    --enable-decoder=aac,aac_fixed,opus,mp3,mp3float,vorbis,flac,pcm_s16le,pcm_s16be,pcm_f32le,ac3,eac3,mp2,alac \
    --enable-encoder=aac,flac,pcm_s16le,libmp3lame \
    --enable-parser=aac,mpegaudio,opus,flac,h264,hevc,av1,vp9,mpegvideo,mpeg4video,vorbis \
    --enable-bsf=extract_extradata,h264_mp4toannexb,hevc_mp4toannexb,aac_adtstoasc,setts,vp9_superframe,av1_metadata,mpeg4_unpack_bframes,null \
    --enable-filter=aresample,aformat,anull,anullsrc,anullsink,atrim,asetpts,asetnsamples,apad,concat,volume,format,copy,null,nullsink \
    --enable-libmp3lame \
    --enable-schannel \
    --extra-cflags="-I/ucrt64/include" \
    --extra-ldflags="-L/ucrt64/lib" \
    --extra-libs="-lmp3lame" \
    --pkg-config=/usr/bin/pkg-config

echo "==> make -j$(nproc)"
make -j"$(nproc)"

echo "==> 完成"
ls -lh ffmpeg.exe ffprobe.exe
echo
echo "把这两个文件覆盖到项目根目录（以及 dist/）即可："
echo "  $WORKDIR/ffmpeg-${VER}/ffmpeg.exe"
echo "  $WORKDIR/ffmpeg-${VER}/ffprobe.exe"