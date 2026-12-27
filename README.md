# Nexus Deck 0.3.2
Adaptación independiente de DS4Windows Nexus para SteamOS, en formato de
plugin de Decky Loader. No es una distribución oficial de EmuCores, Sony, Valve
ni Decky. Código GPL-3.0-or-later; se preservan avisos del proyecto original.

## Instalar
1. Guarda el ZIP completo en la Steam Deck (p. ej. Descargas).
2. En Gaming Mode abre el menú de acceso rápido (...), icono de Decky, engranaje.
3. En General activa Developer mode. En Developer/Third-Party Plugins busca
   Install Plugin from ZIP File y selecciona el ZIP si tu versión ofrece esa opción.
   Alternativa para versiones con instalación por URL: coloca el ZIP en una URL
   HTTPS de confianza bajo tu control y usa Install Plugin from URL.
4. Si no puedes usar ninguna opción, en modo escritorio extrae el ZIP. La carpeta
   NexusDeck debe quedar directamente dentro de ~/homebrew/plugins (o el directorio
   de plugins de tu instalación). Utiliza permisos normales del propietario de los
   plugins y reinicia Decky Loader o la Steam Deck. Nunca reemplaces otros plugins.
5. Vuelve a Gaming Mode y abre Nexus Deck desde Decky.
   Desinstala desde el engranaje de Decky si quieres retirarlo.

## Qué hace el modo Bluetooth normal (base histórica)
- Detecta mandos Sony auténticos DS4 (V1/V2), DualSense y Edge mediante sysfs/hidraw.
- Prueba color, vibración (1 segundo), resistencia de gatillos DualSense (3 segundos).
- Altavoz DS4 V2 Bluetooth: tono generado (2 segundos) y captura del audio de la
  salida habitual con PipeWire/PulseAudio. Requiere libsbc.so.1 y parec (pactl opcional para búsqueda alternativa);
  no instala paquetes ni modifica el sistema. No requiere Windows/Proton.
- El audio sigue sonando en la salida habitual; no es un dispositivo de salida
  virtual independiente. Detén el audio con el botón correspondiente.
- Los modos LED se conservan mientras el backend esté activo. Al reiniciar Decky, vuelve al modo juego. No modifica perfiles de Steam.

## Primeras pruebas (interfaz de versiones anteriores)
1. Empareja el mando desde Bluetooth de SteamOS (o USB para efectos).
2. Abre el plugin, actualiza y selecciona el mando. Si indica que no tiene acceso
   HID, no fuerces permisos globales ni desactives protección del sistema.
   Comunica el problema junto con la versión de SteamOS y Decky.
3. Prueba la luz y vibración. Steam Input y el controlador de Linux pueden
   sobrescribir estos efectos: es normal que una escritura HID no garantice el
   efecto físico. El plugin no desconecta el driver ni hace grab de inputs.
4. Para DS4 V2 Bluetooth: comienza con un volumen de 10–18 y el botón de tono.
   Si el tono se escucha, prueba Enviar audio del sistema mientras reproduces
   audio. Pulsa Detener audio antes de cambiar de mando o probar otros efectos.
5. Si un mando se desconecta, reconéctalo y actualiza. Si se queda en un estado
   extraño, detén el audio y vuelve a conectar el mando. No uses esta versión
   mientras dependes de entrada ininterrumpida.

## Alcance de la base Bluetooth (versiones anteriores)
No es una conversión completa del Nexus de Windows. No incluye perfiles,
remapeo, emulación de mandos, audio háptico DualSense, micrófono, ni envío de
audio al altavoz DualSense. Steam Input sigue siendo responsable de los mandos.
La ruta DS4 utiliza tramas SBC 32 kHz, 4 bloques de 128 muestras por reporte
(0x17; 16 ms), CRC Bluetooth y control 0x11 adaptados del proyecto proporcionado.
El control por HID y el audio BT requieren comprobación física; una prueba de
software no demuestra compatibilidad real. El panel usa la API legacy de Decky
(api_version 0), que sigue presente en el loader al momento del desarrollo;
si tu versión no la admite, será necesario migrar a la API moderna.
El backend se ejecuta con los permisos predeterminados de Decky (sin flag _root).
No crea servicios ni cambia drivers, reglas udev o archivos de SteamOS.

