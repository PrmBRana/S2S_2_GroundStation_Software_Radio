#!/usr/bin/env python3
"""
Gpredict (Hamlib rigctld TCP) <-> GNU Radio XML-RPC Doppler Bridge.

Exposes a Hamlib rigctld-compatible TCP server (default 127.0.0.1:4532)
so Gpredict can drive live RX (437.375 MHz) and TX (435.313 MHz) Doppler
shifts directly in the GNU Radio flowgraph via XML-RPC (127.0.0.1:8080).
"""

import argparse
import http.client
import socket
import threading
import xmlrpc.client


class TimeoutTransport(xmlrpc.client.Transport):
    def __init__(self, timeout=1.0):
        super().__init__()
        self.timeout = timeout

    def make_connection(self, host):
        return http.client.HTTPConnection(host, timeout=self.timeout)


class DopplerState:
    def __init__(self, xmlrpc_url: str, rx_nominal: float, tx_nominal: float):
        self.xmlrpc_url = xmlrpc_url
        self.rx_nominal = float(rx_nominal)
        self.tx_nominal = float(tx_nominal)
        self.doppler_rx_hz = 0.0
        self.doppler_tx_hz = 0.0
        self.last_logged_rx = None
        self.last_logged_tx = None
        self.lock = threading.Lock()
        self.proxy = xmlrpc.client.ServerProxy(
            xmlrpc_url,
            transport=TimeoutTransport(timeout=1.0),
            allow_none=True,
        )

    def _log_if_changed(self):
        rx_changed = (
            self.last_logged_rx is None
            or abs(self.doppler_rx_hz - self.last_logged_rx) >= 5.0
        )
        tx_changed = (
            self.last_logged_tx is None
            or abs(self.doppler_tx_hz - self.last_logged_tx) >= 5.0
        )
        if rx_changed or tx_changed:
            rx_mhz = (self.rx_nominal + self.doppler_rx_hz) / 1e6
            tx_mhz = (self.tx_nominal + self.doppler_tx_hz) / 1e6
            print(
                f"[GPREDICT] RX={rx_mhz:.6f} MHz (Doppler {self.doppler_rx_hz:+.0f} Hz) | "
                f"TX={tx_mhz:.6f} MHz (Doppler {self.doppler_tx_hz:+.0f} Hz)",
                flush=True,
            )
            self.last_logged_rx = self.doppler_rx_hz
            self.last_logged_tx = self.doppler_tx_hz

    def set_rx_freq(self, freq_hz: float):
        with self.lock:
            self.doppler_rx_hz = float(freq_hz) - self.rx_nominal
            try:
                self.proxy.set_doppler_rx_hz(float(self.doppler_rx_hz))
            except Exception:
                pass
            self._log_if_changed()

    def set_tx_freq(self, freq_hz: float):
        with self.lock:
            self.doppler_tx_hz = float(freq_hz) - self.tx_nominal
            try:
                self.proxy.set_doppler_tx_hz(float(self.doppler_tx_hz))
            except Exception:
                pass
            self._log_if_changed()

    def get_rx_freq(self) -> int:
        with self.lock:
            return int(round(self.rx_nominal + self.doppler_rx_hz))

    def get_tx_freq(self) -> int:
        with self.lock:
            return int(round(self.tx_nominal + self.doppler_tx_hz))


