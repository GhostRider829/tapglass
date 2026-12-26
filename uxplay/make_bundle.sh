# Run inside the MSYS2 UCRT64 shell after build_uxplay.sh. Collects uxplay.exe, the DLLs it needs, the few
# GStreamer plugins Tapglass uses, and every licence, into ..\uxplay-bundle (what tapglass.spec packs).
set -e
U=/ucrt64
OUT=${1:-$(cygpath "$USERPROFILE")/tapglass-build/uxplay-bundle}
rm -rf "$OUT"; mkdir -p "$OUT/gst-plugins" "$OUT/licenses"
cp ~/UxPlay/build/uxplay.exe "$OUT/"
copy_deps() { ldd "$1" | awk '/ucrt64/ {print $3}' | while read d; do b=$(basename "$d"); [ -f "$OUT/$b" ] || { cp "$d" "$OUT/"; copy_deps "$d"; }; done; }
copy_deps "$OUT/uxplay.exe"
# coreelements: queue. app: appsrc. videoparsersbad: h264parse/h265parse. rtp: rtph264pay, rtpL16pay. udp: udpsink.
# libav: avdec_aac, avdec_alac. audioconvert, audioresample, level (sound), videoconvertscale (video), playback, typefindfunctions.
for p in coreelements app videoparsersbad rtp rtpmanager udp audioconvert audioresample audioparsers libav volume level typefindfunctions playback videoconvertscale autodetect; do
  f="$U/lib/gstreamer-1.0/libgst$p.dll"; [ -f "$f" ] && { cp "$f" "$OUT/gst-plugins/"; copy_deps "$f"; } || echo "no plugin $p"
done
cp -r $U/share/licenses/. "$OUT/licenses/" 2>/dev/null || true
cp ~/UxPlay/LICENSE "$OUT/licenses/UxPlay-LICENSE-GPLv3.txt"
cp ~/UxPlay/README.md "$OUT/licenses/UxPlay-README.md"
cd ~/UxPlay
{ echo "UxPlay source used for uxplay.exe in this folder:"; echo "  https://github.com/FDH2/UxPlay"
  git log -1 --format='  commit %H (%cd)'
  echo; echo "Built with MSYS2 UCRT64 (gcc, cmake, ninja), x86_64. The DLLs and GStreamer plugins beside it come from the MSYS2 packages below;"
  echo "their sources are at https://github.com/msys2/MINGW-packages and https://packages.msys2.org/ (exact versions listed here)."; echo
  pacman -Q | grep -i -E 'gstreamer|gst-|ffmpeg|libplist|openssl|glib2|orc|libffi|zlib|x264|x265'; } > "$OUT/SOURCE-INFO.txt"
du -sm "$OUT"
