import os

dropzone_path = '../../data/cortex_dropzone'
file_path = os.path.join(dropzone_path, 'e_count.txt')

if os.path.exists(file_path):
    with open(file_path, 'r') as f:
        content = f.read()
    print(f"File e_count.txt exists in {dropzone_path}")
    print(f"Contents:\n{content}")
else:
    print(f"File e_count.txt does not exist in {dropzone_path}")