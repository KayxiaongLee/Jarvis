"""Copy Jarvis's board definition into the XiaoZhi firmware source and register it.

    uv run python firmware/install_board.py

Our board files live in firmware/jarvis-xiao-s3-sense/ (kept in git). XiaoZhi expects them in
<XiaoZhi>/main/boards/, plus an entry in its board menu (main/Kconfig.projbuild) and its build
list (main/CMakeLists.txt). Our settings (jarvis.sdkconfig) are copied in as sdkconfig.jarvis.
Safe to run again: it only adds what is missing.
"""

import os
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
# XiaoZhi is built outside the project: the space in "Desktop Bot" breaks one of its audio
# libraries' link paths ("cannot find Bot/firmware/..."). Override with XIAOZHI_DIR.
XIAOZHI = Path(os.environ.get("XIAOZHI_DIR", Path.home() / "esp" / "xiaozhi-esp32"))
BOARD = "jarvis-xiao-s3-sense"
SYMBOL = "BOARD_TYPE_JARVIS_XIAO_S3_SENSE"

KCONFIG_ENTRY = f"""    config {SYMBOL}
        bool "Jarvis: XIAO ESP32-S3 Sense + 1.28in round display"
        depends on IDF_TARGET_ESP32S3
"""
CMAKE_ENTRY = f"""elseif(CONFIG_{SYMBOL})
    set(BOARD_DIR "{BOARD}")
    set(BUILTIN_TEXT_FONT font_noto_sans_basic_16_4)
    set(BUILTIN_ICON_FONT font_material_symbols_16_4)
    set(DEFAULT_EMOJI_COLLECTION noto-color-emoji_64)
"""


def main() -> None:
    if not XIAOZHI.is_dir():
        raise SystemExit(f"XiaoZhi source not found at {XIAOZHI}. Clone it first (see firmware/README.md).")

    target = XIAOZHI / "main" / "boards" / BOARD
    target.mkdir(exist_ok=True)
    for f in (HERE / BOARD).iterdir():
        if f.is_file():
            shutil.copy2(f, target / f.name)
    shutil.copy2(HERE / "jarvis.sdkconfig", XIAOZHI / "sdkconfig.jarvis")
    shutil.copy2(HERE / "partitions-jarvis-8m.csv", XIAOZHI / "partitions" / "jarvis-8m.csv")
    print(f"Copied board files and settings to {target}")

    kconfig = XIAOZHI / "main" / "Kconfig.projbuild"
    text = kconfig.read_text(encoding="utf-8")
    if f"config {SYMBOL}\n" not in text:
        start = text.index("choice BOARD_TYPE")
        end = text.index("endchoice", start)
        text = text[:end] + KCONFIG_ENTRY + text[end:]
        kconfig.write_text(text, encoding="utf-8")
        print("Added the board to the board menu (Kconfig.projbuild)")

    cmake = XIAOZHI / "main" / "CMakeLists.txt"
    text = cmake.read_text(encoding="utf-8")
    if f"CONFIG_{SYMBOL})" not in text:
        anchor = "elseif(CONFIG_BOARD_TYPE_SPOTPEAR_ESP32_S3_1_28_BOX)"
        i = text.index(anchor)
        text = text[:i] + CMAKE_ENTRY + text[i:]
        cmake.write_text(text, encoding="utf-8")
        print("Added the board to the build list (CMakeLists.txt)")
    print("Board installed.")


if __name__ == "__main__":
    main()
