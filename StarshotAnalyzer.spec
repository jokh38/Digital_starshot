# -*- mode: python ; coding: utf-8 -*-


# Build from a minimal environment. These excludes guard against PyInstaller
# traversing unrelated ML packages that may be installed on the machine.
# Do not exclude matplotlib: pylinac imports it for the final analysis.
UNUSED_HEAVY_MODULES = [
    "torch",
    "torchvision",
    "torchaudio",
    "tensorflow",
    "tensorboard",
    "keras",
    "transformers",
    "sentence_transformers",
    "spacy",
    "thinc",
    "pandas",
    "seaborn",
    "xgboost",
    "lightgbm",
    "jax",
    "jaxlib",
]


a = Analysis(
    ["app.py"],
    pathex=["."],
    binaries=[],
    datas=[],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=UNUSED_HEAVY_MODULES,
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="StarshotAnalyzer",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
