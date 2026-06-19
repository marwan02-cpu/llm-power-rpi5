import re
import csv
import os
import glob
import sys

def calculate_watts(volts, amps):
    return float(volts) * float(amps)

def is_csv_file_empty(filepath):
    with open(filepath, 'r') as csv_file:
        first_char = csv_file.read(1)
        return not bool(first_char)

def write_summary_json(output_path, all_rows, token_data):
    """Write watts averages and token data to a separate JSON file."""
    import json

    watts_columns = [
        '3V7_WL_SW_W', '3V3_SYS_W', '1V8_SYS_W', 'DDR_VDD2_W', 'DDR_VDDQ_W', '1V1_SYS_W',
        '0V8_SW_W', 'VDD_CORE_W', '3V3_DAC_W', '3V3_ADC_W', '0V8_AON_W', 'HDMI_W', 'TOTAL_W'
    ]
    watts_indices = list(range(27, 39)) + [39]

    averages = {}
    for col, idx in zip(watts_columns, watts_indices):
        values = []
        for row in all_rows:
            try:
                values.append(float(row[idx]))
            except (IndexError, ValueError):
                pass
        averages[col] = sum(values) / len(values) if values else None

    summary = {
        "averages": averages,
        "token_data": token_data
    }

    json_path = os.path.splitext(output_path)[0] + '.json'
    with open(json_path, 'w') as f:
        json.dump(summary, f, indent=2)
    print(f"  Summary JSON: {json_path}")

def process_file(input_path, output_path, write_header):
    """Parse a single .txt file and append its rows to output_path.
    write_header controls whether the column header row is written."""
    row = []
    row_token_data = []
    all_data_rows = []
    token_summary = {}

    print(f"\nProcessing: {input_path} -> {output_path}")

    with open(input_path) as file:
        for line in file:
            result = re.search('[0-9]\.[0-9]*', line)
            timestamp = re.search('(?<=time: )([A-z0-9-:.]*)', line)

            # Extract unstructured token data from text files
            time_to_last_token = re.search('(?<=seconds: )([0-9-:.]*)', line)
            total_tokens = re.search('(?<=total_tokens: )([0-9]*)', line)
            tokens_per_second = re.search('(?<=tokens_per_second: )([0-9-:.]*)', line)
            time_to_first_token = re.search('(?<=time_to_first_token: )([0-9-:.]*)', line)

            if time_to_last_token is not None:
                row_token_data.append(time_to_last_token.group(0))

            if total_tokens is not None:
                row_token_data.append(total_tokens.group(0))

            if tokens_per_second is not None:
                row_token_data.append(tokens_per_second.group(0))

            if time_to_first_token is not None:
                row_token_data.append(time_to_first_token.group(0))

            if len(row_token_data) == 4:
                token_summary = {
                    "time_to_last_token": float(row_token_data[0]),
                    "total_tokens": int(row_token_data[1]),
                    "tokens_per_second": float(row_token_data[2]),
                    "time_to_first_token": float(row_token_data[3])
                }
                
                row_token_data.clear()
                row = []
                continue

            if timestamp is not None:
                row.append(timestamp.group(0))
                continue

            if result is None:
                continue

            row.append(result.group(0))

            # Begin Watts calculation for each subsystem
            if len(row) == 27:
                with open(output_path, 'a') as csv_file:
                    writer = csv.writer(csv_file)

                    if write_header and is_csv_file_empty(output_path):
                        writer.writerow(columns)
                        write_header = False

                    column_1_volts = 1
                    column_2_amps = 13
                    total_watts = 0

                    for i in range(12):
                        watts = calculate_watts(row[column_1_volts], row[column_2_amps])
                        row.append(watts)
                        column_1_volts += 1
                        column_2_amps += 1
                        total_watts += watts

                    row.append(total_watts)
                    writer.writerow(row)
                    all_data_rows.append(list(row))
                    row.clear()
    print(f"TOKEN SUMMARY: {token_summary}")
    # --- Summary JSON (averages + token data) ---
    write_summary_json(output_path, all_data_rows, token_summary)

    print(f"  Done: {output_path}")


# --- Column definitions ---
columns = ['timestamp',
           '3V7_WL_SW_A', '3V3_SYS_A', '1V8_SYS_A', 'DDR_VDD2_A', 'DDR_VDDQ_A', '1V1_SYS_A',
            '0V8_SW_A', 'VDD_CORE_A', '3V3_DAC_A', '3V3_ADC_A', '0V8_AON_A', 'HDMI_A',
            '3V7_WL_SW_V', '3V3_SYS_V', '1V8_SYS_V', 'DDR_VDD2_V', 'DDR_VDDQ_V', '1V1_SYS_V',
            '0V8_SW_V', 'VDD_CORE_V', '3V3_DAC_V', '3V3_ADC_V', '0V8_AON_V', 'HDMI_V', 'EXT5V_V', 'BATT_V',
            '3V7_WL_SW_W', '3V3_SYS_W', '1V8_SYS_W', 'DDR_VDD2_W', 'DDR_VDDQ_W', '1V1_SYS_W',
            '0V8_SW_W', 'VDD_CORE_W', '3V3_DAC_W', '3V3_ADC_W', '0V8_AON_W', 'HDMI_W', 'TOTAL_W']

# --- Configuration ---
# INPUT_DIR matches the folder where main.py writes its raw logs
# (profiler/data), so this script works out-of-the-box from the repo root.
INPUT_DIR = 'profiler/data'
OUTPUT_DIR = 'output_data/'

os.makedirs(OUTPUT_DIR, exist_ok=True)

txt_files = glob.glob(os.path.join(INPUT_DIR, '*.txt'))

if not txt_files:
    print(f"No .txt files found in '{INPUT_DIR}/'")
    sys.exit(0)

# --- Convert: one CSV per .txt file ---
print(f"Found {len(txt_files)} file(s): {[os.path.basename(f) for f in txt_files]}")

for input_path in txt_files:
    base_name = os.path.splitext(os.path.basename(input_path))[0]
    output_path = os.path.join(OUTPUT_DIR, f'{base_name}.csv')
    open(output_path, 'w').close()
    process_file(input_path, output_path, write_header=True)

print("\nAll files processed.")

"""
Column mappings for calculating Watts
1 & 13 3V7_WL_SW_W
2 & 14 3V3_SYS_W
3 & 15 1V8_SYS_W
4 & 16 DDR_VDD2_W
5 & 17 DDR_VDDQ_W
6 & 18 1V1_SYS_W
7 & 19 0V8_SW_W
8 & 20 VDD_CORE_W
9 & 21 3V3_DAC_W
10 & 22 3V3_ADC_W
11 & 23 0V8_AON_W
12 & 24 HDMI_W
"""