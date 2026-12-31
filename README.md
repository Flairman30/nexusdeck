<p align="center">
  <img src="assets/cover.jpg" alt="Nexus Deck Banner" width="720" />
</p>

<h1 align="center">Nexus Deck</h1>

<p align="center">
  <strong>PlayStation Controller Bluetooth Audio, 3.5mm Headphone Jack, LED Control & Experimental USB Bridge for SteamOS (Decky Loader)</strong>
</p>

<p align="center">
  <a href="https://github.com/Flairman30/nexusdeck/actions/workflows/ci.yml"><img src="https://github.com/Flairman30/nexusdeck/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
  <a href="https://github.com/Flairman30/nexusdeck/releases/latest"><img src="https://img.shields.io/github/v/release/Flairman30/nexusdeck?color=72d6bd" alt="Latest Release" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-GPL--3.0--or--later-blue.svg" alt="License" /></a>
  <a href="https://ko-fi.com/flairman91"><img src="https://img.shields.io/badge/Ko--fi-Support%20Nexus%20Deck-ff5e5b?logo=ko-fi&logoColor=white" alt="Ko-fi" /></a>
</p>

---

> Independent Linux/SteamOS adaptation of DS4Windows Nexus in **Decky Loader** (`api_version: 1`, non-root) format. Not an official distribution of EmuCores, Sony, Valve, or Decky. Licensed under `GPL-3.0-or-later`; upstream notices preserved in `NOTICE-upstream.txt`, `NOTICE-Nexus.md`, and `NOTICE-ds-bridge-MIT.txt`.

## Features (English)
- **Controller Detection & Battery:** Automatic detection via `sysfs`/`hidraw` (no `root`, no `udev` edits) for **DualShock 4 V1/V2**, **DualSense**, **DualSense Edge**, and battery status for **Xbox One S / Series / Elite 2** (Bluetooth & USB).
- **DualShock 4 V2 Bluetooth Audio:**
  - Controller speaker (`0x02`) and **3.5mm headphone jack** (`0x24`) with automatic jack detection even when the QAM panel is closed.
  - Independent persistent volumes (`audio-settings.json`) with live adjustment.
  - **PCM Soft-Limiter** (-6 dBFS threshold, ~-2.5 dBFS ceiling) on headphones to prevent DAC/SBC dropouts during loud transients and heavy bass.
  - **Mute Steam Deck Speakers (optional):** routes audio through a temporary virtual sink (`Nexus_Deck_Silent`) so Deck speakers stay silent while headphones receive 100% audio, automatically restoring the original sink on stop.
  - **Controller Volume Shortcut:** hold **Touchpad Click + D-pad Up/Down** (`±5%`) with live Decky toast notification.
- **LED & Feedback:** *Game-controlled*, *Custom RGB* (with 1-tap color presets), and *Battery-level* LED modes, plus rumble and DualSense adaptive trigger tests.
- **Nexus Bridge (Experimental, DS4 V2):** Bluetooth → virtual USB HID (`UHID`) bridge with dedicated PipeWire/PulseAudio sink (`Nexus_Deck_Bridge`).

## Características (Español)
- **Detección y batería:** DualShock 4 V1/V2, DualSense, DualSense Edge y batería para Xbox One S / Series / Elite 2, sin `root` ni modificar SteamOS.
- **Audio Bluetooth DS4 V2:** parlante (`0x02`) y audífonos jack 3.5 mm (`0x24`) con detección automática, limitador suave PCM, silencio opcional de Steam Deck (`Nexus_Deck_Silent`), keepalive frente a vibración y atajo **Touchpad + Arriba/Abajo (±5%)**.
- **LED y efectos:** *Control del juego*, *Personalizado* (con 6 presets en 1 toque), *Según batería*, vibración y gatillos DualSense.
- **Nexus Bridge (experimental, DS4 V2):** puente Bluetooth → UHID virtual con salida de audio dedicada.

> **Known limitation / Nota importante (vibración + audio BT):** On SteamOS, the Linux `hid-playstation` kernel driver sends `0x11` rumble reports with the audio flag cleared, which can briefly interrupt DS4 V2 Bluetooth audio during strong vibration. If you notice audio cutouts when shooting, disable **Game Rumble** in Steam Controller Settings while using controller headphones.
> *(En SteamOS, el driver `hid-playstation` envía reportes de vibración que interrumpen brevemente el audio Bluetooth del DS4 V2. Si notas cortes al disparar, desactiva **Vibración del juego** en los ajustes del mando de Steam mientras uses audífonos en el mando).*

## Installation / Instalación
1. Download `NexusDeck-vX.Y.Z.zip` from [Releases](https://github.com/Flairman30/nexusdeck/releases) (or use **Install Plugin from URL** in Decky Loader).
2. In **Gaming Mode**, open Quick Access Menu (`...`) → Decky icon → Gear → **General** → enable **Developer mode**.
3. Go to **Developer / Third-Party Plugins** → **Install Plugin from ZIP File** (or **Install Plugin from URL**).

## Development & Tests
```bash
pnpm install --frozen-lockfile
pnpm exec tsc --noEmit
pnpm run build
DECKY_PLUGIN_SETTINGS_DIR="$(mktemp -d)" python3 -m unittest discover -s tests -v
node --check dist/index.js
node tests/test_ui.js
```

See [CHANGELOG.md](CHANGELOG.md) for the full version history.

## Support / Apoyar el proyecto
Nexus Deck is 100% free and open-source. If it makes your Steam Deck sessions better, you can support ongoing development on Ko-fi:

- ☕ https://ko-fi.com/flairman91
