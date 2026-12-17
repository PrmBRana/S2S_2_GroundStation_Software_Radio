import datetime
import numpy as np
import pmt
from gnuradio import gr


class blk(gr.sync_block):
    """AX.25 G3RUH 4800 bps RX Deframer (G3RUH -> NRZ-I -> HDLC -> CRC-16/CCITT)."""

    def __init__(self):
        gr.sync_block.__init__(
            self,
            name='AX.25 G3RUH RX Decoder',
            in_sig=[np.uint8],
            out_sig=None,
        )
        self.message_port_register_out(pmt.intern('out'))
        self._sr = 0
        self._prev_nrzi = 0
        self._ones = 0
        self._in_frame = False
        self._bits = []
        self._rx_count = 0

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

    @staticmethod
    def _decode_callsign(raw7):
        chars = ''.join(chr((b >> 1) & 0x7F) for b in raw7[:6]).strip()
        ssid = (raw7[6] >> 1) & 0x0F
        return f'{chars}-{ssid}' if ssid else chars

    def _handle_frame(self, frame_bytes):
        if len(frame_bytes) < 18:
            return
        payload = frame_bytes[:-2]
        rx_fcs = frame_bytes[-2] | (frame_bytes[-1] << 8)
        calc_fcs = self._crc16_ccitt(payload)
        if rx_fcs != calc_fcs:
            return

        self._rx_count += 1
        ts = datetime.datetime.now().strftime('%H:%M:%S')
        dst = self._decode_callsign(payload[0:7])
        src = self._decode_callsign(payload[7:14])
        info = payload[16:] if len(payload) > 16 else b''
        ascii_info = ''.join(chr(c) if 32 <= c < 127 else '.' for c in info)
        print(
            f'\n[RX AX.25 #{self._rx_count} | {ts}] {src} -> {dst} | CRC OK | {len(payload)} bytes\n'
            f'  ASCII: {ascii_info}\n'
            f'  HEX  : {info.hex(" ")}',
            flush=True,
        )
        vec = pmt.init_u8vector(len(payload), list(payload))
        self.message_port_pub(pmt.intern('out'), pmt.cons(pmt.PMT_NIL, vec))

    def work(self, input_items, output_items):
        bits = input_items[0]
        sr = self._sr
        prev = self._prev_nrzi
        ones = self._ones
        in_frame = self._in_frame
        cur_bits = self._bits

        for raw_b in bits:
            b = int(raw_b) & 1
            # 1. G3RUH descramble (1 + x^12 + x^17)
            nrzi = b ^ ((sr >> 11) & 1) ^ ((sr >> 16) & 1)
            sr = ((sr << 1) | b) & 0x1FFFF

            # 2. NRZ-I decode (same bit = 1, transition = 0 -> polarity invariant!)
            hdlc_bit = 1 if nrzi == prev else 0
            prev = nrzi

            # 3. HDLC 0x7E flag detection & bit unstuffing
            if hdlc_bit == 1:
                ones += 1
                if ones >= 7:
                    in_frame = False
                    cur_bits = []
                elif in_frame:
                    cur_bits.append(1)
            else:
                if ones == 5:
                    # Stuffed zero: discard
                    pass
                elif ones == 6:
                    # Flag 0x7E (01111110): end previous frame (strip 0 + six 1s), start next
                    if in_frame and len(cur_bits) >= 7:
                        fbits = cur_bits[:-7]
                        if len(fbits) >= 144 and (len(fbits) % 8) == 0:
                            fbytes = bytearray()
                            for i in range(0, len(fbits), 8):
                                val = 0
                                for k in range(8):
                                    val |= (fbits[i + k] << k)
                                fbytes.append(val)
                            self._handle_frame(bytes(fbytes))
                    in_frame = True
                    cur_bits = []
                else:
                    if in_frame:
                        cur_bits.append(0)
                ones = 0

            if len(cur_bits) > 4096:
                in_frame = False
                cur_bits = []

        self._sr = sr
        self._prev_nrzi = prev
        self._ones = ones
        self._in_frame = in_frame
        self._bits = cur_bits
        return len(bits)
