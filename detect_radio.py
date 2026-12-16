#!/usr/bin/env python3
"""
Universal SDR / Radio Auto-Detector for GNU Radio + gr-satellites GS.

Probes:
  1. Analog Devices Pluto+ / ADALM-PLUTO via libiio (`iio_info -s` + TCP 30431)
  2. Any RF SDR supported by SoapySDR (`SoapySDRUtil --find`), ignoring audio/remote

Outputs --shell key=value assignments, --json, or human-readable summary.
Exits 0 if an RF SDR is detected, 1 if none found.
"""

import argparse
import glob
import json
import os
import re
import shlex
import socket
import subprocess
import sys

# Map SoapySDR driver -> (optimal resamp_factor at 48 kS/s baseband, tx_capable)
# Keep in sync with gmsk4800_gr_satellites_any_radio*.grc (baseband_rate = 48000).
SOAPY_DRIVER_MAP = {
    # TX + RX capable SDRs
    "uhd": (20, True),
    "bladerf": (20, True),
    "lime": (50, True),
    "hackrf": (40, True),
    "plutosdr": (20, True),
    "xtrxsoapy": (20, True),
    "sidekiq": (20, True),
    # RX-only SDRs
    "rtlsdr": (20, False),
    "airspy": (50, False),
    "airspyhf": (16, False),
    "sdrplay": (42, False),
    "miri": (20, False),
    "osmosdr": (20, False),
    "redpitaya": (20, False),
    "rfspace": (20, False),
}

IGNORED_SOAPY_DRIVERS = {"audio", "remote"}


def _tcp_open(host: str, port: int, timeout: float = 0.4) -> bool:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(timeout)
    try:
        sock.connect((host, port))
        return True
    except OSError:
        return False
    finally:
        try:
            sock.close()
        except OSError:
            pass


def parse_iio_info_output(text: str):
    """Return first Pluto / AD936x context dict if present in `iio_info -s` output."""
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        low = line.lower()
        if any(tok in low for tok in ("pluto", "ad936", "analog devices", "adalm")):
            m = re.search(r"\[([^\]]+)\]\s*$", line)
            uri = m.group(1).strip() if m else ""
            if uri and not uri.startswith("local:"):
                return {
                    "mode": "pluto",
                    "driver": "pluto",
                    "uri": uri,
                    "dev_args": "",
                    "resamp": 20,
                    "tx": True,
                    "label": f"Pluto+ / PlutoSDR ({uri})",
                }
    return None


def detect_pluto():
    """Detect Pluto+ / PlutoSDR via iio_info -s or IIOD port 30431."""
    try:
        res = subprocess.run(
            ["iio_info", "-s"],
            capture_output=True,
            text=True,
            timeout=2.0,
            check=False,
        )
        found = parse_iio_info_output((res.stdout or "") + "\n" + (res.stderr or ""))
        if found is not None:
            return found
    except (FileNotFoundError, subprocess.SubprocessError):
        pass

    for ip in ("192.168.2.1", "192.168.3.1"):
        if _tcp_open(ip, 30431, timeout=0.4):
            uri = f"ip:{ip}"
            return {
                "mode": "pluto",
                "driver": "pluto",
                "uri": uri,
                "dev_args": "",
                "resamp": 20,
                "tx": True,
                "label": f"Pluto+ / PlutoSDR ({uri})",
            }

    return None


def parse_soapy_find_output(text: str):
    """Parse `SoapySDRUtil --find` output into candidate RF SDR dicts."""
    devices = []
    current = None

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if line.startswith("Found device "):
            if current:
                devices.append(current)
            current = {}
            continue
        if current is not None and "=" in line:
            k, v = line.split("=", 1)
            current[k.strip().lower()] = v.strip()

    if current:
        devices.append(current)

    rf_devices = []
    for dev in devices:
        drv = dev.get("driver", "").lower()
        if not drv or drv in IGNORED_SOAPY_DRIVERS:
            continue

        resamp, tx_capable = SOAPY_DRIVER_MAP.get(drv, (20, False))
        label_parts = [p for p in (dev.get("label"), dev.get("product"), dev.get("device")) if p]
        desc = label_parts[0] if label_parts else drv.upper()
        rf_devices.append(
            {
                "mode": "soapy_txrx" if tx_capable else "soapy_rx",
                "driver": drv,
                "uri": "",
                "dev_args": "",
                "resamp": resamp,
                "tx": tx_capable,
                "label": f"{desc} (driver={drv})",
            }
        )

    # Prefer TX+RX SDRs first if multiple RF SDRs are connected
    rf_devices.sort(key=lambda d: (0 if d["tx"] else 1))
    return rf_devices


