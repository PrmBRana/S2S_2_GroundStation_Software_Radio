import numpy as np
import pmt
from gnuradio import gr
from gnuradio.filter import firdes


class blk(gr.basic_block):
    """AX.25 G3RUH 4800 bps GMSK Audio TX Modulator (FM-D baseband or USB IF)."""

    def __init__(
        self,
        samp_rate=48000,
        sps=10,
        radio_mode=0,
        if_freq=2400.0,
        tx_enable=False,
        tx_message='HELLO 9NS2S2 GMSK 4800 G3RUH',
        src_call='9N1GS',
        dst_call='9NS2S2',
    ):
        gr.basic_block.__init__(
            self,
            name='AX.25 G3RUH GMSK Audio TX',
            in_sig=None,
            out_sig=None,
        )
        self.samp_rate = int(samp_rate)
        self.sps = int(sps)
        self.radio_mode = int(radio_mode)
        self.if_freq = float(if_freq)
        self.tx_enable = bool(tx_enable)
        self.tx_message = str(tx_message)
        self.src_call = str(src_call)
        self.dst_call = str(dst_call)
        self._tx_count = 0

        g_taps = np.array(firdes.gaussian(1.0, self.sps, 0.5, 4 * self.sps), dtype=np.float64)
        sq_taps = np.ones(self.sps, dtype=np.float64)
        self._gmsk_taps = np.convolve(g_taps, sq_taps)
        self._gmsk_taps /= np.sum(self._gmsk_taps)
        self._sensitivity = np.pi / (2.0 * float(self.sps))

        self.message_port_register_in(pmt.intern('trig'))
        self.message_port_register_out(pmt.intern('out'))
        self.set_msg_handler(pmt.intern('trig'), self._handle_trig)

    @staticmethod
    def _encode_callsign(call, ssid=0, last=False):
        c = call.upper().ljust(6)[:6]
        out = bytearray((ord(ch) << 1) for ch in c)
        ssid_byte = 0x60 | ((ssid & 0x0F) << 1) | (1 if last else 0)
        out.append(ssid_byte)
        return bytes(out)

    @staticmethod
    def _crc16_ccitt(data):
        crc = 0xFFFF
        for b in data:
            crc ^= b
            for _ in range(8):
                if crc & 1:
                    crc = (crc >> 1) ^ 0x8408
                else:
                    crc >>= 1
        return crc ^ 0xFFFF

    def _build_ax25_g3ruh_bits(self, payload_text):
        frame = (
            self._encode_callsign(self.dst_call, 0, last=False)
            + self._encode_callsign(self.src_call, 0, last=True)
            + b'\x03\xf0'
            + payload_text.encode('utf-8', errors='replace')
        )
        fcs = self._crc16_ccitt(frame)
        frame_with_fcs = frame + bytes([fcs & 0xFF, (fcs >> 8) & 0xFF])

        # HDLC framing: 40 preamble 0x7E flags + bit-stuffed body + 8 postamble flags
        flag_bits = [0, 1, 1, 1, 1, 1, 1, 0]
        hdlc = flag_bits * 40
        ones = 0
        for byte in frame_with_fcs:
            for k in range(8):  # LSB first
                bit = (byte >> k) & 1
                hdlc.append(bit)
                if bit == 1:
                    ones += 1
                    if ones == 5:
                        hdlc.append(0)
                        ones = 0
                else:
                    ones = 0
        hdlc.extend(flag_bits * 8)

        # NRZ-I encode
        nrzi = []
        state = 1
        for b in hdlc:
            if b == 0:
                state ^= 1
            nrzi.append(state)

        # G3RUH scramble (1 + x^12 + x^17)
        sr = 0x1FFFF
        scrambled = []
        for b in nrzi:
            out_b = b ^ ((sr >> 11) & 1) ^ ((sr >> 16) & 1)
            sr = ((sr << 1) | out_b) & 0x1FFFF
            scrambled.append(out_b)
        return np.array(scrambled, dtype=np.float64), len(frame)

    def _modulate_gmsk_audio(self, bits):
        sps = max(2, int(self.sps))
        g_taps = np.array(firdes.gaussian(1.0, sps, 0.5, 4 * sps), dtype=np.float64)
        sq_taps = np.ones(sps, dtype=np.float64)
        gmsk_taps = np.convolve(g_taps, sq_taps)
        gmsk_taps /= np.sum(gmsk_taps)
        sensitivity = np.pi / (2.0 * float(sps))

        nrz = (bits * 2.0) - 1.0
        upsampled = np.zeros(len(nrz) * sps, dtype=np.float64)
        upsampled[::sps] = nrz * sps
        filtered = np.convolve(upsampled, gmsk_taps, mode='full')

        if self.radio_mode == 0:
            # FM-D / FM Baseband GMSK audio (feeds IC-9100 FM modulator directly)
            audio = filtered
        else:
            # USB-D IF GMSK audio (carrier at if_freq Hz)
            phase = np.cumsum(filtered * sensitivity)
            n = np.arange(len(phase), dtype=np.float64)
            audio = np.cos(2.0 * np.pi * self.if_freq * n / float(self.samp_rate) + phase)

        ramp = min(int(0.005 * self.samp_rate), len(audio) // 4)
        if ramp > 1:
            t = np.linspace(0.0, np.pi, ramp, dtype=np.float64)
            env = 0.5 * (1.0 - np.cos(t))
            audio[:ramp] *= env
            audio[-ramp:] *= env[::-1]

        pad = np.zeros(int(0.02 * self.samp_rate), dtype=np.float32)
        return np.concatenate([pad, audio.astype(np.float32), pad])

    def _handle_trig(self, msg):
        if not self.tx_enable:
            return
        self._tx_count += 1
        text = f'{self.tx_message} #{self._tx_count}'
        bits, frame_len = self._build_ax25_g3ruh_bits(text)
        audio = self._modulate_gmsk_audio(bits)
        dur = len(audio) / float(self.samp_rate)
        mode_str = 'FM-D Baseband' if self.radio_mode == 0 else f'USB-IF @ {self.if_freq:.0f} Hz'
        print(
            f'[TX AX.25 #{self._tx_count}] {self.src_call} -> {self.dst_call} | '
            f'"{text}" ({frame_len} bytes, {dur:.2f}s, {mode_str})',
            flush=True,
        )
        chunk_size = 1024
        for start in range(0, len(audio), chunk_size):
            chunk = np.ascontiguousarray(audio[start:start + chunk_size], dtype=np.float32)
            vec = pmt.init_f32vector(len(chunk), chunk.tolist())
            self.message_port_pub(pmt.intern('out'), pmt.cons(pmt.PMT_NIL, vec))
