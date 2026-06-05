import unittest
import sys
import os
from pathlib import Path

# Add src and root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from skill_factory import _validate_skill_code, _execute_skill_code

class TestSandboxBypass(unittest.TestCase):
    def test_explicit_dangerous_import_is_blocked(self):
        code = "import os"
        valid, issues = _validate_skill_code(code)
        self.assertFalse(valid)
        self.assertTrue(any("Dangerous import not allowed" in issue for issue in issues))

    def test_reassignment_of_import_is_blocked(self):
        code = "__import__ = lambda x: None"
        valid, issues = _validate_skill_code(code)
        self.assertFalse(valid)
        self.assertTrue(any("Reassignment of __import__ is not allowed" in issue for issue in issues))

    def test_dangerous_attribute_access_is_blocked(self):
        code = "def run(args):\n    return run.__closure__"
        valid, issues = _validate_skill_code(code)
        self.assertFalse(valid)
        self.assertTrue(any("Access to dangerous attribute __closure__ is not allowed" in issue for issue in issues))

    def test_reflective_getattr_on_import_is_blocked(self):
        code = "getattr(builtins, '__import__')"
        valid, issues = _validate_skill_code(code)
        self.assertFalse(valid)
        self.assertTrue(any("Reflective access to dangerous name" in issue for issue in issues))



if __name__ == "__main__":
    unittest.main()
