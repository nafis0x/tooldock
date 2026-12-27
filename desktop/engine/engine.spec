# Packs Python and ToolDock into one folder, which the desktop installer then includes.
from PyInstaller.utils.hooks import collect_data_files, copy_metadata

analysis = Analysis(
    ["engine.py"],
    datas=collect_data_files("magika") + copy_metadata("tooldock")
    # The user's own test programs load these files, so they must stay plain files.
    + [(f"../../src/tooldock/terminal/live/*.{kind}", "tooldock/terminal/live") for kind in ("py", "cjs")],
    hiddenimports=["markitdown", "pypdfium2", "openpyxl", "mammoth", "pptx", "uvicorn.protocols.http.h11_impl", "uvicorn.lifespan.on"],
    excludes=["tkinter", "pytest", "fontTools", "fpdf", "docx", "PyInstaller", "setuptools", "IPython"],
)
program = EXE(
    PYZ(analysis.pure),
    analysis.scripts,
    exclude_binaries=True,
    name="tooldock-engine",
    icon="../src-tauri/icons/icon.ico",
    console=True,
    upx=False,
)
COLLECT(program, analysis.binaries, analysis.datas, name="engine", upx=False)
