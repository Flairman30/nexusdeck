/* SPDX-License-Identifier: GPL-3.0-or-later. Decky Loader modern plugin (@decky/api). */
import React, { useEffect, useRef, useState } from "react";
import { call, definePlugin, toaster } from "@decky/api";
import {
  ButtonItem,
  PanelSection,
  PanelSectionRow,
  SliderField,
  TextField,
  ToggleField,
} from "@decky/ui";
import type {
  ActionResult,
  BridgeStatus,
  ControllerDevice,
  SourcesResult,
  StatusResponse,
  UpdateStatus,
} from "./types";

const tint = "#72d6bd";
const titleStyle: React.CSSProperties = { fontWeight: 700, color: tint };
const toRaw = (pct: number) => Math.round((pct * 79) / 100);
const toPercent = (raw: number) => Math.round((raw * 100) / 79);
const modes: Record<string, string> = {
  auto: "Control del juego",
  manual: "Personalizado",
  battery: "Según batería",
};
const LED_PRESETS: Array<[string, [number, number, number]]> = [
  ["Azul PS", [25, 110, 240]],
  ["Blanco", [255, 255, 255]],
  ["Rojo", [235, 45, 45]],
  ["Verde", [45, 210, 95]],
  ["Morado", [160, 60, 245]],
  ["Apagado", [0, 0, 0]],
];

const hint = (text: string) => (
  <PanelSectionRow>
    <div style={{ fontSize: 12, color: "#c4d4df", overflowWrap: "anywhere" }}>{text}</div>
  </PanelSectionRow>
);

