#!/usr/bin/env bash
# Penjaga konsistensi dokumen.
#
# 1. facts.tex harus cocok dengan nilai di firmware/esp32_feeder/config.h
# 2. angka kalibrasi lama (5.00 / 25.00 / 5/25) tidak boleh muncul lagi
# 3. setiap \figureasset{...} dan \figuretikz{...} (juga \mmdfig/\tikzfig) harus punya berkas hasil render
# 4. setiap sumber .mmd harus punya header "%% title:"
set -uo pipefail

cd "$(dirname "$0")/.."
ROOT="$(cd ../.. && pwd)"
CONFIG_H="$ROOT/firmware/esp32_feeder/config.h"
FACTS="preamble/facts.tex"

errors=0
err() { printf '  GAGAL  %s\n' "$*" >&2; errors=$((errors + 1)); }
ok()  { printf '  ok     %s\n' "$*"; }

echo "1. facts.tex vs config.h"
if [ ! -f "$CONFIG_H" ]; then
  err "config.h tidak ditemukan: $CONFIG_H"
else
  define_val() {
    grep -E "^#define[[:space:]]+$1[[:space:]]" "$CONFIG_H" | head -1 \
      | sed -E "s/^#define[[:space:]]+$1[[:space:]]+//" \
      | sed -E 's/[[:space:]]*(\/\/|$).*//' \
      | sed -E 's/^"(.*)"$/\1/' \
      | sed -E 's/[uUlLfF]+$//'
  }
  macro_val() {
    sed -nE "s/^[[:space:]]*\\\\newcommand\{\\\\$1\}\{([^}]*)\}.*/\1/p" "$FACTS" | head -1
  }

  # pasangan: MACRO_CONFIG MACRO_TEX
  PAIRS="
    HOPPER_FULL_CM:HopperFull
    HOPPER_EMPTY_CM:HopperEmpty
    PIN_STEPPER_IN1:PinStepperA
    PIN_STEPPER_IN2:PinStepperB
    PIN_STEPPER_IN3:PinStepperC
    PIN_STEPPER_IN4:PinStepperD
    PIN_TRIG:PinTrig
    PIN_ECHO:PinEcho
    PIN_SDA:PinSda
    PIN_SCL:PinScl
    PIN_PH_ADC:PinPh
    PIN_TDS_ADC:PinTds
    PIN_WATER_TEMP:PinTemp
    PH_INTERVAL_MS:PhIntervalMs
    PH_CAL_PH_A:PhCalPhA
    PH_CAL_MV_A:PhCalMvA
    PH_CAL_PH_B:PhCalPhB
    PH_CAL_MV_B:PhCalMvB
    PH_CAL_PH_C:PhCalPhC
    PH_CAL_MV_C:PhCalMvC
    TDS_INTERVAL_MS:TdsIntervalMs
    TDS_SAMPLES:TdsSamples
    TDS_ADC_MIN_MV:TdsAdcMinMv
    TDS_ADC_MAX_MV:TdsAdcMaxMv
    TDS_CAL_RAW_A:TdsCalRawA
    TDS_CAL_PPM_A:TdsCalPpmA
    TDS_CAL_RAW_B:TdsCalRawB
    TDS_CAL_PPM_B:TdsCalPpmB
    TDS_VALID_MIN_PPM:TdsValidMin
    TDS_VALID_MAX_PPM:TdsValidMax
    STEPPER_STEPS_PER_REV:StepperStepsPerRev
    STEPPER_OPEN_STEPS:StepperOpenSteps
    STEPPER_OPEN_DEG:StepperOpenDeg
    STEPPER_STEP_MS:StepperStepMs
    STEPPER_SETTLE_MS:StepperSettleMs
    PORTION_OPEN_MS:PortionOpenMs
    PORTION_GAP_MS:GapMs
    TELEMETRY_INTERVAL_MS:TelemetryMs
    SENSOR_INTERVAL_MS:SensorMs
    DISPLAY_INTERVAL_MS:DisplayMs
    DISPLAY_PAGE_MS:PageMs
    MQTT_RETRY_MS:RetryMs
    LOOP_WDT_TIMEOUT_MS:LoopWdtTimeoutMs
    MQTT_SOCKET_TIMEOUT_SEC:MqttSocketTimeoutS
    MQTT_TLS_HANDSHAKE_TIMEOUT_SEC:MqttTlsHandshakeS
    MAX_SCHEDULES:MaxSchedules
    SCHEDULE_WINDOW_SEC:WindowS
    MQTT_BUFFER_SIZE:MqttBuffer
    COMMAND_QUEUE_SIZE:CmdQueue
    FW_VERSION:FwVersion
    TOPIC_PREFIX:TopicPrefix
    NVS_NAMESPACE:NvsNamespace
  "

  for pair in $PAIRS; do
    cfg="${pair%%:*}"
    tex="${pair##*:}"
    a="$(define_val "$cfg")"
    b="$(macro_val "$tex")"
    if [ -z "$a" ] || [ -z "$b" ]; then
      err "$cfg / \\$tex tidak terbaca ($a vs $b)"
    elif [ "$a" = "$b" ]; then
      ok "$cfg = $a"
    elif [[ "$a" =~ ^-?[0-9]+([.][0-9]+)?$ && "$b" =~ ^-?[0-9]+([.][0-9]+)?$ ]] \
      && awk -v x="$a" -v y="$b" 'BEGIN { exit !(x + 0 == y + 0) }'; then
      ok "$cfg = $a (numerik sama dengan \\$tex = $b)"
    else
      err "$cfg=$a di config.h tetapi \\$tex=$b di facts.tex"
    fi
  done
