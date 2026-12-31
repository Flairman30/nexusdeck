# Changelog — Nexus Deck

Historial completo de versiones de Nexus Deck.

## Versión 0.4.3 — Bridge con vibración + audio combinados e icono SVG nativo
- **Nexus Bridge sin cortes al vibrar:** `bridge_output()` ahora combina el estado de audio activo (`0xa0`, `0xf0 | flags` y volumen de audífonos/parlante) dentro de cada reporte `0x11` de vibración/LED que reenvía el Bridge.
- **Icono monocromático nativo:** reemplaza el emoji a color por un icono SVG minimalista (`currentColor`) que se integra con el estilo gris/blanco del menú de Decky.
- **Nota de vibración:** documentada la limitación del driver `hid-playstation` en modo Bluetooth normal dentro del `README.md` y *Opciones de audio*.

## Versión 0.4.2 — rediseño moderno de la interfaz QAM y pulido profesional
- **Interfaz moderna:** tarjeta superior con gradiente sutil, píldora `BT`/`USB` y barra de batería compacta; tarjeta de audio con porcentaje en grande a la derecha; presets LED resaltados con brillo; atajo integrado en `SliderField.description` y sección plegable *Acerca de*.
- **Calidad de código:** TypeScript en modo estricto (`src/types.ts`), gestor unificado a `pnpm`, módulo `py_modules/nexusdeck_core/updates.py` y `README.md` bilingüe con portada y badges.

## Versión 0.4.1 — fix SSL de GitHub, Xbox One S y preparación Decky Store
- **Fix SSL de actualizaciones en SteamOS:** carga el bundle de certificados del sistema (`/etc/ssl/certs/ca-certificates.crt` / `certifi`) en `fetch_latest_release()` para que *Buscar actualización* funcione dentro del runtime de Decky Loader.
- **Detección de Xbox One S / Series / Elite 2:** muestra nombre, tipo de conexión y porcentaje de batería (Bluetooth y USB) sin interferir con el audio del DS4 V2.
- **Donaciones Ko-fi:** enlace en `.github/FUNDING.yml`, `README.md` y botón `☕ Apoyar en Ko-fi` en el panel.
- **Decky Store:** módulos Python movidos a `py_modules/nexusdeck_core/`, `pnpm-lock.yaml` y portada `assets/cover.jpg` en `plugin.json`.

## Versión 0.4.0 — migración a `@decky/api` moderno (`api_version: 1`) y modularización
- **Frontend moderno (`@decky/api` + `@decky/ui`):** migrado de la API legacy (`api_version: 0`) a TypeScript ([`src/index.tsx`](src/index.tsx)) compilado con `@decky/rollup` (`api_version: 1`), usando `definePlugin`, `call` y `toaster` oficiales de Decky Loader.
- **Modularización del backend:** protocolo HID, CRC, codificador SBC, parser de jack/atajo y limitador PCM extraídos a `nexusdeck_core/protocol.py`.

## Versión 0.3.8 — sincronización en vivo, toast de volumen y presets LED
- **Sincronización en vivo de deslizadores:** el deslizador de audífonos y parlante se actualiza automáticamente al usar el atajo del mando sin pisar el arrastre manual.
- **Notificación toast de volumen:** al cambiar el volumen de audífonos con *Touchpad + Arriba/Abajo*, muestra un aviso discreto (`🎧 Audífonos: XX%`) en SteamOS.
- **Presets rápidos de LED (1 toque):** 6 colores predefinidos (Azul PS, Blanco, Rojo, Verde, Morado y Apagado) en la sección *Iluminación → Personalizado*.

## Versión 0.3.7 — atajo de volumen en el mando (Touchpad + Arriba/Abajo)
- **Atajo directo para audífonos:** mantén pulsado el **click del Touchpad + Cruceta Arriba / Abajo** mientras los audífonos están activos para subir o bajar el volumen en pasos de ~5% sin abrir el menú de Decky.

## Versión 0.3.6 — keepalive de audio frente a vibración
- **Keepalive de `audio_control` (`0x11` / `0xf0`) cada 200 ms:** reafirma la salida de audio activa durante transmisión en vivo sin tocar la vibración ni el LED del juego, mitigando cortes cuando Steam Input / `hid-playstation` envía ráfagas de vibración.

## Versión 0.3.5 — corrección de silencio de Steam Deck con audífonos
- **Sink virtual `Nexus_Deck_Silent`:** corrige *Silenciar Steam Deck con audífonos* usando `module-null-sink` en lugar de mutear `@DEFAULT_SINK@`, de modo que los parlantes de la Steam Deck quedan en silencio mientras `parec` sigue capturando el 100% del audio para los audífonos del mando. Al detener o desconectar, restaura la salida original automáticamente.

## Versión 0.3.4 — mejoras de interfaz QAM
- **Audio primero:** la sección *Audio del mando* sube justo debajo de la tarjeta del mando y *Modo de conexión* pasa a ser plegable (se expande automáticamente si Nexus Bridge está activo).
- **Deslizador activo:** indica con `· activo` la salida de audio en uso y coloca audífonos primero.
- **Debounce de volumen (100 ms):** reduce llamadas RPC al arrastrar los deslizadores para una respuesta más fluida.