def process_command(line: str, state: DopplerState):
    """Return (response_str, should_close)."""
    raw = line.strip()
    if not raw:
        return ("", False)

    parts = raw.split()
    cmd = parts[0]

    # Quit
    if cmd in ("q", "\\quit"):
        return ("", True)

    # RX Frequency (VFOA)
    if cmd in ("f", "\\get_freq"):
        return (f"{state.get_rx_freq()}\n", False)
    if cmd in ("F", "\\set_freq"):
        if len(parts) < 2:
            return ("RPRT -1\n", False)
        try:
            state.set_rx_freq(float(parts[1]))
            return ("RPRT 0\n", False)
        except ValueError:
            return ("RPRT -1\n", False)

    # Split TX Frequency (VFOB)
    if cmd in ("i", "\\get_split_freq"):
        return (f"{state.get_tx_freq()}\n", False)
    if cmd in ("I", "\\set_split_freq"):
        if len(parts) < 2:
            return ("RPRT -1\n", False)
        try:
            state.set_tx_freq(float(parts[1]))
            return ("RPRT 0\n", False)
        except ValueError:
            return ("RPRT -1\n", False)

    # Split VFO status (always enabled: RX=VFOA, TX=VFOB)
    if cmd in ("s", "\\get_split_vfo"):
        return ("1\nVFOB\n", False)
    if cmd in ("S", "\\set_split_vfo"):
        return ("RPRT 0\n", False)

    # VFO
    if cmd in ("v", "\\get_vfo"):
        return ("VFOA\n", False)
    if cmd in ("V", "\\set_vfo"):
        return ("RPRT 0\n", False)

    # PTT
    if cmd in ("t", "\\get_ptt"):
        return ("0\n", False)
    if cmd in ("T", "\\set_ptt"):
        return ("RPRT 0\n", False)

    # Mode / Bandwidth
    if cmd in ("m", "\\get_mode"):
        return ("FM\n15000\n", False)
    if cmd in ("M", "\\set_mode"):
        return ("RPRT 0\n", False)

    # VFO check & state dump
    if cmd == "\\chk_vfo":
        return ("0\n", False)
    if cmd == "\\dump_state":
        return ("0\n2\n2\n430000000 440000000 0x1 -1 -1 0x3 0x0\n0 0 0 0 0 0 0\n0\n", False)

    return ("RPRT 0\n", False)


def handle_client(conn: socket.socket, state: DopplerState):
    buf = b""
    try:
        while True:
            chunk = conn.recv(1024)
            if not chunk:
                break
            buf += chunk
            while b"\n" in buf:
                line_bytes, buf = buf.split(b"\n", 1)
                line = line_bytes.decode("utf-8", errors="replace")
                # Support ';' separated batch commands if sent on one line
                for subcmd in line.split(";"):
                    resp, close_now = process_command(subcmd, state)
                    if resp:
                        conn.sendall(resp.encode("utf-8"))
                    if close_now:
                        return
    except OSError:
        pass
    finally:
        try:
            conn.close()
        except OSError:
            pass


def main():
    parser = argparse.ArgumentParser(
        description="Gpredict (Hamlib rigctld) -> GNU Radio XML-RPC Doppler Bridge"
    )
    parser.add_argument("--rig-host", default="127.0.0.1", help="TCP listen address")
    parser.add_argument("--rig-port", type=int, default=4532, help="Hamlib rigctld port")
    parser.add_argument(
        "--xmlrpc-url",
        default="http://127.0.0.1:8080",
        help="GNU Radio XML-RPC server URL",
    )
    parser.add_argument(
        "--rx-freq",
        type=float,
        default=437375000.0,
        help="Nominal satellite downlink frequency in Hz (default: 437375000)",
    )
    parser.add_argument(
        "--tx-freq",
        type=float,
        default=435313000.0,
        help="Nominal satellite uplink frequency in Hz (default: 435313000)",
    )
    args = parser.parse_args()

    state = DopplerState(args.xmlrpc_url, args.rx_freq, args.tx_freq)

    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((args.rig_host, args.rig_port))
    srv.listen(8)

    print(
        f"[GPREDICT BRIDGE] Listening on {args.rig_host}:{args.rig_port} -> "
        f"GNU Radio XML-RPC {args.xmlrpc_url} "
        f"(RX={args.rx_freq/1e6:.3f} MHz, TX={args.tx_freq/1e6:.3f} MHz)",
        flush=True,
    )

    try:
        while True:
            conn, _ = srv.accept()
            t = threading.Thread(
                target=handle_client, args=(conn, state), daemon=True
            )
            t.start()
    except KeyboardInterrupt:
        print("\n[GPREDICT BRIDGE] Shutting down.", flush=True)
    finally:
        srv.close()


if __name__ == "__main__":
    main()