## Validación local
Ejecutado en Linux x86_64: cuarenta pruebas de reportes, codificación SBC, CRC,
validaciones, captura PCM simulada, rutas de monitor y diagnóstico.
La prueba con un servidor PulseAudio aislado no pudo ejecutarse por
restricciones de sockets del entorno de pruebas.
Sintaxis del JavaScript comprobada con Node. No se ha ejecutado en una Steam Deck
real ni validado físicamente el sonido, la vibración o los gatillos.

Fuente: main.py y dist/index.js (JavaScript legible, sin minificación).
Pruebas: python3 -m unittest discover -s tests -v
Referencia de estructura: https://github.com/SteamDeckHomebrew/decky-plugin-template

## Corrección 0.1.1 (21 de diciembre de 2026)
- Corrige la ruta que abortaba con `pactl get-default-sink` (exit status 1).
- Conecta a la sesión del usuario mediante /run/user/UID/pulse/native y usa
  el monitor predeterminado; si no funciona, busca un monitor mediante pactl.
- Solo captura la salida del sistema, nunca el micrófono por defecto.
- Muestra errores de conexión/captura y del socket en el panel.
- Espera muestras PCM antes de armar el audio del mando, limita la espera
  y conserva el protocolo Bluetooth que funcionó en la prueba física del tono.
- No requiere modificar SteamOS ni instalar drivers; no requiere root.
- Si la captura falla, envía una foto del nuevo mensaje. No cambies permisos
  de /run/user ni de PipeWire para intentar resolverlo.

Para actualizar, detén el audio, desinstala la versión anterior desde Decky,
instala el ZIP de la nueva versión y abre el plugin. Verifica la versión
mostrada en la cabecera del panel.

## Novedades 0.2.0 (22 de diciembre de 2026)
- **Control del juego:** modo predeterminado. El plugin deja de enviar sus
  propios colores. Si Steam Input o el juego ya soportan la luz del mando,
  podrán cambiarla sin que el plugin imponga un color. No intercepta ni
  reenvía reportes del juego; para juegos que requieren un dispositivo USB
  virtual se necesita una integración posterior con DS-Bridge. El color
  anterior puede quedar hasta que el juego envíe otro.
- **Personalizado:** valores RGB 0–255, brillo 0–100% y botón para apagar.
- **Batería:** usa únicamente los datos de power_supply asociados al mando
  por el driver de Linux; si no están disponibles, no inventa un porcentaje.
  Verde >50%, amarillo 21–50%, rojo <=20%; revisa cada 5 s y envía cuando cambia
  la banda. Durante el audio pausa las escrituras LED para evitar conflictos.
  Steam Input puede sobrescribir el color personalizado o de batería.
- **Audio:** monitor predeterminado o selección de un monitor concreto.
  Ajusta el volumen del altavoz durante la transmisión con Aplicar volumen
  en vivo, sin reiniciar la captura; la escala física del DS4 es 0–60, no %.
  Sigue duplicando la salida habitual (no redirige exclusivamente el juego).
- El paquete de audio SBC 0x17 es idéntico al que se probó físicamente con
  el tono de 0.1.0. Cambiamos el control 0x11 para no declarar válidos los
  campos de color y vibración (F0). Si el mando no reproduce el tono, activa
  **Compatibilidad de audio antigua** para volver al reporte F3 original
  (puede cambiar el color del mando).
- El modo LED se guarda por mando en memoria mientras Decky esté activo;
  todavía no hay perfiles persistentes por juego, audio háptico, micrófono
  ni puente USB virtual. Las pruebas de gatillos DualSense siguen siendo
  manuales y experimentales.

### Prueba en Steam Deck
1. Comprueba que aparezca el porcentaje correcto. Prueba LED personalizado
   y modo batería. Si aparece no disponible, envía una foto.
