#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BRIDGE_PY="${SCRIPT_DIR}/gpredict_doppler_bridge.py"
DETECT_PY="${SCRIPT_DIR}/detect_radio.py"
SAT_YAML="${SCRIPT_DIR}/9ns2s2_sat.yml"

FLOWGRAPH_SOAPY_RX="${SCRIPT_DIR}/gmsk4800_gr_satellites_any_radio.py"
FLOWGRAPH_SOAPY_TXRX="${SCRIPT_DIR}/gmsk4800_gr_satellites_any_radio_txrx.py"
FLOWGRAPH_PLUTO="${SCRIPT_DIR}/gmsk4800_gr_satellites_pluto.py"

FORCE_PLUTO=0
FORCE_DRIVER=""
FORCE_RESAMP=""
FORCE_URI="ip:192.168.2.1"
RX_ONLY=0
USE_KISS=0
DETECT_ONLY=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --pluto)
      FORCE_PLUTO=1
      shift
      ;;
    --driver)
      FORCE_DRIVER="${2:-}"
      shift 2
      ;;
    --resamp)
      FORCE_RESAMP="${2:-}"
      shift 2
      ;;
    --uri)
      FORCE_URI="${2:-}"
      shift 2
      ;;
    --rx-only)
      RX_ONLY=1
      shift
      ;;
    --kiss)
      USE_KISS=1
      shift
      ;;
    --detect-only)
      DETECT_ONLY=1
      shift
      ;;
    -h|--help)
      echo "Usage: $(basename "$0") [options]"
      echo "  (default)        Auto-detect connected SDR (Pluto+, RTL-SDR, HackRF, LimeSDR, USRP, BladeRF, Airspy, SDRplay)"
      echo "  --pluto          Force Pluto+ flowgraph (default URI ip:192.168.2.1)"
      echo "  --uri <uri>      Override Pluto+ URI when using --pluto"
      echo "  --driver <name>  Force SoapySDR driver (rtlsdr, hackrf, lime, uhd, bladerf, airspy, etc.)"
      echo "  --resamp <n>     Override resample factor (samp_rate = 48000 * n)"
      echo "  --rx-only        Disable TX chain even on TX-capable SDRs"
      echo "  --kiss           Enable KISS TCP output on gr_satellites"
      echo "  --detect-only    Print detected SDR and exit without starting flowgraphs"
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      exit 1
      ;;
  esac
done

BRIDGE_PID=""
GRSAT_PID=""

cleanup() {
  if [[ -n "${GRSAT_PID}" ]] && kill -0 "${GRSAT_PID}" 2>/dev/null; then
    kill "${GRSAT_PID}" 2>/dev/null || true
    wait "${GRSAT_PID}" 2>/dev/null || true
  fi
  if [[ -n "${BRIDGE_PID}" ]] && kill -0 "${BRIDGE_PID}" 2>/dev/null; then
    kill "${BRIDGE_PID}" 2>/dev/null || true
    wait "${BRIDGE_PID}" 2>/dev/null || true
  fi
}

trap cleanup EXIT INT TERM

echo "================================================================"
echo "  Worldwide 9NS2S2 Ground Station Launcher (Auto-Detect SDR)"
echo "================================================================"

DETECTED_MODE="none"
DETECTED_DRIVER=""
DETECTED_URI=""
DETECTED_DEV_ARGS=""
DETECTED_RESAMP=20
DETECTED_TX=0
DETECTED_LABEL="Manual override"

if [[ "${FORCE_PLUTO}" -eq 1 ]]; then
  DETECTED_MODE="pluto"
  DETECTED_DRIVER="pluto"
  DETECTED_URI="${FORCE_URI}"
  DETECTED_RESAMP="${FORCE_RESAMP:-20}"
  DETECTED_TX=1
  DETECTED_LABEL="Pluto+ / PlutoSDR (${DETECTED_URI})"
elif [[ -n "${FORCE_DRIVER}" ]]; then
  DETECTED_DRIVER="${FORCE_DRIVER}"
  case "${FORCE_DRIVER}" in
    uhd|bladerf|lime|hackrf|plutosdr|xtrxsoapy|sidekiq)
      DETECTED_TX=1
      DETECTED_MODE="soapy_txrx"
      ;;
    *)
      DETECTED_TX=0
      DETECTED_MODE="soapy_rx"
      ;;
  esac
  if [[ -n "${FORCE_RESAMP}" ]]; then
    DETECTED_RESAMP="${FORCE_RESAMP}"
  else
    case "${FORCE_DRIVER}" in
      hackrf) DETECTED_RESAMP=40 ;;
      lime|airspy) DETECTED_RESAMP=50 ;;
      airspyhf) DETECTED_RESAMP=16 ;;
      sdrplay) DETECTED_RESAMP=42 ;;
      *) DETECTED_RESAMP=20 ;;
    esac
  fi
  DETECTED_LABEL="Manual SoapySDR (driver=${FORCE_DRIVER})"
