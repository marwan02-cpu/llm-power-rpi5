"""
prom_exporter.py
────────────────
Prometheus exporter for RPI 5 PMIC power rails.

Does NOT call vcgencmd itself — main.py feeds readings in via update().
"""

import re

from prometheus_client import start_http_server, Gauge

PROMETHEUS_PORT = 8000

# Metric definitions
pmic_voltage = Gauge("rpi_pmic_voltage_volts", "PMIC rail voltage (V)", ["rail"])
pmic_current = Gauge("rpi_pmic_current_amps",  "PMIC rail current (A)", ["rail"])
pmic_power   = Gauge("rpi_pmic_power_watts",   "PMIC rail power (W)",   ["rail"])
pmic_total_power = Gauge("rpi_pmic_total_power_watts", "Total PMIC power across all rails (W)")

# Matches lines like:  3V7_WL_SW_A current(0)=0.10149670A
_CURRENT_RE = re.compile(r'(\w+)_A\s+current\(\d+\)=([0-9]\.[0-9]+)A')
# Matches lines like:  3V7_WL_SW_V volt(8)=3.55501500V
_VOLTAGE_RE = re.compile(r'(\w+)_V\s+volt\(\d+\)=([0-9]\.[0-9]+)V')

# Public API
def start():
    start_http_server(PROMETHEUS_PORT)
    print(f"[prom_exporter] Listening on port {PROMETHEUS_PORT}")

def update(raw: str):
    """Push a raw vcgencmd pmic_read_adc string into the Prometheus gauges."""
    volts = {rail: float(v) for rail, v in _VOLTAGE_RE.findall(raw)}
    amps  = {rail: float(a) for rail, a in _CURRENT_RE.findall(raw)}

    for rail, v in volts.items():
        pmic_voltage.labels(rail=rail).set(v)

    for rail, a in amps.items():
        pmic_current.labels(rail=rail).set(a)

    total = 0.0
    for rail in amps:
        if rail in volts:
            watts = volts[rail] * amps[rail]
            pmic_power.labels(rail=rail).set(watts)
            total += watts

    pmic_total_power.set(total)