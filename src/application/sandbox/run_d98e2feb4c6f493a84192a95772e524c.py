import os

os.makedirs('cortex_dropzone', exist_ok=True)
with open('cortex_dropzone/test.txt', 'w') as f:
    f.write('Test file created successfully')
print('Test file created')