
print("Testing imports...")

try:
    import pandas as pd
    print("✅ pandas imported successfully, version:", pd.__version__)
except Exception as e:
    print("❌ pandas import failed:", e)

try:
    import openpyxl
    print("✅ openpyxl imported successfully, version:", openpyxl.__version__)
except Exception as e:
    print("❌ openpyxl import failed:", e)

try:
    from flask import Flask
    print("✅ Flask imported successfully")
except Exception as e:
    print("❌ Flask import failed:", e)

try:
    from flask_session import Session as FlaskSession
    print("✅ Flask-Session imported successfully")
except Exception as e:
    print("❌ Flask-Session import failed:", e)

try:
    import tempfile
    print("✅ tempfile imported successfully")
except Exception as e:
    print("❌ tempfile import failed:", e)

print("\n✅ All imports checked!")