def detect_soapy():
    """Detect any RF SDR supported by SoapySDR."""
    try:
        res = subprocess.run(
            ["SoapySDRUtil", "--find"],
            capture_output=True,
            text=True,
            timeout=4.0,
            check=False,
        )
        rf = parse_soapy_find_output((res.stdout or "") + "\n" + (res.stderr or ""))
        if rf:
            return rf[0]
    except (FileNotFoundError, subprocess.SubprocessError):
        pass
    return None


def detect_transceiver():
    """Detect a traditional transceiver (Icom IC-9100/9700, Yaesu, Kenwood) via USB Audio CODEC / CAT serial."""
    audio_label = ""
    try:
        res = subprocess.run(
            ["arecord", "-l"],
            capture_output=True,
            text=True,
            timeout=2.0,
            check=False,
        )
        for line in (res.stdout or "").splitlines():
            low = line.lower()
            if any(tok in low for tok in ("usb audio codec", "pcm290", "burr-brown", "icom", "yaesu", "kenwood")):
                audio_label = line.strip()
                break
    except (FileNotFoundError, subprocess.SubprocessError):
        pass

    serial_ports = sorted(glob.glob("/dev/ttyUSB*"))
    icom_serial = []
    for port in serial_ports:
        dev_name = os.path.basename(port)
        uevent_path = f"/sys/class/tty/{dev_name}/device/uevent"
        driver_link = f"/sys/class/tty/{dev_name}/device/driver"
        drv_name = ""
        try:
            if os.path.islink(driver_link):
                drv_name = os.path.basename(os.readlink(driver_link)).lower()
            elif os.path.exists(uevent_path):
                with open(uevent_path, "r", encoding="utf-8", errors="ignore") as f:
                    drv_name = f.read().lower()
        except OSError:
            pass
        if any(k in drv_name for k in ("cp210", "ftdi", "pl2303", "ch341")):
            icom_serial.append(port)

    if audio_label or icom_serial:
        details = []
        if icom_serial:
            details.append(f"CAT={icom_serial[0]}")
        if audio_label:
            details.append("USB Audio CODEC")
        return {
            "mode": "transceiver",
            "driver": "audio",
            "uri": icom_serial[0] if icom_serial else "",
            "dev_args": "",
            "resamp": 1,
            "tx": True,
            "label": f"Traditional Transceiver / IC-9100 ({', '.join(details)})",
        }
    return None


def detect_any_radio():
    pluto = detect_pluto()
    if pluto is not None:
        return pluto
    soapy = detect_soapy()
    if soapy is not None:
        return soapy
    xcvr = detect_transceiver()
    if xcvr is not None:
        return xcvr
    return {
        "mode": "none",
        "driver": "",
        "uri": "",
        "dev_args": "",
        "resamp": 20,
        "tx": False,
        "label": "No SDR or Transceiver detected",
    }


def main():
    parser = argparse.ArgumentParser(description="Auto-detect connected SDR hardware")
    parser.add_argument("--shell", action="store_true", help="Print shell variable assignments")
    parser.add_argument("--json", action="store_true", help="Print JSON result")
    args = parser.parse_args()

    info = detect_any_radio()

    if args.json:
        print(json.dumps(info))
    elif args.shell:
        print(f"DETECTED_MODE={shlex.quote(info['mode'])}")
        print(f"DETECTED_DRIVER={shlex.quote(info['driver'])}")
        print(f"DETECTED_URI={shlex.quote(info['uri'])}")
        print(f"DETECTED_DEV_ARGS={shlex.quote(info['dev_args'])}")
        print(f"DETECTED_RESAMP={int(info['resamp'])}")
        print(f"DETECTED_TX={1 if info['tx'] else 0}")
        print(f"DETECTED_LABEL={shlex.quote(info['label'])}")
    else:
        if info["mode"] == "none":
            print("No RF SDR detected (checked Pluto+ IIO and SoapySDR devices).")
        else:
            cap = "TX+RX" if info["tx"] else "RX-only"
            print(
                f"Detected: {info['label']} | mode={info['mode']} | "
                f"cap={cap} | rate={48000 * info['resamp']} S/s (resamp={info['resamp']})"
            )

    sys.exit(0 if info["mode"] != "none" else 1)


if __name__ == "__main__":
    main()