2. Selecciona Control del juego. En un juego con soporte LED, verifica que
   cambie por sus eventos. Si no cambia, indica el juego y si Steam Input
   está activado. El color no se puede generar a partir de eventos que el
   juego no envíe.
3. Prueba el tono, primero sin compatibilidad antigua; si no se oye, actívala.
4. Reproduce audio del sistema y prueba el monitor predeterminado. Si falla,
   detecta salidas y selecciona la que corresponda a los altavoces.
5. Si se oye el audio en el mando, ajusta volumen y pulsa Aplicar volumen
   en vivo. Si aparece error, envía la foto del mensaje completo.

## Corrección 0.2.1 (22 de diciembre de 2026)
- Recupera la ruta de detección de la versión 0.1.x y añade rutas alternativas
  sysfs/hidraw e identificación de solo lectura por ioctl.
- Independiza la detección de la lectura opcional de batería y conserva mandos
  identificados aunque no tengan permiso de escritura.
- Mantiene un backend de instancia real para compatibilidad con llamadas de
  Decky que pasen la clase o una instancia del plugin.
- El panel distingue un error de conexión del backend de una lista vacía.
- Añade Diagnóstico de detección con el número de nodos HID y mandos Sony.
  Si aún no aparecen mandos, comprueba que SteamOS detecte el control, pulsa
  Diagnóstico de detección y comparte el mensaje completo.
- Pruebas simuladas: detección con batería inaccesible, identificación alternativa,
  filtro de dispositivos, compatibilidad de llamada y ausencia de mandos.
  No se ha validado en la Steam Deck física; la causa exacta de la regresión
  aún requiere confirmación.

## Versión 0.2.2 — audio por jack y amplificación
La prueba física de 0.2.1 confirmó detección del DS4 V2 Bluetooth, batería
y duplicación del audio del sistema al parlante. Conservamos esa ruta.
- En Audio DS4 V2, elige Parlante del mando o Audífonos (jack 3,5 mm).
  Para audífonos se activan ambos canales del reporte 0x11 y se usa el
  destino 0x24, según DualShock4BluetoothAudioProtocol.cs y
  DualShock4BluetoothSpeakerPassthrough.cs del código fuente facilitado.
  La salida por jack es experimental; no se verificó físicamente.
- Volúmenes independientes: 18 para parlante y 8 para audífonos inicialmente.
  Empieza bajo y sube gradualmente. El volumen del destino activo se puede
  actualizar sin detener el audio.
- Amplificación opcional del PCM de sistema para parlante: 100% a 200%.
  100% conserva la señal anterior. Detén el audio para cambiarla. Aumenta
  poco a poco; la señal puede saturar. No se aplica al tono ni a audífonos.
- No detecta automáticamente el jack ni redirige la salida habitual de
  SteamOS; elige manualmente el destino. No habilita el micrófono.
- Si no se oye el tono por el jack, elige compatibilidad de audio antigua
  y comunica el resultado (izquierdo/derecho/ambos o silencio).
- Se conservan detección, batería, efectos y protocolos anteriores.
- 26 pruebas de software superadas. El jack y el volumen físico requieren
  verificación en tu Steam Deck.

## Versión 0.2.3 — jack automático y límite de volumen
- Modo predeterminado Automático · detectar jack. Durante una transmisión
  iniciada por el usuario, lee el indicador de conexión en los reportes HID
  del DS4 V2 Bluetooth (byte 32, bit 5; CRC de entrada válido). Se basa en
  la documentación pública DS4-USB de psdevwiki y el formato BT del driver
  hid-playstation de Linux. No registra botones ni modifica su entrada.
- Cambia entre destinos 0x02 y 0x24 con una confirmación estable del estado
  del jack y silenciamiento antes de enviar el nuevo ajuste. En el flujo
  directo de 0.2.3 no reinicia la captura PCM; en la política en segundo
  plano añadida desde 0.2.5 la conmutación detiene y reinicia el trabajador
  de audio y su captura. Los volúmenes de cada destino se mantienen por separado.
- Si el indicador no está disponible o se pierde, detiene la transmisión
  con un mensaje: selecciona el modo manual. Si hay incompatibilidad física
  con el jack, sigue disponible el modo parlante anterior.
