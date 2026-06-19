from ollama import chat
import subprocess
import sys
from time import time, sleep
from multiprocessing import Process, Manager, Value, Queue
from pathlib import Path
import threading
import random

import prom_exporter
import web_socket_connector

BASE_DIR   = Path(__file__).parent
DATA_DIR   = BASE_DIR / 'data'
IMAGES_DIR = BASE_DIR.parent / 'images'

DATA_DIR.mkdir(exist_ok=True)

def get_timestamp(start_time):
    return str(time() - start_time)

def get_power_consumption():
    result = subprocess.run(['vcgencmd', 'pmic_read_adc'], capture_output=True)
    return result.stdout.decode('utf-8')

def write_power_to_text_file(stage, queue, prom_queue, token_data, start_time, image_name, token_string):
    with open(DATA_DIR / f'raw_data_{image_name}.txt', 'w') as file:
        while True:
            sleep(0.0723)
            file.write('time: ' + get_timestamp(start_time) + '\n')
            result = get_power_consumption()
            file.write(result + '\n')
            prom_queue.put(result)

            while not queue.empty():
                file.write('token: ' + queue.get() + '\n')

            file.flush()

            if stage.value == 1:
                while not queue.empty():
                    file.write('token: ' + queue.get() + '\n')
                file.write('seconds: ' + str(token_data["seconds"]) + "\n")
                file.write('total_tokens: ' + str(token_data["total_tokens"]) + "\n")
                file.write('tokens_per_second: ' + str(token_data["tokens_per_second"]) + "\n")
                file.write('time_to_first_token: ' + str(token_data["time_to_first_token"]) + "\n")
                file.write('output: ' + token_string.value + "\n")
                break

def prom_updater(prom_queue, stop_event):
    while not stop_event.is_set():
        try:
            raw = prom_queue.get(timeout=0.2)
            print(f"[prom_updater] got: {raw[:50]}")
            prom_exporter.update(raw)
        except Exception:
            pass

def start_gemma(stage, queue, token_data, image_path, token_string, start_time):
    accumulated = ""
    first_token_time = None

    stream = chat(
        model='gemma3',
        messages=[{
            'role': 'user',
            'content': (
                "Let me know if any of these are visible in the image. "
                "Do not include the question in the answer, just make sure to number them.\n"
                "1. Is it cloudy or sunny?\n"
                "2. Do you see a human in the driveway or you don't?\n"
                "3. Is there a car parked in my driveway?\n"
                "4. Is it snowing, raining or neither?\n"
                "5. Are there any curb-side bins/garbage on the street?\n"
                "6. Is there a car blocking my driveway?\n"
            ),
            'images': [image_path]
        }],
        stream=True
    )

    for chunk in stream:
        content = chunk['message']['content']

        if first_token_time is None and content:
            first_token_time = get_timestamp(start_time)

        print(content, end='', flush=True)
        queue.put(content)
        accumulated += content

        if chunk["done"] == True:
            seconds = chunk["total_duration"] / 1000000000
            total_tokens = chunk["prompt_eval_count"] + chunk["eval_count"]
            tokens_per_second = total_tokens / seconds

            token_data["seconds"] = seconds
            token_data["total_tokens"] = total_tokens
            token_data["tokens_per_second"] = tokens_per_second
            token_data["time_to_first_token"] = first_token_time

    token_string.value = accumulated
    stage.value = 1

def get_random_images(count=1000):
    valid_extensions = {'.jpg', '.jpeg', '.png', '.bmp', '.gif', '.webp'}
    all_images = [
        str(p) for p in IMAGES_DIR.iterdir()
        if p.suffix.lower() in valid_extensions
    ]
    print(IMAGES_DIR)
    return random.sample(all_images, min(count, len(all_images)))

def process_image(image_path):
    image_name = Path(image_path).stem

    if (DATA_DIR / f'raw_data_{image_name}.txt').exists():
        print(f"\nSkipping {image_name} — already processed.")
        return

    print(f"\nProcessing: {image_path}")

    web_socket_connector.notify("StartRecording", image_name)

    with Manager() as manager:
        token_data = manager.dict()
        token_string = manager.Value('c', b'')
        queue = manager.Queue()
        prom_queue = manager.Queue()
        start_time = time()
        stage = Value('i', 0)

        stop_event = threading.Event()
        prom_thread = threading.Thread(target=prom_updater, args=(prom_queue, stop_event), daemon=True)
        prom_thread.start()

        try:
            write_to_text_file_p = Process(
                target=write_power_to_text_file,
                args=(stage, queue, prom_queue, token_data, start_time, image_name, token_string)
            )
            start_gemma_p = Process(
                target=start_gemma,
                args=(stage, queue, token_data, image_path, token_string, start_time)
            )

            write_to_text_file_p.start()
            start_gemma_p.start()

            start_gemma_p.join()

            if stage.value == 1:
                write_to_text_file_p.join()

        except KeyboardInterrupt:
            print("\nInterrupted.")
            start_gemma_p.terminate()
            write_to_text_file_p.terminate()

            start_gemma_p.join()
            write_to_text_file_p.join()

            if start_gemma_p.is_alive():
                start_gemma_p.kill()
            if write_to_text_file_p.is_alive():
                write_to_text_file_p.kill()

            web_socket_connector.notify("StopRecording")
            raise
        finally:
            stop_event.set()
            prom_thread.join()

    web_socket_connector.notify("StopRecording")
    print(f"Finished: {image_name}")

if __name__ == "__main__":
    prom_exporter.start()

    if len(sys.argv) > 1:
        image_path = sys.argv[1]
        if not Path(image_path).exists():
            print(f"Error: image not found: {image_path}")
            sys.exit(1)
        process_image(image_path)
    else:
        image_paths = get_random_images(1000)
        print(f"Selected {len(image_paths)} random images to process.\n")

        for i, image_path in enumerate(image_paths):
            print(f"\n[{i+1}/{len(image_paths)}]", end="")
            try:
                process_image(image_path)
            except KeyboardInterrupt:
                print("\nBatch processing stopped.")
                break
