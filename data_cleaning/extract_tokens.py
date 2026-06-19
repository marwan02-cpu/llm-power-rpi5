import os

directory = "profiler/data/"

for filename in os.listdir(directory):
    if not filename.endswith(".txt"):
        continue
    
    filepath = os.path.join(directory, filename)
    tokens = []

    with open(filepath, "r") as f:
        lines = f.readlines()

    for line in lines:
        if line.startswith("token:"):
            value = line[len("token:"):].rstrip("\n")
            tokens.append(value)

    if not tokens:
        print(f"No tokens found in {filename}, skipping.")
        continue

    combined = "".join(tokens)

    with open(filepath, "a") as f:
        f.write(f"\n\nGenerated Response:\n{combined}\n")

    print(f"Appended response to {filename}: {repr(combined)}")