## Versión 0.3.3 — limitador de audífonos y silencio opcional de SteamOS
- **Limitador suave de picos PCM para audífonos:** atenúa suavemente picos por encima de -6 dBFS (techo ~-2.5 dBFS) antes de codificar a SBC en la ruta de audífonos (`0x24`), evitando cortes en disparos y bajos fuertes sin alterar el volumen normal.
- **Silenciar salida de SteamOS con audífonos (opcional):** opción en ajustes de audio para silenciar temporalmente `@DEFAULT_SINK@` mientras los audífonos del mando están activos y restaurar su estado al detener.
- **CI automático:** nuevo workflow `.github/workflows/ci.yml` que ejecuta las pruebas de Python y UI en cada push a `main` y pull request.
- **Documentación:** historial de versiones movido de `README.md` a `CHANGELOG.md`.

## Versión 0.3.2 — estabilidad, concurrencia y flujo de release
- **Escrituras HID no bloqueantes:** nuevo helper `write_with_timeout()` con reintento acotado ante `BlockingIOError` para comandos de control, Bridge y reset de efectos; las tramas de audio congestionadas puntualmente se omiten en lugar de abortar la transmisión.
- **Concurrencia de efectos:** `effect()` libera `self.lock` durante la espera de vibración o gatillos y protege conflictos con `effect_active` y `effect_stop`, permitiendo cancelación limpia al descargar el plugin.
- **Detener audio en respaldo Bridge:** `stop_audio()` y el botón de la interfaz solo se bloquean cuando el Bridge está realmente activo, no cuando está en Bluetooth de respaldo.
- **Event loop e interfaz:** `status()` y `diagnostics()` ejecutan `scan()` en un hilo de trabajo; `refresh()` evita llamadas `status` solapadas; la validación de volúmenes en `_start_audio_locked()` ocurre antes de reemplazar `stop_event`.
- **Empaquetado y pruebas:** el workflow de release ejecuta `unittest`, `node --check dist/index.js` y `node tests/test_ui.js` antes de empaquetar, y excluye `tests/` del ZIP instalable. Se añaden pruebas de estabilidad y se eliminan `ResourceWarning` de `test_updates.py`.

## Versión 0.3.1 — corrección de detección Bluetooth
- Excluye únicamente el dispositivo USB virtual identificado por Nexus Deck (`HID_PHYS nexus-deck/virtual`) en lugar de excluir todos los nodos UHID.
- Diagnóstico disponible directamente cuando no se detecta ningún mando, con conteo Bluetooth/USB y del Bridge propio excluido.

## Versión 0.3.0 — Nexus Bridge experimental (DS4 V2)
- Modo de conexión seleccionable: **Bluetooth normal** o **Nexus Bridge** (guardado en `bridge-settings.json`).
- Crea un dispositivo UHID con VID/PID Sony y descriptor USB real, más un sink de audio separado `Nexus_Deck_Bridge` mediante PipeWire/PulseAudio.
- Si falta descriptor, permiso UHID o falla el arranque, vuelve a Bluetooth de respaldo y reintenta cada 30 s o al reconectar.

## Versión 0.2.6 — búsqueda de nuevas versiones
- Sección Actualizaciones: consulta `https://api.github.com/repos/Flairman30/nexusdeck/releases/latest` sin credenciales al iniciar y cada 6 horas.

## Versión 0.2.5 — audio automático e interfaz simplificada
- Audífonos automáticos activados inicialmente: observa el indicador del jack incluso con el panel cerrado.
- Volúmenes independientes guardados en `audio-settings.json` (rango 0–100%, 85% recomendado en parlante).

## Versión 0.2.4 — volumen en porcentaje
- Techo del parlante al 85% (67 unidades de 0–79) y audífonos al 76% (60 unidades).

## Versión 0.2.3 — jack automático y límite de volumen
- Lectura automática del indicador de jack 3.5 mm (byte 32, bit 5 en reportes HID BT del DS4 V2) con conmutación silenciosa entre `0x02` y `0x24`.
- Retira la ganancia PCM opcional de 0.2.2.

## Versión 0.2.2 — audio por jack y amplificación
- Selección manual entre Parlante del mando (`0x02`) y Audífonos jack 3.5 mm (`0x24`) con volúmenes independientes.

## Versión 0.2.1 (22 de diciembre de 2026)
- Recupera la detección de 0.1.x con rutas alternativas sysfs/hidraw e identificación de solo lectura por ioctl.
- Añade Diagnóstico de detección.

## Versión 0.2.0 (22 de diciembre de 2026)
- Modos LED: Control del juego, Personalizado (RGB + brillo) y Batería.
- Selección de monitor de audio y ajuste de volumen en vivo.

## Corrección 0.1.1 (21 de diciembre de 2026)
- Conexión directa a `/run/user/UID/pulse/native` para captura de monitor sin fallar con `pactl get-default-sink`.
