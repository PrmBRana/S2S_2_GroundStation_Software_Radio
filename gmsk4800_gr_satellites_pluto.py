#!/usr/bin/env python3
# -*- coding: utf-8 -*-

#
# SPDX-License-Identifier: GPL-3.0
#
# GNU Radio Python Flow Graph
# Title: GMSK 4800 + CW Morse Pluto+ Ground Station (gr-satellites)
# Description: Pluto+ TX+RX GMSK 4800 bps + CW Morse Ground Station with gr-satellites UDP IQ + OpenBirds TCP (TX 435.313 MHz, RX 437.375 MHz)
# GNU Radio version: 3.10.9.2

from PyQt5 import Qt
from gnuradio import qtgui
from PyQt5 import QtCore
from PyQt5.QtCore import QObject, pyqtSlot
from gnuradio import analog
import math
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
from gnuradio import iio
from gnuradio import network
from xmlrpc.server import SimpleXMLRPCServer
import threading
import gmsk4800_gr_satellites_pluto_epy_block_cw_gmsk_tx as epy_block_cw_gmsk_tx  # embedded python block
import sip



class gmsk4800_gr_satellites_pluto(gr.top_block, Qt.QWidget):

    def __init__(self, cw_tone_hz=1000.0, cw_wpm=15, pluto_uri='ip:192.168.2.1'):
        gr.top_block.__init__(self, "GMSK 4800 + CW Morse Pluto+ Ground Station (gr-satellites)", catch_exceptions=True)
        Qt.QWidget.__init__(self)
        self.setWindowTitle("GMSK 4800 + CW Morse Pluto+ Ground Station (gr-satellites)")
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

        self.settings = Qt.QSettings("GNU Radio", "gmsk4800_gr_satellites_pluto")

        try:
            geometry = self.settings.value("geometry")
            if geometry:
                self.restoreGeometry(geometry)
        except BaseException as exc:
            print(f"Qt GUI: Could not restore geometry: {str(exc)}", file=sys.stderr)

        ##################################################
        # Parameters
        ##################################################
        self.cw_tone_hz = cw_tone_hz
        self.cw_wpm = cw_wpm
        self.pluto_uri = pluto_uri

        ##################################################
        # Variables
        ##################################################
        self.resamp_factor = resamp_factor = 20
        self.baud_rate = baud_rate = 4800
        self.baseband_rate = baseband_rate = 48000
        self.tx_scale = tx_scale = 0.9
        self.tx_freq = tx_freq = 435.313e6
        self.tx_atten = tx_atten = 20
        self.sps = sps = int(baseband_rate // baud_rate)
        self.samp_rate = samp_rate = baseband_rate * resamp_factor
        self.rx_gain = rx_gain = 30
        self.rx_freq = rx_freq = 437.375e6
        self.loopback_mode = loopback_mode = False
        self.gr_sat_udp_port = gr_sat_udp_port = 7355
        self.doppler_tx_hz = doppler_tx_hz = 0.0
        self.doppler_rx_hz = doppler_rx_hz = 0.0

        ##################################################
        # Blocks
        ##################################################

        self._tx_scale_range = qtgui.Range(0.1, 1.0, 0.05, 0.9, 200)
        self._tx_scale_win = qtgui.RangeWidget(self._tx_scale_range, self.set_tx_scale, "TX Digital Scale (0.9 = Max Clean)", "counter_slider", float, QtCore.Qt.Horizontal)
        self.top_layout.addWidget(self._tx_scale_win)
        self._tx_atten_range = qtgui.Range(0, 89, 1, 20, 200)
        self._tx_atten_win = qtgui.RangeWidget(self._tx_atten_range, self.set_tx_atten, "TX Attenuation (dB, higher = lower power)", "counter_slider", float, QtCore.Qt.Horizontal)
        self.top_layout.addWidget(self._tx_atten_win)
        self._rx_gain_range = qtgui.Range(0, 71, 1, 30, 200)
        self._rx_gain_win = qtgui.RangeWidget(self._rx_gain_range, self.set_rx_gain, "RX Gain (dB)", "counter_slider", float, QtCore.Qt.Horizontal)
        self.top_layout.addWidget(self._rx_gain_win)
        _loopback_mode_check_box = Qt.QCheckBox("Loopback Test (TX1 = RX1 = 437.375 MHz)")
        self._loopback_mode_choices = {True: True, False: False}
        self._loopback_mode_choices_inv = dict((v,k) for k,v in self._loopback_mode_choices.items())
        self._loopback_mode_callback = lambda i: Qt.QMetaObject.invokeMethod(_loopback_mode_check_box, "setChecked", Qt.Q_ARG("bool", self._loopback_mode_choices_inv[i]))
        self._loopback_mode_callback(self.loopback_mode)
        _loopback_mode_check_box.stateChanged.connect(lambda i: self.set_loopback_mode(self._loopback_mode_choices[bool(i)]))
        self.top_layout.addWidget(_loopback_mode_check_box)
        # Create the options list
        self._baud_rate_options = [4800, 1200]
        # Create the labels list
        self._baud_rate_labels = ['4800 bps (Satellite)', '1200 bps (IC-9100 USB Compatible)']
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
        self.rational_resampler_xxx_0 = filter.rational_resampler_ccc(
                interpolation=resamp_factor,
                decimation=1,
                taps=firdes.low_pass(resamp_factor, samp_rate, 12000, 8000),
                fractional_bw=0)
        self.qtgui_freq_sink_x_0 = qtgui.freq_sink_c(
            1024, #size
            window.WIN_BLACKMAN_hARRIS, #wintype
            (rx_freq + doppler_rx_hz), #fc
            baseband_rate, #bw
            "Downlink RX Spectrum (48 kHz Baseband)", #name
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



        labels = ['Downlink RX', '', '', '', '',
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
        self.pdu_pdu_to_tagged_stream_0 = pdu.pdu_to_tagged_stream(gr.types.complex_t, 'packet_len')
        self.network_udp_sink_gr_sat = network.udp_sink(gr.sizeof_short, 1, '127.0.0.1', gr_sat_udp_port, 0, 1472, False)
        self.network_socket_pdu_tx = network.socket_pdu('TCP_SERVER', '127.0.0.1', '8001', 1024, False)
        self.network_socket_pdu_rx = network.socket_pdu('TCP_SERVER', '127.0.0.1', '8002', 1024, False)
        self.network_socket_pdu_cw_tx = network.socket_pdu('TCP_SERVER', '127.0.0.1', '8004', 1024, True)
        self.network_socket_pdu_cw = network.socket_pdu('TCP_SERVER', '127.0.0.1', '8003', 1024, True)
        self.low_pass_filter_bb = filter.fir_filter_fff(
            1,
            firdes.low_pass(
                1,
                baseband_rate,
                900 if baud_rate <= 1200 else 3600,
                300 if baud_rate <= 1200 else 1200,
                window.WIN_HAMMING,
                6.76))
        self.low_pass_filter_0 = filter.freq_xlating_fir_filter_ccc(resamp_factor, firdes.low_pass(1, samp_rate, 10000, 4000), doppler_rx_hz, samp_rate)
        self.iio_pluto_source_0 = iio.fmcomms2_source_fc32(pluto_uri if pluto_uri else iio.get_pluto_uri(), [True, True], 32768)
        self.iio_pluto_source_0.set_len_tag_key('')
        self.iio_pluto_source_0.set_frequency(int(rx_freq))
        self.iio_pluto_source_0.set_samplerate(int(samp_rate))
        self.iio_pluto_source_0.set_gain_mode(0, 'manual')
        self.iio_pluto_source_0.set_gain(0, rx_gain)
        self.iio_pluto_source_0.set_quadrature(True)
        self.iio_pluto_source_0.set_rfdc(True)
        self.iio_pluto_source_0.set_bbdc(True)
        self.iio_pluto_source_0.set_filter_params('Auto', '', 0, 0)
        self.iio_pluto_sink_0 = iio.fmcomms2_sink_fc32(pluto_uri if pluto_uri else iio.get_pluto_uri(), [True, True], 32768, False)
        self.iio_pluto_sink_0.set_len_tag_key('')
        self.iio_pluto_sink_0.set_bandwidth(200000)
        self.iio_pluto_sink_0.set_frequency(int(rx_freq if loopback_mode else tx_freq))
        self.iio_pluto_sink_0.set_samplerate(int(samp_rate))
        self.iio_pluto_sink_0.set_attenuation(0, tx_atten)
        self.iio_pluto_sink_0.set_filter_params('Auto', '', 0, 0)
        self.epy_block_cw_gmsk_tx = epy_block_cw_gmsk_tx.blk(samp_rate=baseband_rate, sps=sps, cw_wpm=cw_wpm, cw_tone_hz=cw_tone_hz)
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
        self.digital_gfsk_demod_0 = analog.quadrature_demod_cf((baseband_rate/(2*3.14159265*(baud_rate/4.0))))
        self.digital_binary_slicer_fb_0 = digital.binary_slicer_fb()
        self.dc_blocker_xx_0 = filter.dc_blocker_ff(256, True)
        self.blocks_stream_to_tagged_stream_cw = blocks.stream_to_tagged_stream(gr.sizeof_char, 1, 10, "packet_len")
        self.blocks_stream_to_tagged_stream_0 = blocks.stream_to_tagged_stream(gr.sizeof_char, 1, 64, "packet_len")
        self.blocks_rotator_cc_0 = blocks.rotator_cc((2.0 * 3.141592653589793 * doppler_tx_hz / samp_rate), False)
        self.blocks_pack_k_bits_bb_0 = blocks.pack_k_bits_bb(8)
        self.blocks_nlog10_ff_0 = blocks.nlog10_ff(10, 1, 0)
        self.blocks_multiply_const_vxx_0 = blocks.multiply_const_cc(tx_scale)
        self.blocks_moving_average_xx_0 = blocks.moving_average_ff(240, (1.0/240.0), 4000, 1)
        self.blocks_keep_one_in_n_0 = blocks.keep_one_in_n(gr.sizeof_float*1, 240)
        self.blocks_float_to_char_0 = blocks.float_to_char(1, 1)
        self.blocks_complex_to_mag_squared_0 = blocks.complex_to_mag_squared(1)
        self.blocks_complex_to_interleaved_short_0 = blocks.complex_to_interleaved_short(False,32767.0)


        ##################################################
        # Connections
        ##################################################
        self.msg_connect((self.epy_block_cw_gmsk_tx, 'out'), (self.pdu_pdu_to_tagged_stream_0, 'pdus'))
        self.msg_connect((self.network_socket_pdu_cw_tx, 'pdus'), (self.epy_block_cw_gmsk_tx, 'cw_pdus'))
        self.msg_connect((self.network_socket_pdu_tx, 'pdus'), (self.epy_block_cw_gmsk_tx, 'pdus'))
        self.msg_connect((self.pdu_tagged_stream_to_pdu_0, 'pdus'), (self.network_socket_pdu_rx, 'pdus'))
        self.msg_connect((self.pdu_tagged_stream_to_pdu_cw, 'pdus'), (self.network_socket_pdu_cw, 'pdus'))
        self.connect((self.blocks_complex_to_interleaved_short_0, 0), (self.network_udp_sink_gr_sat, 0))
        self.connect((self.blocks_complex_to_mag_squared_0, 0), (self.blocks_moving_average_xx_0, 0))
        self.connect((self.blocks_float_to_char_0, 0), (self.blocks_stream_to_tagged_stream_cw, 0))
        self.connect((self.blocks_keep_one_in_n_0, 0), (self.blocks_nlog10_ff_0, 0))
        self.connect((self.blocks_moving_average_xx_0, 0), (self.blocks_keep_one_in_n_0, 0))
        self.connect((self.blocks_multiply_const_vxx_0, 0), (self.iio_pluto_sink_0, 0))
        self.connect((self.blocks_nlog10_ff_0, 0), (self.blocks_float_to_char_0, 0))
        self.connect((self.blocks_pack_k_bits_bb_0, 0), (self.blocks_stream_to_tagged_stream_0, 0))
        self.connect((self.blocks_rotator_cc_0, 0), (self.blocks_multiply_const_vxx_0, 0))
        self.connect((self.blocks_stream_to_tagged_stream_0, 0), (self.pdu_tagged_stream_to_pdu_0, 0))
        self.connect((self.blocks_stream_to_tagged_stream_cw, 0), (self.pdu_tagged_stream_to_pdu_cw, 0))
        self.connect((self.dc_blocker_xx_0, 0), (self.low_pass_filter_bb, 0))
        self.connect((self.digital_binary_slicer_fb_0, 0), (self.blocks_pack_k_bits_bb_0, 0))
        self.connect((self.digital_gfsk_demod_0, 0), (self.dc_blocker_xx_0, 0))
        self.connect((self.digital_symbol_sync_xx_0, 0), (self.digital_binary_slicer_fb_0, 0))
        self.connect((self.iio_pluto_source_0, 0), (self.low_pass_filter_0, 0))
        self.connect((self.low_pass_filter_0, 0), (self.blocks_complex_to_interleaved_short_0, 0))
        self.connect((self.low_pass_filter_0, 0), (self.blocks_complex_to_mag_squared_0, 0))
        self.connect((self.low_pass_filter_0, 0), (self.digital_gfsk_demod_0, 0))
        self.connect((self.low_pass_filter_0, 0), (self.qtgui_freq_sink_x_0, 0))
        self.connect((self.low_pass_filter_bb, 0), (self.digital_symbol_sync_xx_0, 0))
        self.connect((self.pdu_pdu_to_tagged_stream_0, 0), (self.rational_resampler_xxx_0, 0))
        self.connect((self.rational_resampler_xxx_0, 0), (self.blocks_rotator_cc_0, 0))


    def closeEvent(self, event):
        self.settings = Qt.QSettings("GNU Radio", "gmsk4800_gr_satellites_pluto")
        self.settings.setValue("geometry", self.saveGeometry())
        self.stop()
        self.wait()

        event.accept()

    def get_cw_tone_hz(self):
        return self.cw_tone_hz

    def set_cw_tone_hz(self, cw_tone_hz):
        self.cw_tone_hz = cw_tone_hz
        self.epy_block_cw_gmsk_tx.cw_tone_hz = self.cw_tone_hz

    def get_cw_wpm(self):
        return self.cw_wpm

    def set_cw_wpm(self, cw_wpm):
        self.cw_wpm = cw_wpm
        self.epy_block_cw_gmsk_tx.cw_wpm = self.cw_wpm

    def get_pluto_uri(self):
        return self.pluto_uri

    def set_pluto_uri(self, pluto_uri):
        self.pluto_uri = pluto_uri

    def get_resamp_factor(self):
        return self.resamp_factor

    def set_resamp_factor(self, resamp_factor):
        self.resamp_factor = resamp_factor
        self.set_samp_rate(self.baseband_rate * self.resamp_factor)
        self.rational_resampler_xxx_0.set_taps(firdes.low_pass(self.resamp_factor, self.samp_rate, 12000, 8000))

    def get_baud_rate(self):
        return self.baud_rate

    def set_baud_rate(self, baud_rate):
        self.baud_rate = baud_rate
        self._baud_rate_callback(self.baud_rate)
        self.set_sps(int(self.baseband_rate // self.baud_rate))
        self.digital_gfsk_demod_0.set_gain((self.baseband_rate/(2*3.14159265*(self.baud_rate/4.0))))
        self.low_pass_filter_bb.set_taps(firdes.low_pass(1, self.baseband_rate, 900 if self.baud_rate <= 1200 else 3600, 300 if self.baud_rate <= 1200 else 1200, window.WIN_HAMMING, 6.76))

    def get_baseband_rate(self):
        return self.baseband_rate

    def set_baseband_rate(self, baseband_rate):
        self.baseband_rate = baseband_rate
        self.set_samp_rate(self.baseband_rate * self.resamp_factor)
        self.set_sps(int(self.baseband_rate // self.baud_rate))
        self.digital_gfsk_demod_0.set_gain((self.baseband_rate/(2*3.14159265*(self.baud_rate/4.0))))
        self.epy_block_cw_gmsk_tx.samp_rate = self.baseband_rate
        self.low_pass_filter_bb.set_taps(firdes.low_pass(1, self.baseband_rate, 900 if self.baud_rate <= 1200 else 3600, 300 if self.baud_rate <= 1200 else 1200, window.WIN_HAMMING, 6.76))
        self.qtgui_freq_sink_x_0.set_frequency_range((self.rx_freq + self.doppler_rx_hz), self.baseband_rate)

    def get_tx_scale(self):
        return self.tx_scale

    def set_tx_scale(self, tx_scale):
        self.tx_scale = tx_scale
        self.blocks_multiply_const_vxx_0.set_k(self.tx_scale)

    def get_tx_freq(self):
        return self.tx_freq

    def set_tx_freq(self, tx_freq):
        self.tx_freq = tx_freq
        self.iio_pluto_sink_0.set_frequency(int(self.rx_freq if self.loopback_mode else self.tx_freq))

    def get_tx_atten(self):
        return self.tx_atten

    def set_tx_atten(self, tx_atten):
        self.tx_atten = tx_atten
        self.iio_pluto_sink_0.set_attenuation(0,self.tx_atten)

    def get_sps(self):
        return self.sps

    def set_sps(self, sps):
        self.sps = sps
        self.epy_block_cw_gmsk_tx.sps = self.sps
        self.digital_symbol_sync_xx_0.set_sps(self.sps)

    def get_samp_rate(self):
        return self.samp_rate

    def set_samp_rate(self, samp_rate):
        self.samp_rate = samp_rate
        self.blocks_rotator_cc_0.set_phase_inc((2.0 * 3.141592653589793 * self.doppler_tx_hz / self.samp_rate))
        self.iio_pluto_sink_0.set_samplerate(int(self.samp_rate))
        self.iio_pluto_source_0.set_samplerate(int(self.samp_rate))
        self.low_pass_filter_0.set_taps(firdes.low_pass(1, self.samp_rate, 10000, 4000))
        self.rational_resampler_xxx_0.set_taps(firdes.low_pass(self.resamp_factor, self.samp_rate, 12000, 8000))

    def get_rx_gain(self):
        return self.rx_gain

    def set_rx_gain(self, rx_gain):
        self.rx_gain = rx_gain
        self.iio_pluto_source_0.set_gain(0, self.rx_gain)

    def get_rx_freq(self):
        return self.rx_freq

    def set_rx_freq(self, rx_freq):
        self.rx_freq = rx_freq
        self.iio_pluto_sink_0.set_frequency(int(self.rx_freq if self.loopback_mode else self.tx_freq))
        self.iio_pluto_source_0.set_frequency(int(self.rx_freq))
        self.qtgui_freq_sink_x_0.set_frequency_range((self.rx_freq + self.doppler_rx_hz), self.baseband_rate)

    def get_loopback_mode(self):
        return self.loopback_mode

    def set_loopback_mode(self, loopback_mode):
        self.loopback_mode = loopback_mode
        self._loopback_mode_callback(self.loopback_mode)
        self.iio_pluto_sink_0.set_frequency(int(self.rx_freq if self.loopback_mode else self.tx_freq))

    def get_gr_sat_udp_port(self):
        return self.gr_sat_udp_port

    def set_gr_sat_udp_port(self, gr_sat_udp_port):
        self.gr_sat_udp_port = gr_sat_udp_port

    def get_doppler_tx_hz(self):
        return self.doppler_tx_hz

    def set_doppler_tx_hz(self, doppler_tx_hz):
        self.doppler_tx_hz = doppler_tx_hz
        self.blocks_rotator_cc_0.set_phase_inc((2.0 * 3.141592653589793 * self.doppler_tx_hz / self.samp_rate))

    def get_doppler_rx_hz(self):
        return self.doppler_rx_hz

    def set_doppler_rx_hz(self, doppler_rx_hz):
        self.doppler_rx_hz = doppler_rx_hz
        self.low_pass_filter_0.set_center_freq(self.doppler_rx_hz)
        self.qtgui_freq_sink_x_0.set_frequency_range((self.rx_freq + self.doppler_rx_hz), self.baseband_rate)



def argument_parser():
    description = 'Pluto+ TX+RX GMSK 4800 bps + CW Morse Ground Station with gr-satellites UDP IQ + OpenBirds TCP (TX 435.313 MHz, RX 437.375 MHz)'
    parser = ArgumentParser(description=description)
    parser.add_argument(
        "--cw-tone-hz", dest="cw_tone_hz", type=eng_float, default=eng_notation.num_to_str(float(1000.0)),
        help="Set CW Tone Offset (Hz) [default=%(default)r]")
    parser.add_argument(
        "--cw-wpm", dest="cw_wpm", type=intx, default=15,
        help="Set CW Speed (WPM) [default=%(default)r]")
    parser.add_argument(
        "--pluto-uri", dest="pluto_uri", type=str, default='ip:192.168.2.1',
        help="Set Pluto URI [default=%(default)r]")
    return parser


def main(top_block_cls=gmsk4800_gr_satellites_pluto, options=None):
    if options is None:
        options = argument_parser().parse_args()

    qapp = Qt.QApplication(sys.argv)

    tb = top_block_cls(cw_tone_hz=options.cw_tone_hz, cw_wpm=options.cw_wpm, pluto_uri=options.pluto_uri)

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
