/* SPDX-License-Identifier: GPL-3.0-or-later */

export interface LedSettings {
  mode: "auto" | "manual" | "battery";
  rgb: [number, number, number];
  brightness: number;
}

export interface ControllerDevice {
  id: string;
  key: string;
  name: string;
  transport: "Bluetooth" | "USB";
  pid: number;
  writable: boolean;
  speaker: boolean;
  battery: number | null;
  charging: string;
  led?: LedSettings;
}

export interface BridgeStatus {
  mode: "native" | "bridge";
  active: boolean;
  descriptor: boolean;
  message: string;
  sink: string | null;
}

export interface UpdateStatus {
  current: string;
  state: string;
  latest?: string | null;
  release_url?: string | null;
  repository: string;
  locked?: boolean;
  message: string;
}

export interface StatusResponse {
  devices: ControllerDevice[];
  active: boolean;
  message: string;
  audio_tools?: boolean;
  audio_device?: string | null;
  audio_volume: number;
  audio_route?: "speaker" | "headphones" | string;
  route_volumes?: { speaker: number; headphones: number };
  auto_jack?: boolean;
  mute_deck_on_headphones?: boolean;
  speaker_on?: boolean;
  jack_connected?: boolean | null;
  jack_error?: string;
  policy_device?: string | null;
  policy_source?: string;
  policy_compat?: boolean;
  settings_error?: string;
  updates?: UpdateStatus;
  bridge?: BridgeStatus;
}

export interface ActionResult {
  ok: boolean;
  message?: string;
  repository?: string;
}

export interface SourcesResult {
  sources: string[];
  message?: string;
}