- Retira la ganancia PCM opcional de 0.2.2. Se conserva un techo de 60
  unidades físicas para el parlante, por debajo del rango de 0x4F usado
  en el código de referencia, y se inicia con 18. No es una garantía
  térmica/acústica: si hay distorsión o calentamiento, reduce el volumen
  o detén la transmisión. Audífonos empiezan en 8; ajuste independiente.
- El modo automático no inicia audio sin permiso: pulsa Enviar audio del
  sistema primero. Si el jack está conectado, selecciona audífonos;
  si se retira, cambia a parlante. No modifica la salida habitual de SteamOS.
- Se mantienen los modos manuales, batería, diagnóstico y efectos.
- 30 pruebas locales superadas, incluido cambio simulado en ambos sentidos,
  CRC, validación del límite, y estado de jack ausente. No se ha probado
  físicamente la salida por jack ni el cambio automático.

Prueba: instala el ZIP, abre el plugin, deja Automático, inicia audio al
parlante, conecta el jack a volumen bajo y luego retíralo. Comprueba si
cambia el indicador de salida activa y si efectivamente se oye cada destino.

## Versión 0.2.4 — volumen en porcentaje
- Techo del parlante: 85% de la escala de referencia 0–79, es decir 67
  unidades. Validado al iniciar, actualizar en vivo y cambiar el destino.
- El volumen de audífonos conserva su techo anterior de 60 unidades
  (76% de la escala de referencia). Los valores iniciales son 23% para
  parlante y 10% para audífonos, equivalentes a las 18 y 8 unidades previas.
- No se reintroduce amplificación digital. La detección automática del
  jack y selección manual se conservan. Incrementa el nivel gradualmente.
  Si se percibe distorsión o calentamiento, reduce el volumen o detén el audio.
- 31 pruebas locales superadas; el jack y el límite acústico siguen
  pendientes de prueba física. Los porcentajes representan ajustes del
  protocolo, no una medición de presión sonora ni una garantía de seguridad.

## Versión 0.2.5 — audio automático e interfaz simplificada
- Audífonos automáticos activados inicialmente. El backend observa el
  indicador del jack del DS4 V2 Bluetooth incluso con el panel cerrado.
  Al insertar audífonos se inicia la captura de la salida habitual; al
  retirar, la captura se detiene salvo que hayas activado expresamente el
  parlante. Los audífonos tienen prioridad sobre ese interruptor.
- Parlante del mando: un solo interruptor para iniciar o detener el audio.
  Al cargar Decky tras reiniciar, el parlante está apagado. Al cerrar el
  panel, la política sigue activa hasta desactivarla o descargar el plugin.
  Las opciones avanzadas permiten detener todo y desactivar el modo auto.
- Volúmenes independientes: los deslizadores aplican cambios directamente,
  sin botón adicional. Se conservan al detener y reiniciar audio y se guardan
  en audio-settings.json bajo DECKY_PLUGIN_SETTINGS_DIR (si está disponible),
  o bajo ~/.config/nexus-deck. El estado de audífonos automáticos se guarda
  también. La reinstalación conserva ajustes si Decky conserva ese directorio.
- Ambos deslizadores tienen rango 0–100% (0–79 unidades de protocolo).
  En el parlante se marca 85% como máximo recomendado de esta versión y
  por encima aparece una advertencia de distorsión o calentamiento.
  No hay amplificación digital. No es un límite acústico ni una garantía
  física; el 100% requiere cuidado. Los audífonos comienzan al 10% si no
  hay un ajuste guardado; reduce el nivel antes de conectarlos.
- Panel: estado del mando, audio activo/espera, dos interruptores y dos
  deslizadores. Iluminación, efectos y diagnósticos siguen disponibles
  en secciones desplegables. No se inicia captura cuando no hay jack ni
  parlante habilitado. Si falla la lectura, se muestra un aviso.
- Se conservan detección, batería, tonos, iluminación y efectos. La salida
  habitual de SteamOS continúa activa; no es aún una salida virtual separada.
