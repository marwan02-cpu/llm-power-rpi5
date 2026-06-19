# LLM Power Profiler (Raspberry Pi 5)

Measures the **power consumption** of a Raspberry Pi 5 while it runs a local
multimodal LLM (Gemma 3 via [Ollama](https://ollama.com)) on a set of images.

For each image, the tool:

1. Runs Gemma 3 inference (asking a fixed set of questions about the image).
2. Samples the Pi's on-board PMIC power rails (`vcgencmd pmic_read_adc`) at
   ~14 Hz while inference is running.
3. Records token statistics (total tokens, tokens/sec, time-to-first-token).
4. Exposes live power metrics to **Prometheus**, and optionally signals an
   external recorder running on another machine (e.g. a MacBook).
5. Saves raw per-image power + token logs to text files, which must be
   converted to CSV / JSON for analysis.

---

## Architecture

![Power Consumption Profiler Architecture](Thesis-Architecture-Implementation.png)

| File | Purpose |
|------|---------|
| `profiler/main.py` | Main profiler. Runs inference + samples power per image. |
| `profiler/prom_exporter.py` | Prometheus exporter (port `8000`). Fed by `main.py`. |
| `profiler/web_socket_connector.py` | Notifies an external recorder over HTTP (`/start`, `/stop`). |
| `llm_inference.py` | Minimal standalone single-image inference (with a socket client). |
| `convert_to_csv.py` | Parses raw `.txt` logs into CSV + summary JSON. |
| `extract_tokens.py` | Appends the reconstructed model response to each raw `.txt` log. |

---

## Requirements

**Hardware**
- Raspberry Pi 5 (the PMIC sampling relies on `vcgencmd pmic_read_adc`, which is
  Pi-5 specific).
- [IoT-based Power Meter](https://us.shelly.com/products/shelly-plug-us-gen4-black-copy?variant=54095195963733) → Provides the Raspberry Pi 5 power consumption
- [Plug-based Power Meter](https://www.amazon.ca/dp/B09BQNYMMM?ref=ppx_yo2ov_dt_b_fed_asin_title&th=1) → Redundant way to confirm power of IoT-based power meter

**System**
- Raspberry Pi OS (provides `vcgencmd`).
- [Ollama](https://ollama.com) installed and running, with the `gemma3` model:
  ```bash
  curl -fsSL https://ollama.com/install.sh | sh
  ollama pull gemma3
  ```

**Python**
- Python 3.9+
- Install dependencies:
  ```bash
  python3 -m venv .venv
  source .venv/bin/activate
  pip install -r requirements.txt
  ```

---

## Running the profiler

All commands below assume the virtualenv is active and Ollama is running.

### 1. Profile a single image
```bash
cd profiler
python main.py /path/to/image.jpg
```

### 2. Profile a batch of images
Place your images in a folder named `images` **next to** the repo
directory (i.e. `../images` relative to `profiler/`), then run:
```bash
cd profiler
python main.py
```
This picks up to 1000 random images and processes them one by one. Images that
already have a `raw_data_<name>.txt` output are skipped, so the batch is
resumable. Press `Ctrl+C` to stop early.

**Output:** raw logs are written to `profiler/data/raw_data_<image>.txt`.

### 3. View live power metrics
While `main.py` runs, Prometheus metrics are served at:
```
http://<pi-ip>:8000/metrics
```
Exposed gauges include per-rail voltage/current/power and
`rpi_pmic_total_power_watts`. Point a Prometheus server at this endpoint to
scrape and graph it.

The Prometheus server scraping this endpoint can run on a **separate computer**
or directly on the Raspberry Pi itself. The exporter simply publishes metrics
over HTTP, so either layout works. In this project (see the
[Architecture](#architecture) diagram above), Prometheus was running on a
**different computer** from the Pi being profiled, scraping the Pi's
`:8000/metrics` endpoint over the network.

To get **real-time visuals**, **Grafana Cloud** must also be configured and
routed with Prometheus: point Grafana Cloud at the Prometheus instance as a data
source (or have Prometheus remote-write its scraped metrics to Grafana Cloud) so
the live power gauges can be dashboarded and graphed there in real time.

#### PMIC power rails

`vcgencmd pmic_read_adc` reports voltage and current for the following rails.
Power (W) is computed per rail as `V × A`:

| Rail | Description |
|------|-------------|
| `3V7_WL_SW` | Wireless chip power line |
| `3V3_SYS` | 3V3 system power lines |
| `1V8_SYS` | 1V8 system power lines |
| `DDR_VDD2` | Main RAM power line |
| `DDR_VDDQ` | I/O RAM power line |
| `1V1_SYS` | 1V1 system power lines |
| `0V8_SW` | 0V8 switched power line |
| `VDD_CORE` | CPU power line |
| `3V3_DAC` | 3V3 digital-to-analog converter power line |
| `3V3_ADC` | 3V3 analog-to-digital converter power line |
| `0V8_AON` | Always-on power line |
| `HDMI` | HDMI power line |
| `EXT5V` | 5V external input power line |
| `BATT` | RTC battery power line |

> **Note:** `EXT5V` and `BATT` report voltage only — they have no corresponding
> current value, so they are excluded from the per-rail power (W) calculations
> and from `TOTAL_W`.

### 4. External recorder
The external recorder is a **MacBook Pro** that triggers the
IoT-based power plug
to start/stop measuring the power-consumption values reported by the plug. When
the profiler begins an inference run, the Pi signals the MacBook over HTTP
(`/start`), the MacBook records the IoT-based power plug readings, and on completion the
Pi signals the MacBook to stop (`/stop`).

The MacBook in turn maintains a **WebSocket** connection to the IoT-based power plug. A
WebSocket was chosen for that link because the latency across the three
distributed devices (Raspberry Pi → MacBook → IoT-based power plug) needed to be as low
as possible. A plain HTTP request to the plug would add too much round-trip
delay and skew the alignment between inference and the power measurements.

Set the target address before running:
```python
# profiler/web_socket_connector.py
MACBOOK_IP = "http://<recorder-ip>:4678"
```
If no recorder is reachable, the profiler logs a warning and continues normally. This means the system rails such as RAM, and CPU power will continue to be profiled, however the Raspberry Pi 5 total power will not because it means there is no connectivity (and/or synchronization ) between the IoT-based power meter, the MacBook Pro and the RPi 5.

---

## Processing the results

After collecting raw `.txt` logs, convert them to CSV for analysis. This step is needed because the data is unstructured text.

1. Append the model response to each txt file:
   ```bash
   # edit the `directory` variable in extract_tokens.py to point at your logs
   python extract_tokens.py
   ```

2. Convert raw logs to CSV. By default `INPUT_DIR` points at `profiler/data`
   (where `main.py` writes its raw logs) and `OUTPUT_DIR` is
   `output/test_runs`; edit these at the bottom of `convert_to_csv.py` if your
   paths differ. Run it from the repo root:
   ```bash
   python convert_to_csv.py
   ```
   This writes one CSV per `.txt` file. For each run it produces:
   - `<name>.csv` — per-sample voltage/current/computed watts for every rail.
   - `<name>.json` — average watts per rail + token statistics.

---

## Notes / configuration

- Several scripts have paths hard-coded near the top (e.g. `MACBOOK_IP`,
  `INPUT_DIR`). Adjust them to your environment before running.
- The PMIC sampling interval is set in `main.py` (`sleep(0.0723)`).
- `convert_to_csv.py` assumes 27 raw values per sample (12 current + 13 voltage
  rails + extras), matching the `columns` definition in that file.
