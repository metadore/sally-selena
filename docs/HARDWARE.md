# CYBERDECK Hardware and Wiring

This guide documents the pin assignments used by the firmware in this
repository. Disconnect USB and external power before wiring. Do not connect
components while a board is powered.

## ESP32 DOIT DevKit V1

| Component | ESP32 connection |
| --- | --- |
| I2C LCD SDA | GPIO 21 |
| I2C LCD SCL | GPIO 22 |
| Momentary button | GPIO 18 to GND |
| RGB LED red channel | GPIO 25 through a current-limiting resistor |
| RGB LED green channel | GPIO 26 through a current-limiting resistor |
| RGB LED blue channel | GPIO 27 through a current-limiting resistor |

The button input uses the ESP32's internal pull-up, so connect the switch
between GPIO 18 and GND. The firmware expects a 16x2 I2C LCD at address
`0x27`; LCD backpacks with another address may not work without a firmware
change.

Use an RGB LED arrangement compatible with the firmware's active-high output
behavior, and include a suitable current-limiting resistor for each color
channel.

## Arduino UNO R4 Minima

| Component | UNO R4 connection |
| --- | --- |
| Hug sensor 1 HC-SR04 TRIG / ECHO | D9 / D10 |
| Hug sensor 2 HC-SR04 TRIG / ECHO | D7 / D8 |
| Main button | D2 to GND |
| Mode button | D3 to GND |

Connect each ultrasonic sensor's power and ground according to its
documentation. Both readings are reported with validity indicators. The
backend uses valid readings entering the configured 20 cm range for Hug
Detection; Sensor 1 plays `NO_HUG`, and Sensor 2 plays `LOVE_HUG`. Set
`CYBERDECK_HUG_THRESHOLD_CM` or `CYBERDECK_HUG_COOLDOWN_SECONDS` to configure
the default range and three-second cooldown.

The UNO button inputs use internal pull-ups. The main and mode buttons are
separate from the ESP32 voice-activation button on GPIO 18. UNO button presses
retain their buzzer feedback and are reported to the backend. In normal
SELENA mode, the main button toggles its existing idle/radar base and button
events retain their surprise feedback. In Morse Code mode, D2 is a dot and D3
is a dash; firmware suppresses those local matrix effects while continuing to
report each press.

The ESP32 button is debounced and its hold duration is reported after release.
A short press in SELENA mode activates voice input. Hold for two seconds to
enter mode selection; short presses cycle the LCD selection and a two-second
press confirms it. No wiring changes are required.

## Mode behavior

- The hidden Squid Game sequence is three UNO main-button presses within five
  seconds, followed by the UNO mode button within two seconds. The UNO mode
  button cancels active gameplay.
- Selecting SQUID GAME from the ESP32 menu also starts the game. Green and red
  phases are shown on the existing MAX7219 matrix, and the ESP32 RGB LED turns
  green or red respectively.
- MUSIC and Squid Game playback use the laptop's audio output. Install the
  Python dependencies from `requirements.txt`; the MP3 is
  `assets\squid game assets\Red_light green light.mp3`.

## Voltage and GPIO safety

- ESP32 GPIO is 3.3V logic and is not 5V tolerant. Never apply a 5V signal to
  an ESP32 GPIO. Use appropriate level shifting where needed.
- Check the LCD backpack's supply and I2C pull-up voltage before connecting it
  to the ESP32. A 5V pull-up on SDA/SCL can damage the ESP32; use compatible
  3.3V pull-ups or a suitable I2C level shifter.
- Keep each signal within the voltage and current limits documented for its
  board and peripheral. Use current-limiting resistors for LED channels.
- Inspect polarity and wiring before reconnecting USB or external power.
