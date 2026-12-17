#!/usr/bin/env python3
# -*- coding: utf-8 -*-

#
# SPDX-License-Identifier: GPL-3.0
#
# GNU Radio Python Flow Graph
# Title: GMSK 4800 + CW Morse Transceiver Audio Ground Station (IC-9100)
# Description: Traditional Transceiver (Icom IC-9100 / IC-9700 / Yaesu / Kenwood) USB/DATA2 Audio GMSK 4800 bps + CW Morse TX/RX Ground Station for OpenBirdsOperation
# GNU Radio version: 3.10.9.2

from PyQt5 import Qt
from gnuradio import qtgui
from PyQt5 import QtCore
from PyQt5.QtCore import QObject, pyqtSlot
from gnuradio import analog
import math
from gnuradio import audio
from gnuradio import blocks
from gnuradio import digital
from gnuradio import filter
from gnuradio.filter import firdes
from gnuradio import gr
from gnuradio.fft import window
import sys
import signal
from PyQt5 import Qt
from argparse import ArgumentParser
from gnuradio.eng_arg import eng_float, intx
from gnuradio import eng_notation
from gnuradio import gr, pdu
from gnuradio import network
from xmlrpc.server import SimpleXMLRPCServer
import threading
import gmsk4800_cw_transceiver_audio_epy_block_cw_gmsk_audio_tx as epy_block_cw_gmsk_audio_tx  # embedded python block
import sip



