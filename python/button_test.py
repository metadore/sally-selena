import os
import serial
import time

print("Connecting to ESP32...")

esp = serial.Serial(
    os.environ.get("NOVA_ESP32_PORT", "COM9"),
    115200,
    timeout=0.5,
)

time.sleep(2)

print("Monitoring ESP32. Press the button!")
print("Press Ctrl+C to stop.\n")

try:
    while True:
        line = esp.readline().decode(
            "utf-8", errors="ignore"
        ).strip()

        if line:
            print("[ESP32]", line)

except KeyboardInterrupt:
    print("\nStopped.")

finally:
    esp.close()