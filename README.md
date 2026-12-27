# Tapglass

Your iPhone in a window on Windows. Click, swipe, scroll and type on it. Free, no account.

**Beta:** tested against the fake phone in `qa/`, not yet against a real iPhone. Expect rough edges and open an issue.

<img src="docs/live.png" width="260" alt="Tapglass showing a test phone screen"> <img src="docs/type.png" width="260" alt="Typing into the phone from the PC">

(Screenshots use the fake test phone from `qa/`.)

## Install

1. Download `Tapglass.Setup.exe` from [Releases](https://github.com/GhostRider829/tapglass/releases) and run it. If Windows warns you: More info, Run anyway (the build is not code signed).
2. If Windows Firewall asks, press Allow, on private networks. Without it the phone cannot reach the PC.

Needs 64-bit Windows 10 (2004) or 11, Bluetooth, Wi-Fi and an iPhone on the same network. Uninstall from Windows Settings > Apps.

## First time on the iPhone

1. Settings > Bluetooth: tap your PC's name and accept.
2. Settings > Accessibility > Zoom: ON, left at 1x. Without it, taps do nothing.
3. Control Center > Screen Mirroring: pick "Tapglass (your PC name)" and type the code from the window.

After that, open the app and pick the PC in Screen Mirroring. Apple does not let a PC start mirroring for you, so that one tap is always yours.

## Controls

| On the PC | On the phone |
|---|---|
| Click | Tap |
| Hold | Long press |
| Drag | Swipe |
| Wheel | Scroll |
| Type, Ctrl+V | Types it |
| Home button | Home |

## Limits

- Portrait only for touch.
- School, office and hotel Wi-Fi often block it. The phone's hotspot works.
- Some video apps show black while mirroring. That is the app.
- **While the window is open, programs running on your PC can see and control the phone.** Close it when you are done.

## How it works

- **Picture and sound:** [UxPlay](https://github.com/FDH2/UxPlay) (GPLv3) receives the iPhone's screen mirroring. Tapglass runs it with `-vrtp` and `-artp`, takes the H.264 video and L16 sound it forwards on localhost, and draws them in the window (`app/uxplay_feed.py`, `app/rtp.py`, `app/sound.py`).
- **Touch and typing:** the PC acts as a Bluetooth mouse/keyboard to the phone, using the MIT-licensed [phone-harness](https://github.com/phone-harness/phone-harness) modules by Shawn Pana, vendored in `app/harness/`. This part is independent of the video.
- `app/tapglass.py` runs a local server and `app/ui.html` draws the phone.

Tapglass is not affiliated with, endorsed by or sponsored by Apple. "iPhone" and "AirPlay" are Apple trademarks, used only to say what it works with.

**Legal note:** UxPlay reimplements Apple's AirPlay protocol, including its FairPlay-based key exchange. Whether that is lawful everywhere is unclear, and this is not legal advice. Use it with your own devices.

## Build from source

```
uxplay\build_uxplay.ps1                  # uxplay.exe + DLLs + licences into uxplay-bundle\ (x64, MSYS2)
python -m venv .venv
.venv\Scripts\pip install -r app\requirements.txt pyinstaller
.venv\Scripts\pyinstaller tapglass.spec  # needs uxplay-bundle\
iscc installer.iss                        # Inno Setup 6 -> dist\Tapglass Setup.exe
python test_rtp.py                        # offline checks
python qa\ui_qa.py                        # fake phone, needs Playwright and Edge
```

## More from me

[My HQ](https://github.com/GhostRider829/my-hq): a desktop home for Claude Code. [Notch for Windows](https://github.com/GhostRider829/notch-for-windows): a notch for your Windows screen.

## License

GPLv3, see [LICENSE](LICENSE). Third-party components, licences and the source offer: [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).

## Made by

[Eddie Acosta](https://github.com/GhostRider829) and [Sergio](https://github.com/sergiomurtinhod-ai).
