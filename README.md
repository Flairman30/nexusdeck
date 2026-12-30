# Nexus Deck

Adaptación independiente de DS4Windows Nexus para SteamOS en formato de plugin de **Decky Loader**. No es una distribución oficial de EmuCores, Sony, Valve ni Decky. Código bajo licencia `GPL-3.0-or-later`; se preservan los avisos del proyecto original (`NOTICE-upstream.txt`, `NOTICE-Nexus.md`, `NOTICE-ds-bridge-MIT.txt`).

## Características principales
- **Detección automática de mandos Sony** (DualShock 4 V1/V2, DualSense, DualSense Edge) vía `sysfs`/`hidraw`, sin requerir `root` ni modificar SteamOS.
- **Audio Bluetooth para DualShock 4 V2:**
  - Parlante del mando (`0x02`) y **audífonos por jack 3.5 mm** (`0x24`) con detección automática del jack incluso con el panel cerrado.
  - Volúmenes independientes persistentes (`audio-settings.json`) ajustables en vivo.
  - **Limitador suave de picos PCM** en audífonos (-6 dBFS de umbral, techo ~-2.5 dBFS) para evitar cortes en disparos y bajos fuertes.
  - Opción para **silenciar los parlantes de SteamOS** automáticamente mientras los audífonos del mando están activos.
- **Iluminación LED y efectos:** modos *Control del juego*, *Personalizado* (RGB + brillo) y *Batería*, más pruebas de vibración y gatillos adaptativos DualSense.
- **Nexus Bridge (experimental, DS4 V2):** puente Bluetooth → UHID virtual con salida de audio dedicada `Nexus_Deck_Bridge`.
- **Actualizaciones:** comprobación automática de nuevas Releases estables en GitHub.

## Instalación en Steam Deck
1. Descarga el archivo `NexusDeck-vX.Y.Z.zip` desde [Releases](https://github.com/Flairman30/nexusdeck/releases).
2. En **Gaming Mode**, abre el menú de acceso rápido (`...`) → icono de Decky → engranaje.
3. En **General**, activa **Developer mode**.
4. En **Developer / Third-Party Plugins**, usa **Install Plugin from ZIP File** y selecciona el ZIP descargado.
   - *Alternativa manual (Modo Escritorio):* extrae el ZIP de modo que la carpeta `NexusDeck` quede directamente en `~/homebrew/plugins/` y reinicia Decky Loader.
5. Vuelve a Gaming Mode y abre **Nexus Deck** desde el menú de Decky.

## Requisitos y alcance
- Requiere `libsbc.so.1` y `parec` (`pactl` opcional para detección de monitores y silencio temporal de SteamOS); no instala paquetes ni cambia reglas `udev`.
- No incluye remapeo, micrófono, audio háptico DualSense ni altavoz DualSense. Steam Input sigue gestionando los mandos.
- Actualmente usa la API legacy de Decky (`api_version: 0`).

## Desarrollo y pruebas
```bash
DECKY_PLUGIN_SETTINGS_DIR="$(mktemp -d)" python3 -m unittest discover -s tests -v
node --check dist/index.js
node tests/test_ui.js
```

Consulta [CHANGELOG.md](CHANGELOG.md) para ver el historial completo de versiones.

## Apoyar el proyecto
Nexus Deck es gratuito y de código abierto. Si te resulta útil en tu Steam Deck, puedes apoyar su desarrollo en Ko-fi:

- ☕ https://ko-fi.com/flairman91

