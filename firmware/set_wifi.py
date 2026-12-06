"""Give the XIAO its Wi-Fi details and Jarvis's address over USB, without its setup page.

    uv run python firmware/set_wifi.py            (run it yourself: it asks for the password)

Why: the XIAO's setup page needs the laptop to join the XIAO's own network, and while it does,
the laptop's Mobile hotspot goes quiet, so the XIAO can't see the hotspot to pick it.
This writes the same settings XiaoZhi's setup page would save (NVS namespace "wifi": ssid,
password, ota_url) straight into the XIAO's settings area, then restarts it.

It replaces everything in that area (as a factory reset would): the saved Wi-Fi, the OTA URL
and XiaoZhi's device ID (which it recreates). The firmware itself is not touched.
The password is typed by you, used once, and the temporary files are deleted afterwards.
"""

import getpass
import os
import subprocess
import sys
import tempfile
from pathlib import Path

PORT = "COM11"
NVS_OFFSET, NVS_SIZE = "0x9000", "0x4000"  # firmware/partitions-jarvis-8m.csv
IDF = Path.home() / "esp" / "esp-idf"
IDF_PYTHON = Path.home() / ".espressif" / "python_env" / "idf6.1_py3.11_env" / "Scripts" / "python.exe"
DEFAULT_OTA = "http://192.168.137.1:8765/xiaozhi/ota/"      # the laptop on its own hotspot


def csv_field(text: str) -> str:
    return '"' + text.replace('"', '""') + '"'


def main() -> None:
    port = sys.argv[1] if len(sys.argv) > 1 else PORT
    ssid = input("Wi-Fi name (the laptop's Mobile hotspot): ").strip()
    if not ssid:
        raise SystemExit("A Wi-Fi name is needed. Nothing was changed.")
    password = getpass.getpass("Wi-Fi password (not shown): ")
    if not 8 <= len(password) <= 63:
        raise SystemExit("A WPA2 password is 8 to 63 characters. Nothing was changed.")
    ota = input(f"Jarvis's address (OTA URL) [{DEFAULT_OTA}]: ").strip() or DEFAULT_OTA

    with tempfile.TemporaryDirectory() as tmp:
        csv = Path(tmp) / "wifi.csv"
        image = Path(tmp) / "nvs.bin"
        csv.write_text("key,type,encoding,value\n"
                       "wifi,namespace,,\n"
                       f"ssid,data,string,{csv_field(ssid)}\n"
                       f"password,data,string,{csv_field(password)}\n"
                       f"ota_url,data,string,{csv_field(ota)}\n", encoding="utf-8")
        gen = IDF / "components" / "nvs_flash" / "nvs_partition_generator" / "nvs_partition_gen.py"
        subprocess.run([str(IDF_PYTHON), str(gen), "generate", str(csv), str(image), NVS_SIZE],
                       check=True, stdout=subprocess.DEVNULL)
        csv.unlink()  # Don't leave the password lying around, even briefly.
        print(f"Writing the settings to the XIAO on {port}...")
        subprocess.run([str(IDF_PYTHON), "-m", "esptool", "--chip", "esp32s3", "-p", port,
                        "--after", "hard-reset", "write-flash", NVS_OFFSET, str(image)], check=True)
    print(f"\nDone. The XIAO restarts and joins \"{ssid}\". "
          "Jarvis's bridge should show \"XIAO checked in\" within about 10 seconds.")


if __name__ == "__main__":
    main()