- Validación local: 35 pruebas Python (incluida política de fondo, cambio
  de destino, reinicio de captura, persistencia y límites) y 3 escenarios
  simulados de interfaz con Node. No se ha probado físicamente 0.2.5.
  La versión anterior sí fue confirmada por el usuario para audio por jack.
- Para ejecutar pruebas sin alterar ajustes reales:
  DECKY_PLUGIN_SETTINGS_DIR="$(mktemp -d)" python3 -m unittest discover -s tests -v
  node tests/test_ui.js

## Versión 0.2.6 — búsqueda de nuevas versiones
- Sección Actualizaciones: versión instalada, Buscar actualización,
  aviso visible en la parte superior si hay una versión más reciente,
  y enlace a su Release. No descarga ni ejecuta automáticamente archivos.
- Consulta la API pública de GitHub /repos/OWNER/REPO/releases/latest
  por HTTPS sin credenciales. Solo compara versiones estables vX.Y.Z
  (también admite X.Y.Z); no interpreta etiquetas de pre-release.
- Comprueba al iniciar y cada seis horas mientras Decky esté activo,
  además de la búsqueda manual (caché breve para evitar abuso).
- Esta distribución 0.3.2 usa el repositorio oficial
  https://github.com/Flairman30/nexusdeck, configurado en package.json.
  Las versiones de prueba se publican como pre-release y pueden descargarse
  manualmente; el buscador sigue mostrando únicamente Releases estables.
- Al empaquetar para distribución pública, el desarrollador puede definir
  update_repository en package.json con su propio repositorio. Ese valor
  tiene prioridad sobre cualquier configuración local y no se puede
  cambiar desde el panel. No uses el repositorio de otro proyecto.
- Para publicar: crea una Release estable en tu repositorio público,
  etiqueta v0.2.6 (o la versión siguiente), y adjunta el ZIP instalable
  de NexusDeck al lanzamiento. Subir un archivo al repositorio sin crear
  la Release no basta. Cuando publiques v0.2.7 los usuarios de 0.2.6
  verán el aviso. No marques el lanzamiento como pre-release si deseas
  que aparezca en este canal de actualizaciones.
- Se conservan las funciones y límites de audio de 0.2.5.
- 40 pruebas Python y 4 escenarios de interfaz superados localmente.
  El flujo de GitHub se probó con respuestas simuladas. Todavía no se
  verificó el repositorio real ni la apertura del navegador de Steam Deck.

## Versión 0.3.0 — Nexus Bridge experimental (DS4 V2)
El comportamiento normal de Nexus Deck se mantiene por defecto. En el panel
**Modo de conexión** se puede elegir Bluetooth normal o Nexus Bridge.
Se guarda la preferencia en bridge-settings.json, independiente del volumen;
al reiniciar o reconectar se intenta recuperar el modo elegido. Si falta el
descriptor, permiso UHID o falla el arranque, se vuelve al funcionamiento
Bluetooth de respaldo; la preferencia no cambia. Se vuelve a intentar cuando
se reconecta el mando o transcurre el intervalo de reintento de 30 segundos.

### Prueba del Bridge
1. Elige Nexus Bridge. Conecta tu DS4 V2 mediante un cable USB de datos.
2. Pulsa Guardar descriptor USB una vez. Desconecta el cable, enciende el
   mando y conéctalo por Bluetooth. Espera «USB HID virtual activo».
3. Comprueba botones, sticks, vibración y luz en Steam. El Bridge crea un
   HID identificado con bus USB, VID/PID Sony y el descriptor real.
4. Se crea una salida de sonido separada llamada Nexus_Deck_Bridge mediante
   PipeWire/PulseAudio. El plugin captura exclusivamente su monitor y envía
   el PCM codificado a la salida del mando usando la ruta Bluetooth existente.
   El jack tiene prioridad si la opción automática está activada. Para probar,
   selecciona esa salida en el mezclador de aplicaciones (modo escritorio) o
   en un juego que permita seleccionar su dispositivo de audio. No se cambia
   deliberadamente la salida predeterminada del sistema.
