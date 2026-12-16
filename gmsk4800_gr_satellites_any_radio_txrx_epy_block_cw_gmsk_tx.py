import numpy as np
import pmt
from gnuradio import gr
from gnuradio.filter import firdes


class blk(gr.basic_block):
    """Dual-mode TX Modulator: CW Morse OOK + GMSK 4800 bps.

    - Receives TX PDUs on 'pdus' (TCP :8001 from OpenBirdsOperation):
      * Automatically inspects AX.25/G3RUH packets for 'MORSE:<text>'
        (sent by OpenBirdsOperation's Morse test mode) and transmits real
        raised-cosine OOK CW at cw_wpm (default 15 WPM = 80 ms dit).
      * All other packets are modulated as GMSK 4800 bps (bt=0.5, h=0.5).
    - Receives raw ASCII text PDUs on 'cw_pdus' (TCP :8004) and transmits
      them directly as CW Morse OOK.
    - Outputs chunked complex64 baseband PDUs at samp_rate (48 kS/s) on 'out'.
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

    def __init__(self, samp_rate=48000, sps=10, cw_wpm=15, cw_tone_hz=0.0):
        gr.basic_block.__init__(
            self,
            name='CW + GMSK TX Modulator',
            in_sig=None,
            out_sig=None,
        )
        self.samp_rate = int(samp_rate)
        self.sps = int(sps)
        self.cw_wpm = max(5, int(cw_wpm))
        self.cw_tone_hz = float(cw_tone_hz)
        self.sensitivity = 0.15708  # pi / (2 * sps) for h=0.5 GMSK @ sps=10

        # Precompute GMSK Gaussian * rectangular pulse-shaping taps (matches digital.gfsk_mod)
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
        """Return Morse text if raw is 'MORSE:<text>' or an OpenBirds AX.25 'MORSE:' frame."""
        if raw.startswith(b'MORSE:'):
            return raw[6:].decode('utf-8', errors='ignore').strip()

        idx = raw.find(self.SYNC_WORD)
        if idx < 0 or idx > 32:
            return None

        body = raw[idx + 4:]
        if len(body) < 32:
            return None

        # 1. G3RUH descramble (1 + x^12 + x^17, initial SR = 0x1FFFF, MSB-first)
        sr = 0x1FFFF
        nrzi = []
        for byte in body[:200]:
            for shift in range(7, -1, -1):
                in_bit = (byte >> shift) & 1
                fb = ((sr >> 11) ^ (sr >> 16)) & 1
                nrzi.append(in_bit ^ fb)
                sr = ((sr << 1) | in_bit) & 0x1FFFF

        # 2. NRZ-I decode (matches PlutoSdrLink.EncodeRfPacket initial state = 1)
        prev = 1
        hdlc = []
        for b in nrzi:
            hdlc.append(1 if b == prev else 0)
            prev = b

        # 3. HDLC deframe (flags 0x7E = 01111110, bit unstuffing, LSB-first bytes)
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
                    # Flag (01111110) or abort
                    if i < n and hdlc[i] == 0:
                        i += 1
                        if in_frame and len(cur_bits) >= 6:
                            # Strip the 6 trailing 1-bits that belonged to this flag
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
                    # Stuffed 0 bit -> drop
                    ones = 0
                    continue
                ones = 0
                if in_frame:
                    cur_bits.append(0)

        # 4. Check AX.25 UI payload (16-byte header + payload + 2-byte FCS)
        for f in frames:
            if len(f) >= 24 and f[16:22] == b'MORSE:':
                return f[22:-2].decode('utf-8', errors='ignore').strip()
        return None

    def _modulate_cw(self, text):
        """Generate raised-cosine shaped OOK CW complex64 baseband samples."""
        unit_s = 1.2 / float(self.cw_wpm)  # 15 WPM -> 0.080 s (80 ms dit)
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

        # Leading 100 ms silence for clean SDR TX ramp-up
        segs = [make_space(int(round(0.10 * self.samp_rate)))]
        morse_tokens = []
        words = text.upper().split()
        for w_idx, word in enumerate(words):
            if w_idx > 0:
                # Word gap = 7 units (we already added 1 unit after previous symbol -> add 6)
                segs.append(make_space(6 * unit_n))
                morse_tokens.append('/')
            for c_idx, ch in enumerate(word):
                code = self.MORSE_TABLE.get(ch)
                if not code:
                    continue
                if c_idx > 0:
                    # Inter-char gap = 3 units (1 already added -> add 2)
                    segs.append(make_space(2 * unit_n))
                morse_tokens.append(code)
                for s_idx, sym in enumerate(code):
                    segs.append(make_mark(3 * unit_n if sym == '-' else unit_n))
                    # Intra-char space = 1 unit after every element
                    segs.append(make_space(unit_n))

        # Trailing 300 ms silence so receiver flushes the final character
        segs.append(make_space(int(round(0.30 * self.samp_rate))))

        env = np.concatenate(segs)
        if abs(self.cw_tone_hz) > 1e-3:
            n_idx = np.arange(len(env), dtype=np.float64)
            carrier = np.exp(1j * 2.0 * np.pi * self.cw_tone_hz * n_idx / self.samp_rate)
            iq = (env * carrier).astype(np.complex64)
        else:
            iq = env.astype(np.complex64)

        dur_s = len(iq) / float(self.samp_rate)
        print(f'[CW TX] "{text}" -> {" ".join(morse_tokens)} ({self.cw_wpm} WPM, {dur_s:.2f} s)', flush=True)
        return iq

    def _modulate_gmsk(self, raw):
        """Generate GMSK 4800 bps complex64 baseband samples matching digital.gfsk_mod."""
        arr = np.frombuffer(raw, dtype=np.uint8)
        bits = np.unpackbits(arr)  # MSB-first, matching digital.gfsk_mod(do_unpack=True)
        nrz = (bits.astype(np.float64) * 2.0) - 1.0
        # Upsample by sps (repeat NRZ symbols) and Gaussian-filter
        upsampled = np.zeros(len(nrz) * self.sps, dtype=np.float64)
        upsampled[::self.sps] = nrz * self.sps
        filtered = np.convolve(upsampled, self._gmsk_taps, mode='full')
        phase = np.cumsum(filtered * self.sensitivity)
        iq = np.exp(1j * phase).astype(np.complex64)
        # 50 ms zero tail so downstream resampler & SDR TX sink flush every GMSK packet completely
        tail = np.zeros(int(round(0.050 * self.samp_rate)), dtype=np.complex64)
        print(f'[GMSK TX] {len(raw)} bytes -> {len(iq)} samples', flush=True)
        return np.concatenate([iq, tail])

    def _publish_iq(self, iq):
        chunk_size = 1024  # Safe for pdu_to_tagged_stream default ring buffer (<=4096 complex samples)
        for start in range(0, len(iq), chunk_size):
            chunk = np.ascontiguousarray(iq[start:start + chunk_size], dtype=np.complex64)
            vec = pmt.init_c32vector(len(chunk), chunk.tolist())
            self.message_port_pub(pmt.intern('out'), pmt.cons(pmt.PMT_NIL, vec))

    def _handle_tx_pdu(self, msg):
        try:
            raw = bytes(pmt.u8vector_elements(pmt.cdr(msg)))
            if not raw:
                return
            morse_text = self._extract_morse_from_rf_packet(raw)
            if morse_text:
                iq = self._modulate_cw(morse_text)
            else:
                iq = self._modulate_gmsk(raw)
            self._publish_iq(iq)
        except Exception as exc:
            print(f'[TX MOD ERROR] {exc}', flush=True)

    def _handle_cw_pdu(self, msg):
        try:
            raw = bytes(pmt.u8vector_elements(pmt.cdr(msg)))
            text = raw.decode('utf-8', errors='ignore').strip()
            if text.upper().startswith('MORSE:'):
                text = text[6:].strip()
            if text:
                iq = self._modulate_cw(text)
                self._publish_iq(iq)
        except Exception as exc:
            print(f'[CW TX ERROR] {exc}', flush=True)