class gmsk4800_cw_transceiver_audio(gr.top_block, Qt.QWidget):

    def __init__(self, audio_device='', cw_rx_tone_hz=700.0, cw_wpm=15):
        gr.top_block.__init__(self, "GMSK 4800 + CW Morse Transceiver Audio Ground Station (IC-9100)", catch_exceptions=True)
        Qt.QWidget.__init__(self)
        self.setWindowTitle("GMSK 4800 + CW Morse Transceiver Audio Ground Station (IC-9100)")
        qtgui.util.check_set_qss()
        try:
            self.setWindowIcon(Qt.QIcon.fromTheme('gnuradio-grc'))
        except BaseException as exc:
            print(f"Qt GUI: Could not set Icon: {str(exc)}", file=sys.stderr)
        self.top_scroll_layout = Qt.QVBoxLayout()
        self.setLayout(self.top_scroll_layout)
        self.top_scroll = Qt.QScrollArea()
        self.top_scroll.setFrameStyle(Qt.QFrame.NoFrame)
        self.top_scroll_layout.addWidget(self.top_scroll)
        self.top_scroll.setWidgetResizable(True)
        self.top_widget = Qt.QWidget()
        self.top_scroll.setWidget(self.top_widget)
        self.top_layout = Qt.QVBoxLayout(self.top_widget)
        self.top_grid_layout = Qt.QGridLayout()
        self.top_layout.addLayout(self.top_grid_layout)

        self.settings = Qt.QSettings("GNU Radio", "gmsk4800_cw_transceiver_audio")

        try:
            geometry = self.settings.value("geometry")
            if geometry:
                self.restoreGeometry(geometry)
        except BaseException as exc:
            print(f"Qt GUI: Could not restore geometry: {str(exc)}", file=sys.stderr)

        ##################################################
        # Parameters
        ##################################################
        self.audio_device = audio_device
        self.cw_rx_tone_hz = cw_rx_tone_hz
        self.cw_wpm = cw_wpm

        ##################################################
        # Variables
        ##################################################
        self.samp_rate = samp_rate = 48000
        self.baud_rate = baud_rate = 1200
        self.tx_scale = tx_scale = 0.4
        self.sps = sps = int(samp_rate // baud_rate)
        self.rx_gain = rx_gain = 1.0
        self.gmsk_if_hz = gmsk_if_hz = 1800
        self.doppler_tx_hz = doppler_tx_hz = 0.0
        self.doppler_rx_hz = doppler_rx_hz = 0.0

        ##################################################
        # Blocks
        ##################################################

        self._tx_scale_range = qtgui.Range(0.05, 0.9, 0.05, 0.4, 200)
        self._tx_scale_win = qtgui.RangeWidget(self._tx_scale_range, self.set_tx_scale, "TX Audio Level", "counter_slider", float, QtCore.Qt.Horizontal)
        self.top_layout.addWidget(self._tx_scale_win)
        self._rx_gain_range = qtgui.Range(0.1, 10.0, 0.1, 1.0, 200)
        self._rx_gain_win = qtgui.RangeWidget(self._rx_gain_range, self.set_rx_gain, "RX Audio Gain", "counter_slider", float, QtCore.Qt.Horizontal)
        self.top_layout.addWidget(self._rx_gain_win)
        self._gmsk_if_hz_range = qtgui.Range(800, 2600, 50, 1800, 200)
        self._gmsk_if_hz_win = qtgui.RangeWidget(self._gmsk_if_hz_range, self.set_gmsk_if_hz, "GMSK USB-Audio Center (Hz)", "counter_slider", float, QtCore.Qt.Horizontal)
        self.top_layout.addWidget(self._gmsk_if_hz_win)
        # Create the options list
        self._baud_rate_options = [1200, 4800]
        # Create the labels list
        self._baud_rate_labels = ['1200 bps (IC-9100 USB-D OK)', '4800 bps (DATA2)']
        # Create the combo box
        # Create the radio buttons
        self._baud_rate_group_box = Qt.QGroupBox("GMSK Baud Rate (bps)" + ": ")
        self._baud_rate_box = Qt.QHBoxLayout()
        class variable_chooser_button_group(Qt.QButtonGroup):
            def __init__(self, parent=None):
                Qt.QButtonGroup.__init__(self, parent)
            @pyqtSlot(int)
            def updateButtonChecked(self, button_id):
                self.button(button_id).setChecked(True)
        self._baud_rate_button_group = variable_chooser_button_group()
        self._baud_rate_group_box.setLayout(self._baud_rate_box)
        for i, _label in enumerate(self._baud_rate_labels):
            radio_button = Qt.QRadioButton(_label)
            self._baud_rate_box.addWidget(radio_button)
            self._baud_rate_button_group.addButton(radio_button, i)
        self._baud_rate_callback = lambda i: Qt.QMetaObject.invokeMethod(self._baud_rate_button_group, "updateButtonChecked", Qt.Q_ARG("int", self._baud_rate_options.index(i)))
        self._baud_rate_callback(self.baud_rate)
        self._baud_rate_button_group.buttonClicked[int].connect(
            lambda i: self.set_baud_rate(self._baud_rate_options[i]))
        self.top_layout.addWidget(self._baud_rate_group_box)
        self.xmlrpc_server_0 = SimpleXMLRPCServer(('127.0.0.1', 8080), allow_none=True)
        self.xmlrpc_server_0.register_instance(self)
        self.xmlrpc_server_0_thread = threading.Thread(target=self.xmlrpc_server_0.serve_forever)
        self.xmlrpc_server_0_thread.daemon = True
        self.xmlrpc_server_0_thread.start()
        self.qtgui_freq_sink_x_0 = qtgui.freq_sink_f(
            1024, #size
            window.WIN_BLACKMAN_hARRIS, #wintype
            0, #fc
            samp_rate, #bw
            "Transceiver RX Audio Spectrum (IC-9100)", #name
            1,
            None # parent
        )
        self.qtgui_freq_sink_x_0.set_update_time(0.10)
        self.qtgui_freq_sink_x_0.set_y_axis((-120), 10)
        self.qtgui_freq_sink_x_0.set_y_label('Relative Gain', 'dB')
        self.qtgui_freq_sink_x_0.set_trigger_mode(qtgui.TRIG_MODE_FREE, 0.0, 0, "")
        self.qtgui_freq_sink_x_0.enable_autoscale(False)
        self.qtgui_freq_sink_x_0.enable_grid(True)
        self.qtgui_freq_sink_x_0.set_fft_average(0.2)
        self.qtgui_freq_sink_x_0.enable_axis_labels(True)
        self.qtgui_freq_sink_x_0.enable_control_panel(False)
        self.qtgui_freq_sink_x_0.set_fft_window_normalized(False)


        self.qtgui_freq_sink_x_0.set_plot_pos_half(not True)

        labels = ['Transceiver Audio RX', '', '', '', '',
            '', '', '', '', '']
        widths = [1, 1, 1, 1, 1,
            1, 1, 1, 1, 1]
        colors = ["blue", "red", "green", "black", "cyan",
            "magenta", "yellow", "dark red", "dark green", "dark blue"]
        alphas = [1.0, 1.0, 1.0, 1.0, 1.0,
            1.0, 1.0, 1.0, 1.0, 1.0]

        for i in range(1):
            if len(labels[i]) == 0:
                self.qtgui_freq_sink_x_0.set_line_label(i, "Data {0}".format(i))
            else:
                self.qtgui_freq_sink_x_0.set_line_label(i, labels[i])
            self.qtgui_freq_sink_x_0.set_line_width(i, widths[i])
            self.qtgui_freq_sink_x_0.set_line_color(i, colors[i])
            self.qtgui_freq_sink_x_0.set_line_alpha(i, alphas[i])

        self._qtgui_freq_sink_x_0_win = sip.wrapinstance(self.qtgui_freq_sink_x_0.qwidget(), Qt.QWidget)
        self.top_layout.addWidget(self._qtgui_freq_sink_x_0_win)
        self.pdu_tagged_stream_to_pdu_cw = pdu.tagged_stream_to_pdu(gr.types.byte_t, 'packet_len')
        self.pdu_tagged_stream_to_pdu_0 = pdu.tagged_stream_to_pdu(gr.types.byte_t, 'packet_len')
        self.pdu_pdu_to_tagged_stream_0 = pdu.pdu_to_tagged_stream(gr.types.float_t, 'packet_len')
        self.network_socket_pdu_tx = network.socket_pdu('TCP_SERVER', '127.0.0.1', '8001', 1024, False)
        self.network_socket_pdu_rx = network.socket_pdu('TCP_SERVER', '127.0.0.1', '8002', 1024, False)
        self.network_socket_pdu_cw_tx = network.socket_pdu('TCP_SERVER', '127.0.0.1', '8004', 1024, True)
        self.network_socket_pdu_cw = network.socket_pdu('TCP_SERVER', '127.0.0.1', '8003', 1024, True)
        self.low_pass_filter_bb = filter.fir_filter_fff(
            1,
            firdes.low_pass(
                1,
                samp_rate,
                900 if baud_rate <= 1200 else 3600,
                300 if baud_rate <= 1200 else 1200,
                window.WIN_HAMMING,
                6.76))
        self.freq_xlating_gmsk_if = filter.freq_xlating_fir_filter_fcc(1, firdes.low_pass(1, samp_rate, 1000 if baud_rate <= 1200 else 2400, 300), gmsk_if_hz, samp_rate)
        self.epy_block_cw_gmsk_audio_tx = epy_block_cw_gmsk_audio_tx.blk(samp_rate=samp_rate, sps=sps, cw_wpm=cw_wpm, cw_tone_hz=cw_rx_tone_hz)
        self.digital_symbol_sync_xx_0 = digital.symbol_sync_ff(
            digital.TED_ZERO_CROSSING,
            sps,
            0.025,
            1.0,
            1.0,
            0.02,
            1,
            digital.constellation_bpsk().base(),
            digital.IR_MMSE_8TAP,
            128,
            [])
        self.digital_gfsk_demod_0 = analog.quadrature_demod_cf((samp_rate/(2*3.14159265*(baud_rate/4.0))))
        self.digital_binary_slicer_fb_0 = digital.binary_slicer_fb()
        self.dc_blocker_xx_0 = filter.dc_blocker_ff(256, True)
        self.blocks_stream_to_tagged_stream_cw = blocks.stream_to_tagged_stream(gr.sizeof_char, 1, 10, "packet_len")
        self.blocks_stream_to_tagged_stream_0 = blocks.stream_to_tagged_stream(gr.sizeof_char, 1, 64, "packet_len")
        self.blocks_pack_k_bits_bb_0 = blocks.pack_k_bits_bb(8)
        self.blocks_nlog10_ff_0 = blocks.nlog10_ff(10, 1, 0)
        self.blocks_multiply_xx_cw_pwr = blocks.multiply_vff(1)
        self.blocks_multiply_const_tx = blocks.multiply_const_ff(tx_scale)
        self.blocks_multiply_const_rx = blocks.multiply_const_ff(rx_gain)
        self.blocks_moving_average_xx_0 = blocks.moving_average_ff(240, (1.0/240.0), 4000, 1)
        self.blocks_keep_one_in_n_0 = blocks.keep_one_in_n(gr.sizeof_float*1, 240)
        self.blocks_float_to_char_0 = blocks.float_to_char(1, 1)
        self.band_pass_filter_cw = filter.fir_filter_fff(
            1,
            firdes.band_pass(
                1,
                samp_rate,
                (max(150.0, cw_rx_tone_hz - 250.0)),
                (cw_rx_tone_hz + 250.0),
                150,
                window.WIN_HAMMING,
                6.76))
        self.audio_source_0 = audio.source(48000, audio_device, True)
        self.audio_sink_0 = audio.sink(48000, audio_device, True)


        ##################################################
        # Connections
        ##################################################
        self.msg_connect((self.epy_block_cw_gmsk_audio_tx, 'out'), (self.pdu_pdu_to_tagged_stream_0, 'pdus'))
        self.msg_connect((self.network_socket_pdu_cw_tx, 'pdus'), (self.epy_block_cw_gmsk_audio_tx, 'cw_pdus'))
        self.msg_connect((self.network_socket_pdu_tx, 'pdus'), (self.epy_block_cw_gmsk_audio_tx, 'pdus'))
        self.msg_connect((self.pdu_tagged_stream_to_pdu_0, 'pdus'), (self.network_socket_pdu_rx, 'pdus'))
        self.msg_connect((self.pdu_tagged_stream_to_pdu_cw, 'pdus'), (self.network_socket_pdu_cw, 'pdus'))
        self.connect((self.audio_source_0, 0), (self.blocks_multiply_const_rx, 0))
        self.connect((self.band_pass_filter_cw, 0), (self.blocks_multiply_xx_cw_pwr, 1))
        self.connect((self.band_pass_filter_cw, 0), (self.blocks_multiply_xx_cw_pwr, 0))
        self.connect((self.blocks_float_to_char_0, 0), (self.blocks_stream_to_tagged_stream_cw, 0))
        self.connect((self.blocks_keep_one_in_n_0, 0), (self.blocks_nlog10_ff_0, 0))
        self.connect((self.blocks_moving_average_xx_0, 0), (self.blocks_keep_one_in_n_0, 0))
        self.connect((self.blocks_multiply_const_rx, 0), (self.band_pass_filter_cw, 0))
        self.connect((self.blocks_multiply_const_rx, 0), (self.freq_xlating_gmsk_if, 0))
        self.connect((self.blocks_multiply_const_rx, 0), (self.qtgui_freq_sink_x_0, 0))
        self.connect((self.blocks_multiply_const_tx, 0), (self.audio_sink_0, 0))
        self.connect((self.blocks_multiply_xx_cw_pwr, 0), (self.blocks_moving_average_xx_0, 0))
        self.connect((self.blocks_nlog10_ff_0, 0), (self.blocks_float_to_char_0, 0))
        self.connect((self.blocks_pack_k_bits_bb_0, 0), (self.blocks_stream_to_tagged_stream_0, 0))
        self.connect((self.blocks_stream_to_tagged_stream_0, 0), (self.pdu_tagged_stream_to_pdu_0, 0))
        self.connect((self.blocks_stream_to_tagged_stream_cw, 0), (self.pdu_tagged_stream_to_pdu_cw, 0))
        self.connect((self.dc_blocker_xx_0, 0), (self.low_pass_filter_bb, 0))
        self.connect((self.digital_binary_slicer_fb_0, 0), (self.blocks_pack_k_bits_bb_0, 0))
        self.connect((self.digital_gfsk_demod_0, 0), (self.dc_blocker_xx_0, 0))
        self.connect((self.digital_symbol_sync_xx_0, 0), (self.digital_binary_slicer_fb_0, 0))
        self.connect((self.freq_xlating_gmsk_if, 0), (self.digital_gfsk_demod_0, 0))
        self.connect((self.low_pass_filter_bb, 0), (self.digital_symbol_sync_xx_0, 0))
        self.connect((self.pdu_pdu_to_tagged_stream_0, 0), (self.blocks_multiply_const_tx, 0))


    def closeEvent(self, event):
        self.settings = Qt.QSettings("GNU Radio", "gmsk4800_cw_transceiver_audio")
        self.settings.setValue("geometry", self.saveGeometry())
        self.stop()
        self.wait()

        event.accept()

    def get_audio_device(self):
        return self.audio_device

    def set_audio_device(self, audio_device):
        self.audio_device = audio_device

    def get_cw_rx_tone_hz(self):
        return self.cw_rx_tone_hz

    def set_cw_rx_tone_hz(self, cw_rx_tone_hz):
        self.cw_rx_tone_hz = cw_rx_tone_hz
        self.band_pass_filter_cw.set_taps(firdes.band_pass(1, self.samp_rate, (max(150.0, self.cw_rx_tone_hz - 250.0)), (self.cw_rx_tone_hz + 250.0), 150, window.WIN_HAMMING, 6.76))
        self.epy_block_cw_gmsk_audio_tx.cw_tone_hz = self.cw_rx_tone_hz

    def get_cw_wpm(self):
        return self.cw_wpm

    def set_cw_wpm(self, cw_wpm):
        self.cw_wpm = cw_wpm
        self.epy_block_cw_gmsk_audio_tx.cw_wpm = self.cw_wpm

    def get_samp_rate(self):
        return self.samp_rate

    def set_samp_rate(self, samp_rate):
        self.samp_rate = samp_rate
        self.set_sps(int(self.samp_rate // self.baud_rate))
        self.band_pass_filter_cw.set_taps(firdes.band_pass(1, self.samp_rate, (max(150.0, self.cw_rx_tone_hz - 250.0)), (self.cw_rx_tone_hz + 250.0), 150, window.WIN_HAMMING, 6.76))
        self.digital_gfsk_demod_0.set_gain((self.samp_rate/(2*3.14159265*(self.baud_rate/4.0))))
        self.freq_xlating_gmsk_if.set_taps(firdes.low_pass(1, self.samp_rate, 1000 if self.baud_rate <= 1200 else 2400, 300))
        self.epy_block_cw_gmsk_audio_tx.samp_rate = self.samp_rate
        self.low_pass_filter_bb.set_taps(firdes.low_pass(1, self.samp_rate, 900 if self.baud_rate <= 1200 else 3600, 300 if self.baud_rate <= 1200 else 1200, window.WIN_HAMMING, 6.76))
        self.qtgui_freq_sink_x_0.set_frequency_range(0, self.samp_rate)

    def get_baud_rate(self):
        return self.baud_rate

    def set_baud_rate(self, baud_rate):
        self.baud_rate = baud_rate
        self._baud_rate_callback(self.baud_rate)
        self.set_sps(int(self.samp_rate // self.baud_rate))
        self.digital_gfsk_demod_0.set_gain((self.samp_rate/(2*3.14159265*(self.baud_rate/4.0))))
        self.freq_xlating_gmsk_if.set_taps(firdes.low_pass(1, self.samp_rate, 1000 if self.baud_rate <= 1200 else 2400, 300))
        self.low_pass_filter_bb.set_taps(firdes.low_pass(1, self.samp_rate, 900 if self.baud_rate <= 1200 else 3600, 300 if self.baud_rate <= 1200 else 1200, window.WIN_HAMMING, 6.76))

    def get_tx_scale(self):
        return self.tx_scale

    def set_tx_scale(self, tx_scale):
        self.tx_scale = tx_scale
        self.blocks_multiply_const_tx.set_k(self.tx_scale)

    def get_sps(self):
        return self.sps

    def set_sps(self, sps):
        self.sps = sps
        self.digital_symbol_sync_xx_0.set_sps(self.sps)
        self.epy_block_cw_gmsk_audio_tx.sps = self.sps

    def get_rx_gain(self):
        return self.rx_gain

    def set_rx_gain(self, rx_gain):
        self.rx_gain = rx_gain
        self.blocks_multiply_const_rx.set_k(self.rx_gain)

    def get_gmsk_if_hz(self):
        return self.gmsk_if_hz

    def set_gmsk_if_hz(self, gmsk_if_hz):
        self.gmsk_if_hz = gmsk_if_hz
        self.freq_xlating_gmsk_if.set_center_freq(self.gmsk_if_hz)

    def get_doppler_tx_hz(self):
        return self.doppler_tx_hz

    def set_doppler_tx_hz(self, doppler_tx_hz):
        self.doppler_tx_hz = doppler_tx_hz

    def get_doppler_rx_hz(self):
        return self.doppler_rx_hz

    def set_doppler_rx_hz(self, doppler_rx_hz):
        self.doppler_rx_hz = doppler_rx_hz



def argument_parser():
    description = 'Traditional Transceiver (Icom IC-9100 / IC-9700 / Yaesu / Kenwood) USB/DATA2 Audio GMSK 4800 bps + CW Morse TX/RX Ground Station for OpenBirdsOperation'
    parser = ArgumentParser(description=description)
    parser.add_argument(
        "--audio-device", dest="audio_device", type=str, default='',
        help="Set Audio Device [default=%(default)r]")
    parser.add_argument(
        "--cw-rx-tone-hz", dest="cw_rx_tone_hz", type=eng_float, default=eng_notation.num_to_str(float(700.0)),
        help="Set CW Tone Pitch (Hz) [default=%(default)r]")
    parser.add_argument(
        "--cw-wpm", dest="cw_wpm", type=intx, default=15,
        help="Set CW Speed (WPM) [default=%(default)r]")
    return parser


def main(top_block_cls=gmsk4800_cw_transceiver_audio, options=None):
    if options is None:
        options = argument_parser().parse_args()

    qapp = Qt.QApplication(sys.argv)

    tb = top_block_cls(audio_device=options.audio_device, cw_rx_tone_hz=options.cw_rx_tone_hz, cw_wpm=options.cw_wpm)

    tb.start()

    tb.show()

    def sig_handler(sig=None, frame=None):
        tb.stop()
        tb.wait()

        Qt.QApplication.quit()

    signal.signal(signal.SIGINT, sig_handler)
    signal.signal(signal.SIGTERM, sig_handler)

    timer = Qt.QTimer()
    timer.start(500)
    timer.timeout.connect(lambda: None)

    qapp.exec_()

if __name__ == '__main__':
    main()