5. Prueba primero con un volumen bajo. El 85% sigue siendo la recomendación
   máxima del parlante, no un límite acústico medido; 100% no aplica ganancia
   digital. Los volúmenes se conservan al cambiar de modo.
6. Si aparecen mandos duplicados, hay retraso o conflicto de efectos, selecciona
   Bluetooth normal. El dispositivo UHID y el módulo de audio propios se cierran
   al apagar el mando, cambiar de modo o descargar el plugin. Reinicia el juego
   si este solo detecta mandos al arrancar.

### Limitaciones
- UHID no es un dispositivo USB físico ni emula las interfaces USB Audio Class
  del DS4. El sink de audio separado es genérico. No se garantiza que Ghost of
  Tsushima, The Last of Us u otros juegos lo asocien automáticamente al mando
  ni que envíen exclusivamente sus efectos de altavoz. Verificación futura:
  emulación USB completa incluyendo endpoints de audio, si resulta viable.
- El controlador físico sigue visible; Steam puede mostrar dos mandos o enviar
  feedback concurrente. No se fuerza la exclusividad ni se cambian permisos,
  udev, drivers, servicios o archivos de SteamOS. Si /dev/uhid no es accesible,
  el modo normal queda disponible.
- Primera etapa limitada a DualShock 4 V2 Bluetooth. No incluye micrófono ni
  emulación USB de Xbox/DualSense. Las pruebas de integración son simuladas.
- Traducciones HID basadas en ds-bridge 0.1.1, MIT (ver NOTICE-ds-bridge-MIT.txt).
  Se ha revisado la estructura de reportes con el driver hid-playstation de Linux,
  incluyendo la calibración y la cantidad de muestras táctiles de cada bus.
  El código experimental original no se instala como daemon independiente.


## Versión 0.3.1 — corrección de detección Bluetooth
- La versión 0.3.0 excluía indiscriminadamente los nodos bajo UHID. BlueZ
  puede presentar también mandos Bluetooth reales mediante ese mecanismo.
- Ahora se excluye únicamente el dispositivo USB virtual identificado por
  Nexus Deck (HID_PHYS nexus-deck/virtual). Los demás nodos siguen la
  detección de la versión 0.2.6.
- Diagnóstico disponible directamente cuando no se detecta ningún mando,
  con conteo Bluetooth/USB y del Bridge propio excluido.
- Se conservan las preferencias, el volumen, el jack automático y el Bridge
  experimental. Tras instalar, prueba primero Bluetooth normal. No hay que
  editar los permisos o el Bluetooth de SteamOS ni emparejar de nuevo si
  el mando ya está conectado.
- Prueba de regresión con nodos UHID simulados: fallaba con 0.3.0 y funciona
  con 0.3.1. No se ha verificado con hardware físico.

## Versión 0.3.2 — estabilidad, concurrencia y flujo de release
- **Escrituras HID no bloqueantes:** nuevo helper `write_with_timeout()` con
  reintento acotado ante `BlockingIOError` para comandos de control, Bridge y
  reset de efectos; las tramas de audio congestionadas puntualmente se omiten
  en lugar de abortar la transmisión.
- **Concurrencia de efectos:** `effect()` libera `self.lock` durante la espera
  de vibración o gatillos y protege conflictos con `effect_active` y
  `effect_stop`, permitiendo cancelación limpia al descargar el plugin.
- **Detener audio en respaldo Bridge:** `stop_audio()` y el botón de la
  interfaz solo se bloquean cuando el Bridge está realmente activo, no cuando
  está en Bluetooth de respaldo.
- **Event loop e interfaz:** `status()` y `diagnostics()` ejecutan `scan()` en
  un hilo de trabajo; `refresh()` evita llamadas `status` solapadas; la
  validación de volúmenes en `_start_audio_locked()` ocurre antes de reemplazar
  `stop_event`.
- **Empaquetado y pruebas:** el workflow de release ejecuta `unittest`,
  `node --check dist/index.js` y `node tests/test_ui.js` antes de empaquetar,
  y excluye `tests/` del ZIP instalable. Se añaden pruebas de estabilidad y se
  eliminan `ResourceWarning` de `test_updates.py`.