fi

echo "2. angka kalibrasi lama"
# Batas kata ketat supaya koordinat TikZ (15.00) dan lebar kolom (5.0cm) tidak ikut tertangkap.
LEGACY="$(grep -rnE '(^|[^0-9.])25\.00([^0-9]|$)|(^|[^0-9.])5\.00([^0-9]|$)|(^|[^0-9])5/25([^0-9]|$)' \
  --include='*.tex' --include='*.mmd' . 2>/dev/null \
  | grep -vE 'p\{[0-9.]+cm|cm}$|\([-0-9.]+, *[-0-9.]+\)' || true)"
if [ -n "$LEGACY" ]; then
  printf '%s\n' "$LEGACY" | sed 's/^/         /' >&2
  err "masih ada 5.00/25.00/5-25 di sumber dokumen (harus 3.0/17.0)"
else
  ok "tidak ada sisa 5.00 / 25.00 / 5-25"
fi

echo "3. rujukan gambar"
mmd_refs="$(grep -rhoE '\\mmdfig\{[^}]+\}|\\figureasset(\[[^]]*\])?\{[^}]+\}' chapters 2>/dev/null | sed -E 's/.*\{([^}]+)\}$/\1/' | sort -u)"
tikz_refs="$(grep -rhoE '\\tikzfig\{[^}]+\}|\\figuretikz(\[[^]]*\])?\{[^}]+\}' chapters 2>/dev/null | sed -E 's/.*\{([^}]+)\}$/\1/' | sort -u)"
[ -n "$mmd_refs" ] || err "tidak ada rujukan diagram Mermaid (figureasset/mmdfig) ditemukan di chapters"
[ -n "$tikz_refs" ] || err "tidak ada rujukan diagram TikZ (figuretikz/tikzfig) ditemukan di chapters"
for ref in $mmd_refs; do
  if [ -f "assets/diagrams/pdf/$ref.pdf" ]; then
    ok "mmd $ref"
  else
    err "assets/diagrams/pdf/$ref.pdf belum ada"
  fi
done
for ref in $tikz_refs; do
  if [ -f "assets/tikz/pdf/$ref.pdf" ]; then
    ok "tikz $ref"
  else
    err "assets/tikz/pdf/$ref.pdf belum ada"
  fi
done

echo "4. header sumber mermaid"
for src in assets/diagrams/src/*.mmd; do
  [ -e "$src" ] || continue
  if head -1 "$src" | grep -q '^%% title:'; then
    ok "$(basename "$src")"
  else
    err "$(basename "$src") tidak diawali '%% title:'"
  fi
done

echo
if [ "$errors" -gt 0 ]; then
  printf '%d masalah ditemukan.\n' "$errors" >&2
  exit 1
fi
echo "Semua pemeriksaan lolos."
