import numpy as np
import pmt
from gnuradio import gr
from gnuradio.filter import firdes


class blk(gr.basic_block):
    """Dual-mode Audio TX Modulator for Traditional Transceivers (IC-9100 etc.).

    - Receives TX PDUs on 'pdus' (TCP :8001 from OpenBirdsOperation):
      * Auto-detects AX.25/G3RUH 'MORSE:<text>' packets and generates a clean
        raised-cosine CW audio tone at cw_tone_hz (default 700 Hz, 15 WPM).
      * All other packets are modulated as 4800 bps Gaussian-filtered baseband
        audio (for DATA2 9600 bps flat FM modulator input).
    - Receives raw ASCII text on 'cw_pdus' (TCP :8004) for direct CW audio TX.
    - Outputs chunked float32 audio PDUs at 48 kHz on 'out'.
    """

    MORSE_TABLE = {
        'A': '.-',    'B': '-...',  'C': '-.-.',  'D': '-..',   'E': '.',
        'F': '..-.',  'G': '--.',   'H': '....',  'I': '..',    'J': '.---',
        'K': '-.-',   'L': '.-..',  'M': '--',    'N': '-.',    'O': '---',
        'P': '.--.',  'Q': '--.-',  'R': '.-.',   'S': '...',   'T': '-',
        'U': '..-',   'V': '...-',  'W': '.--',   'X': '-..-',  'Y': '-.--',
        'Z': '--..',
        '0': '-----', '1': '.----', '2': '..---', '3': '...--', '4': '....-',
        '5': '.....', '6': '-....', '7': '--...', '8': '---..', '9': '----.',
        '/': '-..-.', '=': '-...-', '.': '.-.-.-', ',': '--..--', '?': '..--..',
        '-': '-....-',
    }

    SYNC_WORD = b'\x93\x0b\x51\xde'

    def __init__(self, samp_rate=48000, sps=10, cw_wpm=15, cw_tone_hz=700.0):
        gr.basic_block.__init__(
            self,
            name='CW + GMSK Audio TX Modulator',
            in_sig=None,
            out_sig=None,
        )
        self.samp_rate = int(samp_rate)
        self.sps = int(sps)
        self.cw_wpm = max(5, int(cw_wpm))
        self.cw_tone_hz = float(cw_tone_hz)

        g_taps = np.array(firdes.gaussian(1.0, self.sps, 0.5, 4 * self.sps), dtype=np.float64)
        sq_taps = np.ones(self.sps, dtype=np.float64)
        self._gmsk_taps = np.convolve(g_taps, sq_taps)
        self._gmsk_taps /= np.sum(self._gmsk_taps)

        self.message_port_register_in(pmt.intern('pdus'))
        self.message_port_register_in(pmt.intern('cw_pdus'))
        self.message_port_register_out(pmt.intern('out'))
        self.set_msg_handler(pmt.intern('pdus'), self._handle_tx_pdu)
        self.set_msg_handler(pmt.intern('cw_pdus'), self._handle_cw_pdu)

    def _extract_morse_from_rf_packet(self, raw):
        if raw.startswith(b'MORSE:'):
            return raw[6:].decode('utf-8', errors='ignore').strip()

        idx = raw.find(self.SYNC_WORD)
        if idx < 0 or idx > 32:
            return None

        body = raw[idx + 4:]
        if len(body) < 32:
            return None

        sr = 0x1FFFF
        nrzi = []
        for byte in body[:200]:
            for shift in range(7, -1, -1):
                in_bit = (byte >> shift) & 1
                fb = ((sr >> 11) ^ (sr >> 16)) & 1
                nrzi.append(in_bit ^ fb)
                sr = ((sr << 1) | in_bit) & 0x1FFFF

        prev = 1
        hdlc = []
        for b in nrzi:
            hdlc.append(1 if b == prev else 0)
            prev = b

        in_frame = False
        ones = 0
        cur_bits = []
        frames = []
        i = 0
        n = len(hdlc)
        while i < n:
            b = hdlc[i]
            i += 1
            if b == 1:
                ones += 1
                if ones == 6:
                    if i < n and hdlc[i] == 0:
                        i += 1
                        if in_frame and len(cur_bits) >= 6:
                            fbits = cur_bits[:-6]
                            if len(fbits) >= 160:
                                fbytes = bytearray()
                                for k in range(0, len(fbits) - 7, 8):
                                    v = 0
                                    for bit_i in range(8):
                                        v |= (fbits[k + bit_i] << bit_i)
                                    fbytes.append(v)
                                frames.append(bytes(fbytes))
                        in_frame = True
                        cur_bits = []
                    else:
                        in_frame = False
                        cur_bits = []
                    ones = 0
                    continue
                if in_frame:
                    cur_bits.append(1)
            else:
                if ones == 5:
                    ones = 0
                    continue
                ones = 0
                if in_frame:
                    cur_bits.append(0)

        for f in frames:
            if len(f) >= 24 and f[16:22] == b'MORSE:':
                return f[22:-2].decode('utf-8', errors='ignore').strip()
        return None

    def _modulate_cw_audio(self, text):
        unit_s = 1.2 / float(self.cw_wpm)
        unit_n = max(1, int(round(unit_s * self.samp_rate)))
        ramp_n = min(int(round(0.005 * self.samp_rate)), unit_n // 4)

        def make_mark(n_samp):
            env = np.ones(n_samp, dtype=np.float32)
            if ramp_n > 1 and 2 * ramp_n < n_samp:
                t = np.linspace(0.0, np.pi, ramp_n, dtype=np.float32)
                rise = 0.5 * (1.0 - np.cos(t))
                env[:ramp_n] = rise
                env[-ramp_n:] = rise[::-1]
            return env

        def make_space(n_samp):
            return np.zeros(n_samp, dtype=np.float32)

        segs = [make_space(int(round(0.10 * self.samp_rate)))]
        morse_tokens = []
        for w_idx, word in enumerate(text.upper().split()):
            if w_idx > 0:
                segs.append(make_space(6 * unit_n))
                morse_tokens.append('/')
            for c_idx, ch in enumerate(word):
                code = self.MORSE_TABLE.get(ch)
                if not code:
                    continue
                if c_idx > 0:
                    segs.append(make_space(2 * unit_n))
                morse_tokens.append(code)
                for sym in code:
                    segs.append(make_mark(3 * unit_n if sym == '-' else unit_n))
                    segs.append(make_space(unit_n))

        segs.append(make_space(int(round(0.30 * self.samp_rate))))
        env = np.concatenate(segs)
        n_idx = np.arange(len(env), dtype=np.float64)
        tone = np.sin(2.0 * np.pi * self.cw_tone_hz * n_idx / self.samp_rate)
        audio = (env * tone).astype(np.float32)
        dur_s = len(audio) / float(self.samp_rate)
        print(f'[CW AUDIO TX] "{text}" -> {" ".join(morse_tokens)} ({self.cw_wpm} WPM @ {self.cw_tone_hz:.0f} Hz, {dur_s:.2f} s)', flush=True)
        return audio

    def _modulate_gmsk_baseband_audio(self, raw):
        sps = max(2, int(self.sps))
        g_taps = np.array(firdes.gaussian(1.0, sps, 0.5, 4 * sps), dtype=np.float64)
        sq_taps = np.ones(sps, dtype=np.float64)
        gmsk_taps = np.convolve(g_taps, sq_taps)
        gmsk_taps /= np.sum(gmsk_taps)
        arr = np.frombuffer(raw, dtype=np.uint8)
        bits = np.unpackbits(arr)
        nrz = (bits.astype(np.float64) * 2.0) - 1.0
        upsampled = np.zeros(len(nrz) * sps, dtype=np.float64)
        upsampled[::sps] = nrz * sps
        filtered = np.convolve(upsampled, gmsk_taps, mode='full')
        if sps >= 20:
            # 1200 bps USB-D audio IF carrier @ 1800 Hz (works directly over IC-9100 USB cable!)
            phase = np.cumsum(filtered * (np.pi / (2.0 * float(sps))))
            n = np.arange(len(phase), dtype=np.float64)
            out_sig = np.cos(2.0 * np.pi * 1800.0 * n / float(self.samp_rate) + phase).astype(np.float32)
        else:
            # 4800 bps baseband NRZ for FM-D / DATA2
            out_sig = filtered.astype(np.float32)
        tail = np.zeros(int(round(0.010 * self.samp_rate)), dtype=np.float32)
        print(f'[GMSK AUDIO TX] {len(raw)} bytes @ {self.samp_rate // sps} bps -> {len(out_sig)} samples', flush=True)
        return np.concatenate([out_sig, tail])

    def _publish_audio(self, audio):
        chunk_size = 1024  # Safe for pdu_to_tagged_stream default ring buffer
        for start in range(0, len(audio), chunk_size):
            chunk = np.ascontiguousarray(audio[start:start + chunk_size], dtype=np.float32)
            vec = pmt.init_f32vector(len(chunk), chunk.tolist())
            self.message_port_pub(pmt.intern('out'), pmt.cons(pmt.PMT_NIL, vec))

    def _handle_tx_pdu(self, msg):
        try:
            raw = bytes(pmt.u8vector_elements(pmt.cdr(msg)))
            if not raw:
                return
            morse_text = self._extract_morse_from_rf_packet(raw)
            if morse_text:
                audio = self._modulate_cw_audio(morse_text)
            else:
                audio = self._modulate_gmsk_baseband_audio(raw)
            self._publish_audio(audio)
        except Exception as exc:
            print(f'[AUDIO TX ERROR] {exc}', flush=True)

    def _handle_cw_pdu(self, msg):
        try:
            raw = bytes(pmt.u8vector_elements(pmt.cdr(msg)))
            text = raw.decode('utf-8', errors='ignore').strip()
            if text.upper().startswith('MORSE:'):
                text = text[6:].strip()
            if text:
                audio = self._modulate_cw_audio(text)
                self._publish_audio(audio)
        except Exception as exc:
            print(f'[CW AUDIO TX ERROR] {exc}', flush=True)
