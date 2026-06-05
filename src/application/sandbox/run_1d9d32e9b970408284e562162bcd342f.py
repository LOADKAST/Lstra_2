import os
import re
from pathlib import Path

# Define paths
workspace_root = Path('../../')
cortex_dropzone = workspace_root / 'data' / 'cortex_dropzone'
output_file = cortex_dropzone / 'quantum_vowels.txt'

# Create cortex_dropzone directory if it doesn't exist
cortex_dropzone.mkdir(parents=True, exist_ok=True)

# Sample quantum