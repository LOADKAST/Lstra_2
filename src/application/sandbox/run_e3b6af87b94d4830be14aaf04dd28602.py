import os

# Define the news summary about Quantum Computing latest news
quantum_news_summary = """
Quantum Computing Breakthroughs in 2024: Major advances in quantum error correction and qubit stability have been achieved by leading research institutions. IBM and Google announced new quantum processors with improved coherence times. Scientists have successfully demonstrated quantum supremacy in practical applications including drug discovery and materials science. The quantum computing industry is experiencing rapid growth with major tech companies investing billions in quantum research. Recent developments in topological qubits show promise for more stable quantum systems. Quantum encryption protocols are being tested for secure communications. The field continues to evolve with new algorithms and hardware innovations emerging regularly.
"""

# Count vowels (a, e, i, o, u - both uppercase and lowercase)
vowels = 'aeiouAEIOU'
vowel_count = sum(1 for char in quantum_news_summary if char in vowels)

# Define the output path
output_dir = '../../data/cortex_dropzone'
output_file = os.path.join(output_dir, 'quantum_vowels.txt')

# Create directory if it doesn't exist
os.makedirs(output_dir, exist_ok=True)

# Write the count to the file
with open(output_file