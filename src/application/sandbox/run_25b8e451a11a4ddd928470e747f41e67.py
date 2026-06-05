# Cortex search result text for 'Quantum Computing' (empty since Cortex is empty)
cortex_text = ""

# Count the number of times 'e' appears in the text
e_count = cortex_text.count('e')

# Write the count to e_count.txt in the dropzone directory
with open('../../data/cortex_dropzone/e_count.txt', 'w') as f:
    f.write(str(e_count))