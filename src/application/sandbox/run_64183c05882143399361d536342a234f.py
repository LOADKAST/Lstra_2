import os

data_dir = '../../data'

if os.path.exists(data_dir):
    contents = os.listdir(data_dir)
    print(f"Contents of '{data_dir}':")
    print("-" * 40)
    for item in contents:
        item_path = os.path.join(data_dir, item)
        if os.path.isdir(item_path):
            print(f"[DIR]  {item}")
        else:
            print(f"[FILE] {item}")
else:
    print(f"Directory '{data_dir}' does not exist.")