function Content() {
  const [data, setData] = useState<StatusResponse>({
    devices: [],
    active: false,
    message: "Buscando mandos…",
    audio_volume: 18,
  });
  const [selected, setSelected] = useState("");
  const [speakerVolume, setSpeakerVolume] = useState(23);
  const [headphoneVolume, setHeadphoneVolume] = useState(10);
  const [advanced, setAdvanced] = useState(false);
  const [bridgeOpen, setBridgeOpen] = useState(false);
  const [ledOpen, setLedOpen] = useState(false);
  const [effectsOpen, setEffectsOpen] = useState(false);
  const [aboutOpen, setAboutOpen] = useState(false);
  const initialized = useRef(false);
  const refreshing = useRef(false);
  const volumeQueue = useRef(Promise.resolve());
  const volumeTimers = useRef<Record<string, ReturnType<typeof setTimeout>>>({});
  const sliderBusyUntil = useRef({ speaker: 0, headphones: 0 });
  const lastHpVol = useRef<number | null>(null);
  const [strength, setStrength] = useState(35);
  const [rgb, setRGB] = useState<[number, number, number]>([25, 110, 240]);
  const [brightness, setBrightness] = useState(100);
  const [sources, setSources] = useState<string[]>([]);
  const [source, setSource] = useState("@DEFAULT_MONITOR@");
  const [compat, setCompat] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [backendError, setBackendError] = useState("");
  const [loaded, setLoaded] = useState(false);
  const [repoText, setRepoText] = useState("");
  const [repoOpen, setRepoOpen] = useState(false);
  const [updateBusy, setUpdateBusy] = useState(false);
  const [updateMessage, setUpdateMessage] = useState("");

  const refresh = async () => {
    if (refreshing.current) return;
    refreshing.current = true;
    try {
      const d = await call<[], StatusResponse>("status");
      if (!Array.isArray(d?.devices)) throw new Error("Respuesta de detección inválida");
      setData(d);
      setLoaded(true);
      setBackendError("");
      const now = Date.now();
      const spPct = toPercent(d.route_volumes?.speaker ?? 18);
      const hpPct = toPercent(d.route_volumes?.headphones ?? 8);
      if (!initialized.current) {
        initialized.current = true;
        lastHpVol.current = hpPct;
        setSpeakerVolume(spPct);
        setHeadphoneVolume(hpPct);
        setSource(d.policy_source || "@DEFAULT_MONITOR@");
        setCompat(!!d.policy_compat);
        setRepoText(d.updates?.repository || "");
      } else {
        if (now > sliderBusyUntil.current.speaker) setSpeakerVolume(spPct);
        if (now > sliderBusyUntil.current.headphones) {
          if (lastHpVol.current !== null && lastHpVol.current !== hpPct) {
            try {
              toaster.toast({
                title: "Nexus Deck",
                body: `🎧 Audífonos: ${hpPct}%`,
                duration: 1800,
              });
            } catch (_) {}
          }
          lastHpVol.current = hpPct;
          setHeadphoneVolume(hpPct);
        }
      }
      setSelected((old) =>
        d.devices.some((x: ControllerDevice) => x.id === old) ? old : d.policy_device || d.devices[0]?.id || ""
      );
    } catch (e) {
      setBackendError(String(e));
    } finally {
      refreshing.current = false;
    }
  };

  useEffect(() => {
    refresh();
    const timer = setInterval(refresh, 1000);
    return () => clearInterval(timer);
  }, []);

  const device = data.devices.find((x: ControllerDevice) => x.id === selected);
  const mode = device?.led?.mode || "auto";

  useEffect(() => {
    if (device?.led) {
      setRGB(device.led.rgb);
      setBrightness(device.led.brightness);
    }
  }, [device?.key]);

  const run = async (fn: () => Promise<ActionResult>, quietOnOk = false) => {
    setBusy(true);
    try {
      const res = await fn();
      setMessage(quietOnOk && res?.ok ? "" : res?.message || "");
      await refresh();
    } catch (e) {
      setMessage(String(e));
    } finally {
      setBusy(false);
    }
  };

  const refreshSources = async () => {
    setBusy(true);
    try {
      const r = await call<[], SourcesResult>("list_audio_sources");
      setSources(r.sources || []);
      setSource((old) =>
        old === "@DEFAULT_MONITOR@" || (r.sources || []).includes(old) ? old : "@DEFAULT_MONITOR@"
      );
      setMessage(r.message || "");
    } catch (e) {
      setMessage(String(e));
    } finally {
      setBusy(false);
    }
  };

  const bridge: BridgeStatus = data.bridge || {
    mode: "native",
    active: false,
    descriptor: false,
    message: "",
    sink: null,
  };
  const bridgeRequested = bridge.mode === "bridge";
  const activeHere = data.active && data.audio_device === selected;
  const enabled = !backendError && !!device && device.writable && !busy && !activeHere && !bridge.active;
  const sense = device && (device.pid === 0xce6 || device.pid === 0x0df2);
  const speaker = !!device?.speaker;

  const configure = (opts: {
    device?: string | null;
    auto_jack?: boolean | null;
    speaker_on?: boolean | null;
    source?: string | null;
    compatibility?: boolean | null;
    mute_deck_on_headphones?: boolean | null;
  }) =>
    run(
      () =>
        call(
          "configure_audio",
          opts.device ?? null,
          opts.auto_jack ?? null,
          opts.speaker_on ?? null,
          opts.source ?? null,
          opts.compatibility ?? null,
          opts.mute_deck_on_headphones ?? null
        ),
      true
    );

  const apply = (m: string, color = rgb, b = brightness) =>
    run(() => call("set_led", selected, m, color, b));

  const effect = (action: string, val = strength) =>
    run(() => call("effect", selected, action, val));

  const selectDevice = (d: any) => {
    setSelected(d.id);
    if (d.speaker) configure({ device: d.id });
  };

  const chooseSource = (s: string) => {
    setSource(s);
    configure({ source: s });
  };

  const changeVolume = (which: "speaker" | "headphones", v: number) => {
    v = Math.round(v);
    sliderBusyUntil.current[which] = Date.now() + 1200;
    if (which === "headphones") lastHpVol.current = v;
    (which === "speaker" ? setSpeakerVolume : setHeadphoneVolume)(v);
    const send = () => {
      volumeQueue.current = volumeQueue.current
        .catch(() => {})
        .then(async () => {
          try {
            const res = await call<[number, string], any>("set_audio_volume", toRaw(v), which);
            if (!res?.ok) setMessage(res?.message || "");
          } catch (e) {
            setMessage(String(e));
          }
        });
    };
    if (volumeTimers.current[which]) clearTimeout(volumeTimers.current[which]);
    volumeTimers.current[which] = setTimeout(send, 100);
  };

  const testTone = (r: string) =>
    run(
      () =>
        call(
          "start_audio",
          selected,
          toRaw(r === "headphones" ? headphoneVolume : speakerVolume),
          false,
          source,
          compat,
          r
        ),
      true
    );

  const policyHere = data.policy_device === selected || (!data.policy_device && speaker);
  const jackLabel =
    data.jack_connected === true
      ? "Audífonos conectados"
      : data.jack_connected === false
      ? "Sin audífonos"
      : "Esperando estado del jack";
  const audioLabel = activeHere
    ? data.audio_route === "headphones"
      ? "Audífonos activos"
      : "Parlante activo"
    : data.auto_jack && speaker
    ? "Audio en espera"
    : "Audio desactivado";
  const updates = data.updates || {
    current: "0.4.3",
    state: "unconfigured",
    repository: "",
    message: "Configura el repositorio público de GitHub.",
  };

  const updateAction = async (fn: () => Promise<any>, closeRepo = false) => {
    setUpdateBusy(true);
    setUpdateMessage("");
    try {
      const res = await fn();
      if (!res?.ok) setUpdateMessage(res?.message || "No se pudo buscar.");
      if (res?.repository) setRepoText(res.repository);
      if (closeRepo && res?.repository) setRepoOpen(false);
      await refresh();
    } catch (e) {
      setUpdateMessage(String(e));
    } finally {
      setUpdateBusy(false);
    }
  };

  const openRelease = () => {
    const url = updates.release_url;
    if (!url || !/^https:\/\/github\.com\/[A-Za-z0-9-]+\/[A-Za-z0-9_.-]+\/releases\/tag\/v?\d+\.\d+\.\d+$/.test(url))
      return;
    try {
      const w = window as any;
      if (w.SteamClient?.System?.OpenInYourBrowser) {
        w.SteamClient.System.OpenInYourBrowser(url);
      } else if (!window.open?.(url, "_blank", "noopener,noreferrer")) {
        setUpdateMessage("Abre esta dirección en el navegador: " + url);
      }
    } catch (_) {
      setUpdateMessage("Abre esta dirección en el navegador: " + url);
    }
  };

  const battery = device?.battery;
  const color =
    battery == null ? "#8192a4" : battery <= 20 ? "#ff7777" : battery <= 50 ? "#eeb65a" : "#6ad99a";
  const swatch = `rgb(${rgb.map((c) => Math.round((c * brightness) / 100)).join(",")})`;

  return (
    <div>
      <PanelSection title={`Nexus Deck · v${updates.current}`}>
        <PanelSectionRow>
          <div
            style={{
              borderRadius: 10,
              padding: "11px 12px",
              background: "linear-gradient(135deg, #162632 0%, #1d3540 100%)",
              border: "1px solid rgba(114, 214, 189, 0.22)",
            }}
          >
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
              <div style={{ ...titleStyle, fontSize: 14 }}>
                {backendError
                  ? "Error de conexión"
                  : !loaded
                  ? "Detectando mandos…"
                  : device
                  ? device.name
                  : "Sin mando conectado"}
              </div>
              {device && (
                <span
                  style={{
                    fontSize: 10,
                    fontWeight: 700,
                    padding: "2px 7px",
                    borderRadius: 999,
                    background: "rgba(114, 214, 189, 0.16)",
                    color: tint,
                    letterSpacing: "0.04em",
                    flexShrink: 0,
                  }}
                >
                  {device.transport === "Bluetooth" ? "BT" : "USB"}
                </span>
              )}
            </div>
            {(backendError || !loaded || !device || !device.writable) && (
              <div style={{ fontSize: 11, marginTop: 4, color: "#b6c7d4" }}>
                {backendError
                  ? backendError
                  : !loaded
                  ? "Esperando respuesta de Decky…"
                  : !device
                  ? "Conecta un mando PlayStation o Xbox desde SteamOS."
                  : "Solo lectura · batería disponible"}
              </div>
            )}
            {device && (
              <div style={{ marginTop: 8 }}>
                <div
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    fontSize: 11,
                    color,
                    fontWeight: 600,
                  }}
                >
                  <span>{device.charging === "Charging" ? "⚡ Cargando" : "Batería"}</span>
                  <span>{battery == null ? "N/D" : `${battery}%`}</span>
                </div>
                {battery != null && (
                  <div style={{ height: 5, background: "rgba(255,255,255,0.12)", borderRadius: 999, marginTop: 4, overflow: "hidden" }}>
                    <div style={{ height: "100%", width: `${battery}%`, background: color, borderRadius: 999 }} />
                  </div>
                )}
              </div>
            )}
          </div>
        </PanelSectionRow>
        {data.devices.length > 1 &&
          data.devices.map((d: ControllerDevice) => (
            <PanelSectionRow key={d.id}>
              <ButtonItem layout="below" onClick={() => selectDevice(d)} disabled={busy || data.active}>
                {(selected === d.id ? "✓ " : "") + d.name + " · " + d.transport}
              </ButtonItem>
            </PanelSectionRow>
          ))}
        {updates.state === "available" && (
          <PanelSectionRow>
            <div
              style={{
                borderRadius: 8,
                padding: "8px 10px",
                background: "rgba(24, 59, 53, 0.9)",
                border: "1px solid rgba(114, 214, 189, 0.35)",
                color: tint,
                fontSize: 12,
                fontWeight: 700,
              }}
            >
              ★ Nueva versión disponible · v{updates.latest}
            </div>
          </PanelSectionRow>
        )}
        {!device && (
          <PanelSectionRow>
            <ButtonItem layout="below" onClick={refresh} disabled={busy}>
              Actualizar mandos
            </ButtonItem>
          </PanelSectionRow>
        )}
        {!device && (
          <PanelSectionRow>
            <ButtonItem layout="below" onClick={() => run(() => call("diagnostics"))} disabled={busy}>
              Diagnóstico de detección
            </ButtonItem>
          </PanelSectionRow>
        )}
        {!device && message && hint(message)}
      </PanelSection>

      <PanelSection title="Audio del mando">
        <PanelSectionRow>
          <div
            style={{
              padding: "10px 12px",
              background: activeHere
                ? "linear-gradient(135deg, #163832 0%, #1b463d 100%)"
                : "rgba(37, 50, 62, 0.85)",
              border: activeHere ? "1px solid rgba(114, 214, 189, 0.32)" : "1px solid rgba(255,255,255,0.08)",
              borderRadius: 10,
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              gap: 10,
            }}
          >
            <div>
              <div style={{ color: activeHere ? tint : "#dce6ef", fontWeight: 700, fontSize: 13 }}>
                {activeHere
                  ? data.audio_route === "headphones"
                    ? "🎧 Audífonos activos"
                    : "🔊 Parlante activo"
                  : audioLabel}
              </div>
              <div style={{ fontSize: 11, marginTop: 3, color: "#b6c7d4" }}>
                {policyHere && data.auto_jack ? jackLabel : "Audio por Bluetooth"}
              </div>
            </div>
            {activeHere && (
              <div style={{ fontSize: 18, fontWeight: 700, color: tint, flexShrink: 0 }}>
                {toPercent(data.audio_volume)}%
              </div>
            )}
          </div>
        </PanelSectionRow>
        <PanelSectionRow>
          <ToggleField
            label="Audífonos automáticos"
            checked={!!data.auto_jack}
            onChange={(v) => configure({ device: selected, auto_jack: v })}
            disabled={busy || !speaker || !device?.writable || !policyHere}
          />
        </PanelSectionRow>
        <PanelSectionRow>
          <ToggleField
            label="Silenciar Steam Deck con audífonos"
            checked={!!data.mute_deck_on_headphones}
            onChange={(v) => configure({ device: selected, mute_deck_on_headphones: v })}
            disabled={busy || !speaker || !device?.writable || !policyHere}
          />
        </PanelSectionRow>
        {!bridge.active && (
          <PanelSectionRow>
            <ToggleField
              label="Parlante del mando"
              checked={!!data.speaker_on}
              onChange={(v) => configure({ device: selected, speaker_on: v })}
              disabled={busy || !speaker || !device?.writable || !policyHere}
            />
          </PanelSectionRow>
        )}
        <PanelSectionRow>
          <SliderField
            label={"Volumen audífonos (%)" + (activeHere && data.audio_route === "headphones" ? " · activo" : "")}
            description="Atajo en mando: Touchpad + Arriba/Abajo (±5%)"
            value={headphoneVolume}
            min={0}
            max={100}
            step={1}
            showValue={true}
            onChange={(v) => changeVolume("headphones", v)}
            disabled={busy || !speaker}
          />
        </PanelSectionRow>
        {headphoneVolume > 75 && hint("Volumen alto: reduce antes de conectar los audífonos.")}
        <PanelSectionRow>
          <SliderField
            label={"Volumen parlante (%)" + (activeHere && data.audio_route === "speaker" ? " · activo" : "")}
            value={speakerVolume}
            min={0}
            max={100}
            step={1}
            showValue={true}
            onChange={(v) => changeVolume("speaker", v)}
            disabled={busy || !speaker}
          />
        </PanelSectionRow>
        {speakerVolume === 85 && hint("85% · máximo recomendado para el parlante.")}
        {speakerVolume > 85 && (
          <PanelSectionRow>
            <div style={{ fontSize: 12, color: "#f4bd69", padding: 8, background: "#3e3023", borderRadius: 5 }}>
              ⚠️ Por encima del 85%: reduce si notas distorsión o calentamiento.
            </div>
          </PanelSectionRow>
        )}
        {data.jack_error && hint(data.jack_error)}
        {data.settings_error && hint(data.settings_error)}
        {!data.audio_tools && hint("Captura de audio no disponible.")}
        {(data.message?.startsWith("Error") || (device && message)) &&
          hint((data.message?.startsWith("Error") ? data.message : "") + (device && message ? " · " + message : ""))}
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={() => setAdvanced((x) => !x)}>
            {(advanced ? "▾ " : "▸ ") + "Opciones de audio"}
          </ButtonItem>
        </PanelSectionRow>
        {advanced && (
          <>
            {hint(
              bridge.active
                ? "El Bridge captura solo su salida virtual; el jack tiene prioridad."
                : "El audio se duplica desde SteamOS. El parlante solo se activa si lo habilitas; los audífonos tienen prioridad."
            )}
            {hint("Nota: si el audio se corta al vibrar (disparos), desactiva Vibración del juego en Steam mientras usas audífonos en el mando.")}
            {hint("Fuente: " + (source === "@DEFAULT_MONITOR@" ? "Salida predeterminada" : source))}
            <PanelSectionRow>
              <ButtonItem layout="below" onClick={refreshSources} disabled={busy || data.active}>
                Detectar salidas de audio
              </ButtonItem>
            </PanelSectionRow>
            <PanelSectionRow>
              <ButtonItem
                layout="below"
                onClick={() => chooseSource("@DEFAULT_MONITOR@")}
                disabled={busy || data.active}
              >
                {(source === "@DEFAULT_MONITOR@" ? "✓ " : "") + "Salida predeterminada"}
              </ButtonItem>
            </PanelSectionRow>
            {sources.map((s) => (
              <PanelSectionRow key={s}>
                <ButtonItem layout="below" onClick={() => chooseSource(s)} disabled={busy || data.active}>
                  {(s === source ? "✓ " : "") + s.replace(/\.monitor$/, "")}
                </ButtonItem>
              </PanelSectionRow>
            ))}
            <PanelSectionRow>
              <ToggleField
                label="Compatibilidad antigua"
                checked={compat}
                onChange={(v) => {
                  setCompat(v);
                  configure({ compatibility: v });
                }}
                disabled={busy || data.active}
              />
            </PanelSectionRow>
            <PanelSectionRow>
              <ButtonItem
                layout="below"
                onClick={() => testTone("speaker")}
                disabled={!enabled || !speaker || data.active}
              >
                Probar tono en parlante
              </ButtonItem>
            </PanelSectionRow>
            <PanelSectionRow>
              <ButtonItem
                layout="below"
                onClick={() => testTone("headphones")}
                disabled={!enabled || !speaker || data.active}
              >
                Probar tono en audífonos
              </ButtonItem>
            </PanelSectionRow>
            <PanelSectionRow>
              <ButtonItem
                layout="below"
                onClick={() => run(() => call("stop_audio"))}
                disabled={busy || bridge.active || (!data.active && !data.auto_jack && !data.speaker_on)}
              >
                Detener todo el audio
              </ButtonItem>
            </PanelSectionRow>
            <PanelSectionRow>
              <ButtonItem layout="below" onClick={refresh} disabled={busy}>
                Actualizar mandos
              </ButtonItem>
            </PanelSectionRow>
            <PanelSectionRow>
              <ButtonItem layout="below" onClick={() => run(() => call("diagnostics"))} disabled={busy}>
                Diagnóstico de detección
              </ButtonItem>
            </PanelSectionRow>
          </>
        )}
      </PanelSection>

      <PanelSection title="Modo de conexión">
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={() => setBridgeOpen((x) => !x)}>
            {(bridgeOpen || bridgeRequested ? "▾ " : "▸ ") +
              (bridgeRequested ? "Nexus Bridge · experimental" : "Bluetooth normal")}
          </ButtonItem>
        </PanelSectionRow>
        {(bridgeOpen || bridgeRequested) && (
          <>
            <PanelSectionRow>
              <ButtonItem
                layout="below"
                onClick={() => run(() => call("configure_bridge", "native"))}
                disabled={busy || !bridgeRequested}
              >
                {(!bridgeRequested ? "✓ " : "") + "Bluetooth normal"}
              </ButtonItem>
            </PanelSectionRow>
            <PanelSectionRow>
              <ButtonItem
                layout="below"
                onClick={() => run(() => call("configure_bridge", "bridge"))}
                disabled={busy || bridgeRequested}
              >
                {(bridgeRequested ? "✓ " : "") + "Nexus Bridge · experimental"}
              </ButtonItem>
            </PanelSectionRow>
            {bridgeRequested && (
              <>
                <PanelSectionRow>
                  <div
                    style={{
                      padding: 9,
                      borderRadius: 6,
                      background: bridge.active ? "#183b35" : "#3b3328",
                      color: bridge.active ? tint : "#efc489",
                    }}
                  >
                    {bridge.message || "Esperando mando…"}
                  </div>
                </PanelSectionRow>
                {!bridge.descriptor &&
                  hint("Primera vez: conecta el DS4 V2 por USB con cable de datos y guarda el descriptor.")}
                {!bridge.descriptor && (
                  <PanelSectionRow>
                    <ButtonItem
                      layout="below"
                      onClick={() => run(() => call("capture_bridge_descriptor"))}
                      disabled={busy}
                    >
                      Guardar descriptor USB
                    </ButtonItem>
                  </PanelSectionRow>
                )}
                {bridge.descriptor && hint("Descriptor guardado. Se reconecta automáticamente por Bluetooth.")}
                {bridge.active &&
                  hint("Audio: selecciona Nexus_Deck_Bridge en el mezclador o juego compatible. No es una tarjeta USB real.")}
                {hint("Prueba experimental: pueden aparecer dos mandos. Si hay problemas, vuelve a Bluetooth normal.")}
              </>
            )}
          </>
        )}
      </PanelSection>

      <PanelSection title="Iluminación">
        {bridge.active &&
          hint("El Bridge reenvía las luces y vibración del juego; los controles manuales están deshabilitados.")}
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={() => setLedOpen((x) => !x)}>
            {(ledOpen ? "▾ " : "▸ ") + "LED · " + modes[mode]}
          </ButtonItem>
        </PanelSectionRow>
        {ledOpen && (
          <>
            {hint("Modo actual: " + modes[mode])}
            <PanelSectionRow>
              <ButtonItem layout="below" onClick={() => apply("auto")} disabled={!enabled}>
                {(mode === "auto" ? "✓ " : "") + "Control del juego"}
              </ButtonItem>
            </PanelSectionRow>
            <PanelSectionRow>
              <ButtonItem layout="below" onClick={() => apply("manual")} disabled={!enabled}>
                {(mode === "manual" ? "✓ " : "") + "Personalizado"}
              </ButtonItem>
            </PanelSectionRow>
            <PanelSectionRow>
              <ButtonItem layout="below" onClick={() => apply("battery")} disabled={!enabled}>
                {(mode === "battery" ? "✓ " : "") + "Según batería"}
              </ButtonItem>
            </PanelSectionRow>
            {mode === "auto"
              ? hint("No enviamos colores propios. El juego o Steam Input decide el color si es compatible.")
              : mode === "battery"
              ? hint("Verde >50%; amarillo 21–50%; rojo ≤20%. Se actualiza al cambiar de nivel (en pausa durante audio).")
              : null}
            {mode !== "auto" && (
              <PanelSectionRow>
                <SliderField
                  label="Brillo LED (%)"
                  value={brightness}
                  min={0}
                  max={100}
                  step={5}
                  showValue={true}
                  onChange={setBrightness}
                  disabled={!enabled}
                />
              </PanelSectionRow>
            )}
            {mode === "manual" && (
              <PanelSectionRow>
                <div style={{ background: swatch, borderRadius: 6, height: 30, border: "1px solid #8b9aa8" }} />
              </PanelSectionRow>
            )}
            {mode === "manual" && (
              <PanelSectionRow>
                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 6 }}>
                  {LED_PRESETS.map(([name, c]) => {
                    const active = rgb[0] === c[0] && rgb[1] === c[1] && rgb[2] === c[2];
                    const cssColor = `rgb(${c.join(",")})`;
                    return (
                      <button
                        key={name}
                        disabled={!enabled}
                        onClick={() => {
                          setRGB(c);
                          apply("manual", c);
                        }}
                        style={{
                          padding: "7px 4px",
                          fontSize: 11,
                          fontWeight: active ? 700 : 500,
                          color: active ? tint : "white",
                          background: active ? "rgba(114, 214, 189, 0.14)" : "#23313d",
                          border: active ? `1px solid ${tint}` : "1px solid #3c4f5f",
                          borderRadius: 7,
                          display: "flex",
                          alignItems: "center",
                          justifyContent: "center",
                          gap: 5,
                        }}
                      >
                        <span
                          style={{
                            width: 10,
                            height: 10,
                            borderRadius: "50%",
                            background: cssColor,
                            boxShadow: c[0] || c[1] || c[2] ? `0 0 6px ${cssColor}` : "none",
                            border: "1px solid rgba(255,255,255,0.45)",
                            flexShrink: 0,
                          }}
                        />
                        {name}
                      </button>
                    );
                  })}
                </div>
              </PanelSectionRow>
            )}
            {mode === "manual" &&
              ["Rojo", "Verde", "Azul"].map((label, i) => (
                <PanelSectionRow key={label}>
                  <SliderField
                    label={label}
                    value={rgb[i]}
                    min={0}
                    max={255}
                    step={1}
                    showValue={true}
                    onChange={(v) =>
                      setRGB((prev) => prev.map((c, j) => (j === i ? Math.round(v) : c)) as [number, number, number])
                    }
                    disabled={!enabled}
                  />
                </PanelSectionRow>
              ))}
            {mode !== "auto" && (
              <PanelSectionRow>
                <ButtonItem layout="below" onClick={() => apply(mode)} disabled={!enabled}>
                  Aplicar iluminación
                </ButtonItem>
              </PanelSectionRow>
            )}
            {mode === "manual" && (
              <PanelSectionRow>
                <ButtonItem
                  layout="below"
                  onClick={() => {
                    setRGB([0, 0, 0]);
                    apply("manual", [0, 0, 0]);
                  }}
                  disabled={!enabled}
                >
                  Apagar luz
                </ButtonItem>
              </PanelSectionRow>
            )}
          </>
        )}
      </PanelSection>

      <PanelSection title="Efectos">
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={() => setEffectsOpen((x) => !x)}>
            {(effectsOpen ? "▾ " : "▸ ") + "Vibración y gatillos"}
          </ButtonItem>
        </PanelSectionRow>
        {effectsOpen && (
          <>
            <PanelSectionRow>
              <SliderField
                label="Intensidad"
                value={strength}
                min={0}
                max={100}
                step={1}
                showValue={true}
                onChange={setStrength}
                disabled={busy || data.active}
              />
            </PanelSectionRow>
            <PanelSectionRow>
              <ButtonItem layout="below" onClick={() => effect("rumble")} disabled={!enabled || data.active}>
                Probar vibración · 1 segundo
              </ButtonItem>
            </PanelSectionRow>
            <PanelSectionRow>
              <ButtonItem
                layout="below"
                onClick={() => effect("trigger")}
                disabled={!enabled || !sense || data.active}
              >
                Probar resistencia DualSense · 3 segundos
              </ButtonItem>
            </PanelSectionRow>
            <PanelSectionRow>
              <ButtonItem
                layout="below"
                onClick={() => effect("trigger", 0)}
                disabled={!enabled || !sense || data.active}
              >
                Liberar gatillos
              </ButtonItem>
            </PanelSectionRow>
          </>
        )}
      </PanelSection>

      <PanelSection title="Acerca de">
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={() => setAboutOpen((x) => !x)}>
            {((aboutOpen || updates.state === "available") ? "▾ " : "▸ ") +
              `Actualizaciones y apoyo · v${updates.current}`}
          </ButtonItem>
        </PanelSectionRow>
        {(aboutOpen || updates.state === "available") && (
          <>
            <PanelSectionRow>
              <div
                style={{
                  color: updates.state === "available" ? tint : "#c4d4df",
                  fontSize: 12,
                  fontWeight: updates.state === "available" ? 700 : 400,
                }}
              >
                {updates.message}
              </div>
            </PanelSectionRow>
            <PanelSectionRow>
              <ButtonItem
                layout="below"
                onClick={() => updateAction(() => call("check_updates"))}
                disabled={updateBusy || updates.state === "checking" || !updates.repository}
              >
                {updateBusy || updates.state === "checking" ? "Buscando…" : "Buscar actualización"}
              </ButtonItem>
            </PanelSectionRow>
            {updates.state === "available" && (
              <PanelSectionRow>
                <ButtonItem layout="below" onClick={openRelease} disabled={updateBusy}>
                  Ver nueva versión en GitHub
                </ButtonItem>
              </PanelSectionRow>
            )}
            {updates.state === "available" && updates.release_url && (
              <PanelSectionRow>
                <a
                  href={updates.release_url}
                  target="_blank"
                  rel="noreferrer"
                  style={{ fontSize: 11, color: "#aacadb", overflowWrap: "anywhere" }}
                >
                  {updates.release_url}
                </a>
              </PanelSectionRow>
            )}
            {updates.repository && hint("GitHub: " + updates.repository)}
            {!updates.locked && (
              <PanelSectionRow>
                <ButtonItem layout="below" onClick={() => setRepoOpen((x) => !x)} disabled={updateBusy}>
                  {repoOpen || !updates.repository ? "▾ Repositorio GitHub" : "▸ Cambiar repositorio"}
                </ButtonItem>
              </PanelSectionRow>
            )}
            {!updates.locked && (repoOpen || !updates.repository) && (
              <>
                <PanelSectionRow>
                  <TextField
                    label="Propietario/repositorio"
                    value={repoText}
                    onChange={(e: any) => setRepoText(typeof e === "string" ? e : e?.target?.value || "")}
                  />
                </PanelSectionRow>
                <PanelSectionRow>
                  <ButtonItem
                    layout="below"
                    onClick={() => updateAction(() => call("configure_updates", repoText), true)}
                    disabled={updateBusy || !repoText.trim()}
                  >
                    Guardar repositorio
                  </ButtonItem>
                </PanelSectionRow>
              </>
            )}
            {updateMessage && updateMessage !== updates.message && hint(updateMessage)}
            <PanelSectionRow>
              <ButtonItem
                layout="below"
                onClick={() => {
                  const url = "https://ko-fi.com/flairman91";
                  try {
                    const w = window as any;
                    if (w.SteamClient?.System?.OpenInYourBrowser) {
                      w.SteamClient.System.OpenInYourBrowser(url);
                    } else {
                      window.open?.(url, "_blank", "noopener,noreferrer");
                    }
                  } catch (_) {}
                }}
              >
                ☕ Apoyar en Ko-fi
              </ButtonItem>
            </PanelSectionRow>
          </>
        )}
      </PanelSection>
    </div>
  );
}

export default definePlugin(() => ({
  name: "Nexus Deck",
  titleView: <span style={titleStyle}>Nexus Deck</span>,
  content: <Content />,
  icon: (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
      <rect x="2" y="6" width="20" height="12" rx="5" />
      <path d="M6 12h4M8 10v4" />
      <circle cx="15.5" cy="11" r="1" fill="currentColor" stroke="none" />
      <circle cx="17.5" cy="13" r="1" fill="currentColor" stroke="none" />
      <path d="M9.5 3.5a3.5 3.5 0 0 1 5 0" />
    </svg>
  ),
  onDismount() {},
}));
