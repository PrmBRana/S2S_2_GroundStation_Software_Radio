# S2S_2_GroundStation_Software_Radio

Slippers2Sat-2 (9NS2S2) Ground Station Software & GNU Radio Flowgraphs (GMSK 4800 bps + CW Morse TX/RX).

## Included Flowgraphs
- `gmsk4800_gr_satellites_pluto.grc` / `.py`: Pluto+ / ADALM-PLUTO TX+RX (GMSK 4800 bps + 15 WPM CW Morse + Loopback Test)
- `gmsk4800_gr_satellites_any_radio_txrx.grc` / `.py`: Universal SoapySDR TX+RX (HackRF, LimeSDR, USRP, BladeRF, etc.)
- `gmsk4800_cw_transceiver_audio.grc` / `.py`: Traditional Transceiver (Icom IC-9100 / IC-9700 / Yaesu / Kenwood) Audio TX+RX
- `detect_radio.py`: Auto-detects Pluto+, SoapySDR, and Icom IC-9100 / Traditional Transceivers
- `Desktop_GS_SOFTWARE-20261101T100316Z-1-001/`: OpenBirdsOperation Ground Station Software (`run_gs_software.sh` / `Run_GS_Windows.bat`)
