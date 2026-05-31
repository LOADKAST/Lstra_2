import sys
from pathlib import Path
sys.path.insert(0, str(Path(r"c:\Users\deon0\Astra_2\src")))
sys.path.insert(0, str(Path(r"c:\Users\deon0\Astra_2")))

import skills_library.financial_auditor as auditor

print("Starting audit...")
result = auditor.run({"ticker": "NVDA", "model": "local-model"})
print(result)
