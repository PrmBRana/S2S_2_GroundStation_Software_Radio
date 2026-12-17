#!/usr/bin/env python3
# -*- coding: utf-8 -*-

#
# SPDX-License-Identifier: GPL-3.0
#
# GNU Radio Python Flow Graph
# Title: GMSK 4800 AX.25 G3RUH TX/RX (IC-9100 FM-D / USB)
# Description: Standalone GNU Radio GMSK 4800 bps AX.25 G3RUH TX & RX for Icom IC-9100 (FM-D Baseband recommended, or Wideband USB IF)
# GNU Radio version: 3.10.9.2

from PyQt5 import Qt
from gnuradio import qtgui
from PyQt5 import QtCore
from PyQt5.QtCore import QObject, pyqtSlot
from gnuradio import analog
import math
from gnuradio import audio
from gnuradio import blocks
import pmt
from gnuradio import blocks, gr
from gnuradio import digital
from gnuradio import filter
from gnuradio import eng_notation
from gnuradio.filter import firdes
from gnuradio import gr
from gnuradio.fft import window
import sys
import signal
from PyQt5 import Qt
from argparse import ArgumentParser
from gnuradio.eng_arg import eng_float, intx
from gnuradio import gr, pdu
import gmsk4800_ax25_g3ruh_ic9100_epy_block_ax25_rx as epy_block_ax25_rx  # embedded python block
import gmsk4800_ax25_g3ruh_ic9100_epy_block_ax25_tx as epy_block_ax25_tx  # embedded python block
import sip