else
  DETECT_OUT="$(python3 "${DETECT_PY}" --shell 2>/dev/null || true)"
  if [[ -n "${DETECT_OUT}" ]]; then
    eval "${DETECT_OUT}"
  fi
fi

if [[ "${RX_ONLY}" -eq 1 && "${DETECTED_MODE}" == "soapy_txrx" ]]; then
  DETECTED_MODE="soapy_rx"
  DETECTED_TX=0
fi

if [[ "${DETECT_ONLY}" -eq 1 ]]; then
  echo "[DETECT] mode=${DETECTED_MODE} | label=${DETECTED_LABEL} | resamp=${DETECTED_RESAMP} ($((48000 * DETECTED_RESAMP)) S/s) | tx=${DETECTED_TX}"
  [[ "${DETECTED_MODE}" != "none" ]]
  exit $?
fi

# Clean up any stale or Ctrl+Z-suspended background instances holding ports 4532 / 7355
pkill -9 -f "${BRIDGE_PY}" 2>/dev/null || true
pkill -9 -f "gr_satellites.*9ns2s2_sat.yml" 2>/dev/null || true
sleep 0.2

if command -v gpredict >/dev/null 2>&1; then
  if ! pgrep -x gpredict >/dev/null 2>&1; then
    echo "[GS] Launching Gpredict tracking GUI..."
    nohup gpredict >/dev/null 2>&1 &
  else
    echo "[OK] Gpredict is already running."
  fi
else
  echo "[INFO] Gpredict not installed. Install with: sudo apt install -y gpredict"
fi

if [[ "${DETECTED_MODE}" == "none" ]]; then
  echo ""
  echo "[ERROR] No RF SDR detected on USB or network (192.168.2.1)."
  echo "        Supported auto-detected radios:"
  echo "          - TX+RX: Pluto+, HackRF One, LimeSDR, USRP (UHD), BladeRF"
  echo "          - RX-only: RTL-SDR, Airspy, AirspyHF, SDRplay, MiriSDR"
  echo ""
  echo "        Plug in your radio and run ./start_worldwide_gs.sh again,"
  echo "        or force a driver manually (e.g. ./start_worldwide_gs.sh --pluto)."
  exit 1
fi

echo "[DETECTED] ${DETECTED_LABEL}"
echo "[CONFIG]   Rate: $((48000 * DETECTED_RESAMP)) S/s (resamp=${DETECTED_RESAMP}) | Mode: ${DETECTED_MODE}"

python3 "${BRIDGE_PY}" &
BRIDGE_PID=$!
sleep 0.3

if command -v gr_satellites >/dev/null 2>&1; then
  GRSAT_ARGS=(
    "${SAT_YAML}"
    --udp
    --udp_port 7355
    --iq
    --samp_rate 48000
    --hexdump
  )
  if [[ "${USE_KISS}" -eq 1 ]]; then
    GRSAT_ARGS+=(--kiss_out)
  fi
  echo "[GS] Starting gr_satellites decoder on UDP :7355..."
  gr_satellites "${GRSAT_ARGS[@]}" &
  GRSAT_PID=$!
  sleep 0.5
else
  echo "[WARN] gr_satellites not found in PATH; running GNU Radio flowgraph only."
fi

if [[ "${DETECTED_MODE}" == "pluto" ]]; then
  echo "[GS] Starting Pluto+ TX+RX Flowgraph (URI=${DETECTED_URI})..."
  python3 "${FLOWGRAPH_PLUTO}" --pluto-uri "${DETECTED_URI}"
elif [[ "${DETECTED_MODE}" == "soapy_txrx" ]]; then
  echo "[GS] Starting Universal TX+RX SoapySDR Flowgraph (driver=${DETECTED_DRIVER})..."
  python3 "${FLOWGRAPH_SOAPY_TXRX}" \
    --sdr-driver "${DETECTED_DRIVER}" \
    --sdr-dev-args "${DETECTED_DEV_ARGS}" \
    --resamp-factor "${DETECTED_RESAMP}"
else
  echo "[GS] Starting Universal RX-Only SoapySDR Flowgraph (driver=${DETECTED_DRIVER})..."
  python3 "${FLOWGRAPH_SOAPY_RX}" \
    --sdr-driver "${DETECTED_DRIVER}" \
    --sdr-dev-args "${DETECTED_DEV_ARGS}" \
    --resamp-factor "${DETECTED_RESAMP}"
fi
