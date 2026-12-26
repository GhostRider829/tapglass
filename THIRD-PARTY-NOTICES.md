# Third-party notices

Tapglass is GPLv3 (see LICENSE). It includes or ships the following. Full licence texts are in `uxplay\licenses\` inside the install folder and in this repository's `app/harness/LICENSE-phone-harness-MIT.txt`.

## UxPlay (GPLv3)
https://github.com/FDH2/UxPlay. The bundled `uxplay.exe` is built unmodified from the commit recorded in `uxplay\SOURCE-INFO.txt`. It contains code from RPiPlay, shairplay and playfair, under their own GPL/LGPL terms (see `uxplay\licenses\UxPlay-README.md` and `UxPlay-LICENSE-GPLv3.txt`).

## MSYS2 UCRT64 libraries and GStreamer plugins (various, mostly LGPL, some GPL)
The DLLs beside `uxplay.exe` and the plugins in `uxplay\gst-plugins` come from MSYS2 packages: GStreamer (LGPL), FFmpeg via gst-libav, which here links GPL parts such as x264 and x265 (so that build is GPL), libplist (LGPL), OpenSSL (Apache-2.0), GLib and others. Exact package versions: `uxplay\SOURCE-INFO.txt`. Licences per package: `uxplay\licenses\<package>\`.

## phone-harness (MIT)
Copyright Shawn Pana. Bluetooth HID, touch, gestures and session modules in `app/harness/`, with small edits (imports, state folder, a new `screen.py`). Licence: `app/harness/LICENSE-phone-harness-MIT.txt`.

## Python packages in the Windows build
PyAV (BSD-3 with FFmpeg LGPL/GPL libraries), pywebview (BSD-3), aiohttp (Apache-2.0), winrt packages (MIT), Pillow (HPND), Python itself (PSF), PyInstaller (GPLv2 with bootloader exception).

## Source offer
For any GPL or LGPL component above, the complete corresponding source is available from the upstream links here and from the Tapglass repository. If a link goes dead, open an issue in this repository and the source will be provided.
