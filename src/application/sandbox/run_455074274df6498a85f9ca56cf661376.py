import os

text = "Cortex Graph is empty."
count = text.lower().count('e')
dropzone_path = '../../data/cortex_dropzone'
output_file = os.path.join(dropzone_path, 'e_count.txt')

with open(output_file, 'w') as f:
    f.write(str(count))