class gmsk4800_ax25_g3ruh_ic9100(gr.top_block, Qt.QWidget):

    def __init__(self, audio_device='plughw:CARD=CODEC,DEV=0'):
        gr.top_block.__init__(self, "GMSK 4800 AX.25 G3RUH TX/RX (IC-9100 FM-D / USB)", catch_exceptions=True)
        Qt.QWidget.__init__(self)
        self.setWindowTitle("GMSK 4800 AX.25 G3RUH TX/RX (IC-9100 FM-D / USB)")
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

        self.settings = Qt.QSettings("GNU Radio", "gmsk4800_ax25_g3ruh_ic9100")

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

        ##################################################
        # Variables
        ##################################################
        self.samp_rate = samp_rate = 48000
        self.baud_rate = baud_rate = 1200
        self.tx_message = tx_message = 'HELLO 9NS2S2 GMSK 4800 G3RUH'
        self.tx_gain = tx_gain = 0.35
        self.tx_enable = tx_enable = False
        self.sps = sps = int(samp_rate // baud_rate)
        self.rx_gain = rx_gain = 1.0
        self.radio_mode = radio_mode = 0
        self.gmsk_if_hz = gmsk_if_hz = 1800
        self.fm_deemph_eq = fm_deemph_eq = True

        ##################################################
        # Blocks
        ##################################################

        self._tx_message_tool_bar = Qt.QToolBar(self)
        self._tx_message_tool_bar.addWidget(Qt.QLabel("TX AX.25 Message" + ": "))
        self._tx_message_line_edit = Qt.QLineEdit(str(self.tx_message))
        self._tx_message_tool_bar.addWidget(self._tx_message_line_edit)
        self._tx_message_line_edit.editingFinished.connect(
            lambda: self.set_tx_message(str(str(self._tx_message_line_edit.text()))))
        self.top_layout.addWidget(self._tx_message_tool_bar)
        self._tx_gain_range = qtgui.Range(0.05, 0.9, 0.05, 0.35, 200)
        self._tx_gain_win = qtgui.RangeWidget(self._tx_gain_range, self.set_tx_gain, "TX Audio Level", "counter_slider", float, QtCore.Qt.Horizontal)
        self.top_layout.addWidget(self._tx_gain_win)
        _tx_enable_check_box = Qt.QCheckBox("Enable Periodic TX (every 3s)")
        self._tx_enable_choices = {True: True, False: False}
        self._tx_enable_choices_inv = dict((v,k) for k,v in self._tx_enable_choices.items())
        self._tx_enable_callback = lambda i: Qt.QMetaObject.invokeMethod(_tx_enable_check_box, "setChecked", Qt.Q_ARG("bool", self._tx_enable_choices_inv[i]))
        self._tx_enable_callback(self.tx_enable)
        _tx_enable_check_box.stateChanged.connect(lambda i: self.set_tx_enable(self._tx_enable_choices[bool(i)]))
        self.top_layout.addWidget(_tx_enable_check_box)
        self._rx_gain_range = qtgui.Range(0.1, 10.0, 0.1, 1.0, 200)
        self._rx_gain_win = qtgui.RangeWidget(self._rx_gain_range, self.set_rx_gain, "RX Audio Gain", "counter_slider", float, QtCore.Qt.Horizontal)
        self.top_layout.addWidget(self._rx_gain_win)
        # Create the options list
        self._radio_mode_options = [0, 1]
        # Create the labels list
        self._radio_mode_labels = ['FM-D / FM Baseband (IC-9100 @ 437.375 MHz)', 'USB Wideband IF (>=4.5 kHz filter)']
        # Create the combo box
        # Create the radio buttons
        self._radio_mode_group_box = Qt.QGroupBox("Radio Mode" + ": ")
        self._radio_mode_box = Qt.QHBoxLayout()
        class variable_chooser_button_group(Qt.QButtonGroup):
            def __init__(self, parent=None):
                Qt.QButtonGroup.__init__(self, parent)
            @pyqtSlot(int)
            def updateButtonChecked(self, button_id):
                self.button(button_id).setChecked(True)
        self._radio_mode_button_group = variable_chooser_button_group()
        self._radio_mode_group_box.setLayout(self._radio_mode_box)
        for i, _label in enumerate(self._radio_mode_labels):
            radio_button = Qt.QRadioButton(_label)
            self._radio_mode_box.addWidget(radio_button)
            self._radio_mode_button_group.addButton(radio_button, i)
        self._radio_mode_callback = lambda i: Qt.QMetaObject.invokeMethod(self._radio_mode_button_group, "updateButtonChecked", Qt.Q_ARG("int", self._radio_mode_options.index(i)))
        self._radio_mode_callback(self.radio_mode)
        self._radio_mode_button_group.buttonClicked[int].connect(
            lambda i: self.set_radio_mode(self._radio_mode_options[i]))
        self.top_layout.addWidget(self._radio_mode_group_box)
        self._gmsk_if_hz_range = qtgui.Range(800, 3000, 50, 1800, 200)
        self._gmsk_if_hz_win = qtgui.RangeWidget(self._gmsk_if_hz_range, self.set_gmsk_if_hz, "USB IF Center (Hz)", "counter_slider", float, QtCore.Qt.Horizontal)
        self.top_layout.addWidget(self._gmsk_if_hz_win)
        _fm_deemph_eq_check_box = Qt.QCheckBox("IC-9100 USB FM De-Emphasis EQ")
        self._fm_deemph_eq_choices = {True: True, False: False}
        self._fm_deemph_eq_choices_inv = dict((v,k) for k,v in self._fm_deemph_eq_choices.items())
        self._fm_deemph_eq_callback = lambda i: Qt.QMetaObject.invokeMethod(_fm_deemph_eq_check_box, "setChecked", Qt.Q_ARG("bool", self._fm_deemph_eq_choices_inv[i]))
        self._fm_deemph_eq_callback(self.fm_deemph_eq)
        _fm_deemph_eq_check_box.stateChanged.connect(lambda i: self.set_fm_deemph_eq(self._fm_deemph_eq_choices[bool(i)]))
        self.top_layout.addWidget(_fm_deemph_eq_check_box)
        # Create the options list
        self._baud_rate_options = [1200, 4800]
        # Create the labels list
        self._baud_rate_labels = ['1200 bps (IC-9100 USB Cable OK)', '4800 bps (DATA2 / Wideband)']
        # Create the combo box
        # Create the radio buttons
        self._baud_rate_group_box = Qt.QGroupBox("Baud Rate (bps)" + ": ")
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
        self.qtgui_freq_sink_rx = qtgui.freq_sink_f(
            1024, #size
            window.WIN_BLACKMAN_hARRIS, #wintype
            0, #fc
            samp_rate, #bw
            "IC-9100 RX Audio Spectrum", #name
            1,
            None # parent
        )
        self.qtgui_freq_sink_rx.set_update_time(0.10)
        self.qtgui_freq_sink_rx.set_y_axis((-120), 10)
        self.qtgui_freq_sink_rx.set_y_label('Relative Gain', 'dB')
        self.qtgui_freq_sink_rx.set_trigger_mode(qtgui.TRIG_MODE_FREE, 0.0, 0, "")
        self.qtgui_freq_sink_rx.enable_autoscale(False)
        self.qtgui_freq_sink_rx.enable_grid(True)
        self.qtgui_freq_sink_rx.set_fft_average(0.2)
        self.qtgui_freq_sink_rx.enable_axis_labels(True)
        self.qtgui_freq_sink_rx.enable_control_panel(False)
        self.qtgui_freq_sink_rx.set_fft_window_normalized(False)


        self.qtgui_freq_sink_rx.set_plot_pos_half(not True)

        labels = ['IC-9100 Audio RX', '', '', '', '',
            '', '', '', '', '']
        widths = [1, 1, 1, 1, 1,
            1, 1, 1, 1, 1]
        colors = ["blue", "red", "green", "black", "cyan",
            "magenta", "yellow", "dark red", "dark green", "dark blue"]
        alphas = [1.0, 1.0, 1.0, 1.0, 1.0,
            1.0, 1.0, 1.0, 1.0, 1.0]

        for i in range(1):
            if len(labels[i]) == 0:
                self.qtgui_freq_sink_rx.set_line_label(i, "Data {0}".format(i))
            else:
                self.qtgui_freq_sink_rx.set_line_label(i, labels[i])
            self.qtgui_freq_sink_rx.set_line_width(i, widths[i])
            self.qtgui_freq_sink_rx.set_line_color(i, colors[i])
            self.qtgui_freq_sink_rx.set_line_alpha(i, alphas[i])

        self._qtgui_freq_sink_rx_win = sip.wrapinstance(self.qtgui_freq_sink_rx.qwidget(), Qt.QWidget)
        self.top_layout.addWidget(self._qtgui_freq_sink_rx_win)
        self.pdu_pdu_to_tagged_stream_tx = pdu.pdu_to_tagged_stream(gr.types.float_t, 'packet_len')
        self.low_pass_filter_bb = filter.fir_filter_fff(
            1,
            firdes.low_pass(
                1,
                samp_rate,
                900 if baud_rate <= 1200 else 3000,
                300 if baud_rate <= 1200 else 800,
                window.WIN_HAMMING,
                6.76))
        self.freq_xlating_gmsk_if = filter.freq_xlating_fir_filter_fcc(1, firdes.low_pass(1.0, samp_rate, 1000 if baud_rate <= 1200 else 2400, 300), gmsk_if_hz, samp_rate)
        self.fir_filter_deemph_eq = filter.fir_filter_fff(1, [22.2, -21.2] if (fm_deemph_eq and radio_mode == 0) else [1.0])
        self.fir_filter_deemph_eq.declare_sample_delay(0)
        self.epy_block_ax25_tx = epy_block_ax25_tx.blk(samp_rate=samp_rate, sps=sps, radio_mode=radio_mode, if_freq=gmsk_if_hz, tx_enable=tx_enable, tx_message=tx_message, src_call='9N1GS', dst_call='9NS2S2')
        self.epy_block_ax25_rx = epy_block_ax25_rx.blk()
        self.digital_symbol_sync_xx_0 = digital.symbol_sync_ff(
            digital.TED_ZERO_CROSSING,
            sps,
            0.045,
            1.0,
            1.0,
            0.5,
            1,
            digital.constellation_bpsk().base(),
            digital.IR_MMSE_8TAP,
            128,
            [])
        self.digital_binary_slicer_fb_0 = digital.binary_slicer_fb()
        self.dc_blocker_xx_0 = filter.dc_blocker_ff(256, True)
        self.blocks_selector_rx_mode = blocks.selector(gr.sizeof_float*1,radio_mode,0)
        self.blocks_selector_rx_mode.set_enabled(True)
        self.blocks_multiply_const_tx = blocks.multiply_const_ff(tx_gain, 1)
        self.blocks_multiply_const_rx = blocks.multiply_const_ff(rx_gain, 1)
        self.blocks_message_strobe_tx = blocks.message_strobe(pmt.intern("TICK"), 3000)
        self.blocks_message_debug_0 = blocks.message_debug(True, gr.log_levels.info)
        self.audio_source_0 = audio.source(48000, audio_device, True)
        self.audio_sink_0 = audio.sink(48000, audio_device, True)
        self.analog_quadrature_demod_0 = analog.quadrature_demod_cf((samp_rate/(2*math.pi*(baud_rate/4.0))))


        ##################################################
        # Connections
        ##################################################
        self.msg_connect((self.blocks_message_strobe_tx, 'strobe'), (self.epy_block_ax25_tx, 'trig'))
        self.msg_connect((self.epy_block_ax25_rx, 'out'), (self.blocks_message_debug_0, 'print'))
        self.msg_connect((self.epy_block_ax25_tx, 'out'), (self.pdu_pdu_to_tagged_stream_tx, 'pdus'))
        self.connect((self.analog_quadrature_demod_0, 0), (self.blocks_selector_rx_mode, 1))
        self.connect((self.audio_source_0, 0), (self.blocks_multiply_const_rx, 0))
        self.connect((self.blocks_multiply_const_rx, 0), (self.blocks_selector_rx_mode, 0))
        self.connect((self.blocks_multiply_const_rx, 0), (self.freq_xlating_gmsk_if, 0))
        self.connect((self.blocks_multiply_const_rx, 0), (self.qtgui_freq_sink_rx, 0))
        self.connect((self.blocks_multiply_const_tx, 0), (self.audio_sink_0, 0))
        self.connect((self.blocks_selector_rx_mode, 0), (self.fir_filter_deemph_eq, 0))
        self.connect((self.dc_blocker_xx_0, 0), (self.low_pass_filter_bb, 0))
        self.connect((self.digital_binary_slicer_fb_0, 0), (self.epy_block_ax25_rx, 0))
        self.connect((self.digital_symbol_sync_xx_0, 0), (self.digital_binary_slicer_fb_0, 0))
        self.connect((self.fir_filter_deemph_eq, 0), (self.dc_blocker_xx_0, 0))
        self.connect((self.freq_xlating_gmsk_if, 0), (self.analog_quadrature_demod_0, 0))
        self.connect((self.low_pass_filter_bb, 0), (self.digital_symbol_sync_xx_0, 0))
        self.connect((self.pdu_pdu_to_tagged_stream_tx, 0), (self.blocks_multiply_const_tx, 0))


    def closeEvent(self, event):
        self.settings = Qt.QSettings("GNU Radio", "gmsk4800_ax25_g3ruh_ic9100")
        self.settings.setValue("geometry", self.saveGeometry())
        self.stop()
        self.wait()

        event.accept()

    def get_audio_device(self):
        return self.audio_device

    def set_audio_device(self, audio_device):
        self.audio_device = audio_device

    def get_samp_rate(self):
        return self.samp_rate

    def set_samp_rate(self, samp_rate):
        self.samp_rate = samp_rate
        self.set_sps(int(self.samp_rate // self.baud_rate))
        self.qtgui_freq_sink_rx.set_frequency_range(0, self.samp_rate)
        self.freq_xlating_gmsk_if.set_taps(firdes.low_pass(1.0, self.samp_rate, 1000 if self.baud_rate <= 1200 else 2400, 300))
        self.analog_quadrature_demod_0.set_gain((self.samp_rate/(2*math.pi*(self.baud_rate/4.0))))
        self.low_pass_filter_bb.set_taps(firdes.low_pass(1, self.samp_rate, 900 if self.baud_rate <= 1200 else 3000, 300 if self.baud_rate <= 1200 else 800, window.WIN_HAMMING, 6.76))
        self.epy_block_ax25_tx.samp_rate = self.samp_rate

    def get_baud_rate(self):
        return self.baud_rate

    def set_baud_rate(self, baud_rate):
        self.baud_rate = baud_rate
        self._baud_rate_callback(self.baud_rate)
        self.set_sps(int(self.samp_rate // self.baud_rate))
        self.freq_xlating_gmsk_if.set_taps(firdes.low_pass(1.0, self.samp_rate, 1000 if self.baud_rate <= 1200 else 2400, 300))
        self.analog_quadrature_demod_0.set_gain((self.samp_rate/(2*math.pi*(self.baud_rate/4.0))))
        self.low_pass_filter_bb.set_taps(firdes.low_pass(1, self.samp_rate, 900 if self.baud_rate <= 1200 else 3000, 300 if self.baud_rate <= 1200 else 800, window.WIN_HAMMING, 6.76))

    def get_tx_message(self):
        return self.tx_message

    def set_tx_message(self, tx_message):
        self.tx_message = tx_message
        Qt.QMetaObject.invokeMethod(self._tx_message_line_edit, "setText", Qt.Q_ARG("QString", str(self.tx_message)))
        self.epy_block_ax25_tx.tx_message = self.tx_message

    def get_tx_gain(self):
        return self.tx_gain

    def set_tx_gain(self, tx_gain):
        self.tx_gain = tx_gain
        self.blocks_multiply_const_tx.set_k(self.tx_gain)

    def get_tx_enable(self):
        return self.tx_enable

    def set_tx_enable(self, tx_enable):
        self.tx_enable = tx_enable
        self._tx_enable_callback(self.tx_enable)
        self.epy_block_ax25_tx.tx_enable = self.tx_enable

    def get_sps(self):
        return self.sps

    def set_sps(self, sps):
        self.sps = sps
        self.digital_symbol_sync_xx_0.set_sps(self.sps)
        self.epy_block_ax25_tx.sps = self.sps

    def get_rx_gain(self):
        return self.rx_gain

    def set_rx_gain(self, rx_gain):
        self.rx_gain = rx_gain
        self.blocks_multiply_const_rx.set_k(self.rx_gain)

    def get_radio_mode(self):
        return self.radio_mode

    def set_radio_mode(self, radio_mode):
        self.radio_mode = radio_mode
        self._radio_mode_callback(self.radio_mode)
        self.blocks_selector_rx_mode.set_input_index(self.radio_mode)
        self.fir_filter_deemph_eq.set_taps([22.2, -21.2] if (self.fm_deemph_eq and self.radio_mode == 0) else [1.0])
        self.epy_block_ax25_tx.radio_mode = self.radio_mode

    def get_gmsk_if_hz(self):
        return self.gmsk_if_hz

    def set_gmsk_if_hz(self, gmsk_if_hz):
        self.gmsk_if_hz = gmsk_if_hz
        self.freq_xlating_gmsk_if.set_center_freq(self.gmsk_if_hz)
        self.epy_block_ax25_tx.if_freq = self.gmsk_if_hz

    def get_fm_deemph_eq(self):
        return self.fm_deemph_eq

    def set_fm_deemph_eq(self, fm_deemph_eq):
        self.fm_deemph_eq = fm_deemph_eq
        self._fm_deemph_eq_callback(self.fm_deemph_eq)
        self.fir_filter_deemph_eq.set_taps([22.2, -21.2] if (self.fm_deemph_eq and self.radio_mode == 0) else [1.0])



def argument_parser():
    description = 'Standalone GNU Radio GMSK 4800 bps AX.25 G3RUH TX & RX for Icom IC-9100 (FM-D Baseband recommended, or Wideband USB IF)'
    parser = ArgumentParser(description=description)
    parser.add_argument(
        "--audio-device", dest="audio_device", type=str, default='plughw:CARD=CODEC,DEV=0',
        help="Set Audio Device [default=%(default)r]")
    return parser


def main(top_block_cls=gmsk4800_ax25_g3ruh_ic9100, options=None):
    if options is None:
        options = argument_parser().parse_args()

    qapp = Qt.QApplication(sys.argv)

    tb = top_block_cls(audio_device=options.audio_device)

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
