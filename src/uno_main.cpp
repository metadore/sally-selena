#include <Arduino.h>
#include <DHT.h>
#include <LedControl.h>
#include <math.h>
#include <string.h>
#include "matrix_animations.h"

// ==========================================
// CYBERDECK - UNO R4 MINIMA
// ==========================================

// Ultrasonic Sensor 1
const uint8_t TRIG1 = 9;
const uint8_t ECHO1 = 10;

// Ultrasonic Sensor 2
const uint8_t TRIG2 = 7;
const uint8_t ECHO2 = 8;

// DHT11
const uint8_t DHT_PIN = 4;
#define DHT_TYPE DHT11
DHT dht(DHT_PIN, DHT_TYPE);

// LDR
const uint8_t LDR_PIN = A0;

// Buzzer
const uint8_t BUZZER_PIN = 5;

// Buttons
const uint8_t MAIN_BUTTON = 2;
const uint8_t MODE_BUTTON = 3;

// MAX7219
const uint8_t MATRIX_DIN = 11;
const uint8_t MATRIX_CS = 12;
const uint8_t MATRIX_CLK = 13;

LedControl matrix(
    MATRIX_DIN,
    MATRIX_CLK,
    MATRIX_CS,
    1
);

// Serial configuration
const unsigned long SERIAL_BAUD = 115200;
const unsigned long TELEMETRY_INTERVAL = 500;
const unsigned long DHT_INTERVAL = 2000;
const unsigned long DEBOUNCE_MS = 45;

// Sensor configuration
const unsigned long ULTRASONIC_TIMEOUT = 25000;

// Timers
unsigned long lastTelemetry = 0;
unsigned long lastDHTRead = 0;

// Sensor readings
float distance1 = -1;
float distance2 = -1;
float temperature = NAN;
float humidity = NAN;

int lightLevel = 0;

// Button states
bool lastMainReading = HIGH;
bool lastModeReading = HIGH;

bool mainStableState = HIGH;
bool modeStableState = HIGH;

unsigned long mainDebounceTime = 0;
unsigned long modeDebounceTime = 0;

// Display
bool alternateDisplay = false;
bool animationLocked = false;
bool unlockAnimationAfterOneShot = false;
bool morseMode = false;
bool remoteControlMode = false;

// ==========================================
// ULTRASONIC SENSOR
// ==========================================

float readDistance(uint8_t trigPin, uint8_t echoPin) {

    digitalWrite(trigPin, LOW);
    delayMicroseconds(2);

    digitalWrite(trigPin, HIGH);
    delayMicroseconds(10);

    digitalWrite(trigPin, LOW);

    unsigned long duration = pulseIn(
        echoPin,
        HIGH,
        ULTRASONIC_TIMEOUT
    );

    if (duration == 0) {
        return -1.0f;
    }

    float distance = duration * 0.0343f / 2.0f;

    if (distance < 2.0f || distance > 400.0f) {
        return -1.0f;
    }

    return distance;
}

// ==========================================
// DHT11
// ==========================================

void updateDHT() {

    unsigned long now = millis();

    if (now - lastDHTRead < DHT_INTERVAL) {
        return;
    }

    lastDHTRead = now;

    float newHumidity = dht.readHumidity();
    float newTemperature = dht.readTemperature();

    if (!isnan(newHumidity) && !isnan(newTemperature)) {
        humidity = newHumidity;
        temperature = newTemperature;
    }
}

// ==========================================
// SENSOR UPDATES
// ==========================================

void updateSensors() {

    distance1 = readDistance(TRIG1, ECHO1);

    // Small separation to reduce ultrasonic cross-talk.
    delay(60);

    distance2 = readDistance(TRIG2, ECHO2);

    lightLevel = analogRead(LDR_PIN);

    updateDHT();
}

// ==========================================
// SERIAL TELEMETRY
// ==========================================

void printFloatOrNull(float value, uint8_t decimals) {

    if (isnan(value) || value < 0) {
        Serial.print("null");
    } else {
        Serial.print(value, decimals);
    }
}

void sendTelemetry() {

    Serial.print("{\"type\":\"telemetry\"");

    Serial.print(",\"ultrasonic_1_cm\":");
    printFloatOrNull(distance1, 1);

    Serial.print(",\"ultrasonic_2_cm\":");
    printFloatOrNull(distance2, 1);

    Serial.print(",\"temperature_c\":");
    printFloatOrNull(temperature, 1);

    Serial.print(",\"humidity_percent\":");
    printFloatOrNull(humidity, 1);

    Serial.print(",\"light_level\":");
    Serial.print(lightLevel);

    Serial.print(",\"ultrasonic_1_valid\":");
    Serial.print(distance1 >= 0 ? "true" : "false");

    Serial.print(",\"ultrasonic_2_valid\":");
    Serial.print(distance2 >= 0 ? "true" : "false");

    Serial.print(",\"dht_valid\":");
    Serial.print(!isnan(temperature) && !isnan(humidity)
                     ? "true"
                     : "false");

    Serial.println("}");
}

// ==========================================
// ANIMATION SERIAL COMMANDS
// ==========================================

constexpr size_t SERIAL_COMMAND_BUFFER_SIZE = 64;
static_assert(sizeof("ANIM:HORROR_SKELETON_DANCE") <= SERIAL_COMMAND_BUFFER_SIZE,
              "Serial command buffer must fit the longest animation command");
static_assert(sizeof("ANIM:SQUID_TRIANGLE_SYMBOL") <= SERIAL_COMMAND_BUFFER_SIZE,
              "Serial command buffer must fit the longest animation command");

void sendAnimationAck(const char* name, const char* status) {
    Serial.print("{\"type\":\"ack\",\"command\":\"ANIM\",\"animation\":\"");
    Serial.print(name);
    Serial.print("\",\"status\":\"");
    Serial.print(status);
    Serial.println("\"}");
}

void sendAnimationError(const char* message) {
    Serial.print("{\"type\":\"error\",\"command\":\"ANIM\",\"message\":\"");
    Serial.print(message);
    Serial.println("\"}");
}

void sendModeAck(const char* mode) {
    Serial.print("{\"type\":\"ack\",\"command\":\"MODE\",\"mode\":\"");
    Serial.print(mode);
    Serial.println("\"}");
}

void sendModeError(const char* message) {
    Serial.print("{\"type\":\"error\",\"command\":\"MODE\",\"message\":\"");
    Serial.print(message);
    Serial.println("\"}");
}

void applyControlledAnimation(MatrixAnim::AnimId id) {
    if (id == MatrixAnim::AnimId::SELENA_IDLE) {
        MatrixAnim::setAnimation(
            alternateDisplay ? MatrixAnim::AnimId::SYS_RADAR_SCAN
                             : MatrixAnim::AnimId::SELENA_IDLE
        );
        animationLocked = false;
        unlockAnimationAfterOneShot = false;
        return;
    }

    MatrixAnim::triggerAnimation(id);
    animationLocked = true;
    unlockAnimationAfterOneShot =
        MatrixAnim::isOneShot(id)
        && id != MatrixAnim::AnimId::SELENA_SURPRISED;
}

void triggerButtonSurprise() {
    MatrixAnim::triggerAnimation(MatrixAnim::AnimId::SELENA_SURPRISED);
    animationLocked = true;
    unlockAnimationAfterOneShot = true;
}

void updateAnimationLock() {
    if (
        animationLocked
        && unlockAnimationAfterOneShot
        && MatrixAnim::getCurrentAnimation() == MatrixAnim::getBaseAnimation()
    ) {
        animationLocked = false;
        unlockAnimationAfterOneShot = false;
    }
}

void processSerialCommand(char* command) {
    for (char* p = command; *p != '\0'; ++p) {
        if (*p >= 'a' && *p <= 'z') {
            *p = (char)(*p - 'a' + 'A');
        }
    }

    if (strncmp(command, "MODE:", 5) == 0) {
        const char* mode = command + 5;
        if (strcmp(mode, "MORSE") == 0) {
            morseMode = true;
            remoteControlMode = true;
            sendModeAck("MORSE");
        } else if (strcmp(mode, "REMOTE") == 0) {
            morseMode = false;
            remoteControlMode = true;
            sendModeAck("REMOTE");
        } else if (strcmp(mode, "SELENA") == 0) {
            morseMode = false;
            remoteControlMode = false;
            sendModeAck("SELENA");
        } else {
            sendModeError("unknown mode");
        }
        return;
    }

    if (strncmp(command, "ANIM:", 5) != 0) {
        sendAnimationError("unsupported command");
        return;
    }

    const char* name = command + 5;
    if (strcmp(name, "STOP") == 0 || strcmp(name, "NONE") == 0) {
        MatrixAnim::stopAnimation();
        animationLocked = false;
        unlockAnimationAfterOneShot = false;
        sendAnimationAck("STOP", "stopped");
        return;
    }

    MatrixAnim::AnimId id = MatrixAnim::animationFromName(name);
    if (id == MatrixAnim::AnimId::NONE) {
        sendAnimationError("unknown animation");
        return;
    }

    applyControlledAnimation(id);
    sendAnimationAck(MatrixAnim::animationName(id), "started");
}

bool handleLegacyAnimationCommand(char command) {
    switch (command) {
        case 'i':
            applyControlledAnimation(MatrixAnim::AnimId::SELENA_IDLE);
            return true;
        case 's':
            applyControlledAnimation(MatrixAnim::AnimId::SYS_RADAR_SCAN);
            return true;
        case 't':
            applyControlledAnimation(MatrixAnim::AnimId::SELENA_THINKING);
            return true;
        case 'l':
            applyControlledAnimation(MatrixAnim::AnimId::SELENA_LISTENING);
            return true;
        case 'p':
            applyControlledAnimation(MatrixAnim::AnimId::SELENA_SPEAKING);
            return true;
        case 'a':
            applyControlledAnimation(MatrixAnim::AnimId::SELENA_SURPRISED);
            return true;
        default:
            return false;
    }
}

void handleSerialCommands() {
    static char command[SERIAL_COMMAND_BUFFER_SIZE];
    static uint8_t length = 0;
    static bool overflow = false;

    while (Serial.available() > 0) {
        const char c = (char)Serial.read();

        if (length == 0 && !overflow && handleLegacyAnimationCommand(c)) {
            continue;
        }

        if (c == '\r' || c == '\n') {
            if (overflow) {
                sendAnimationError("command too long");
            } else if (length > 0) {
                command[length] = '\0';
                processSerialCommand(command);
            }
            length = 0;
            overflow = false;
            continue;
        }

        if (overflow) {
            continue;
        }

        if (length < sizeof(command) - 1) {
            command[length++] = c;
        } else {
            overflow = true;
        }
    }
}

// ==========================================
// BUTTON EVENTS
// ==========================================

void sendButtonEvent(const char* button, bool animationApplied) {

    Serial.print("{\"type\":\"event\",\"event\":\"button\"");
    Serial.print(",\"button\":\"");
    Serial.print(button);
    Serial.print("\",\"pressed\":true,\"animation_applied\":");
    Serial.println(animationApplied ? "true}" : "false}");
}

void updateButtons() {

    unsigned long now = millis();

    bool mainReading = digitalRead(MAIN_BUTTON);

    if (mainReading != lastMainReading) {
        mainDebounceTime = now;
        lastMainReading = mainReading;
    }

    if ((now - mainDebounceTime) > DEBOUNCE_MS) {

        if (mainReading != mainStableState) {
            mainStableState = mainReading;

            if (mainStableState == LOW) {
                const bool animationApplied =
                    !remoteControlMode && !animationLocked;
                if (animationApplied) {
                    alternateDisplay = !alternateDisplay;
                    MatrixAnim::setAnimation(
                        alternateDisplay ? MatrixAnim::AnimId::SYS_RADAR_SCAN
                                         : MatrixAnim::AnimId::SELENA_IDLE
                    );
                    triggerButtonSurprise();
                }

                sendButtonEvent("main", animationApplied);
                tone(BUZZER_PIN, 1500, 80);
            }
        }
    }

    bool modeReading = digitalRead(MODE_BUTTON);

    if (modeReading != lastModeReading) {
        modeDebounceTime = now;
        lastModeReading = modeReading;
    }

    if ((now - modeDebounceTime) > DEBOUNCE_MS) {

        if (modeReading != modeStableState) {
            modeStableState = modeReading;

            if (modeStableState == LOW) {
                const bool animationApplied =
                    !remoteControlMode && !animationLocked;
                if (animationApplied) {
                    triggerButtonSurprise();
                }

                sendButtonEvent("mode", animationApplied);
                tone(BUZZER_PIN, 2000, 100);
            }
        }
    }
}

// ==========================================
// SETUP
// ==========================================

void setup() {

    Serial.begin(SERIAL_BAUD);

    pinMode(TRIG1, OUTPUT);
    pinMode(ECHO1, INPUT);

    pinMode(TRIG2, OUTPUT);
    pinMode(ECHO2, INPUT);

    digitalWrite(TRIG1, LOW);
    digitalWrite(TRIG2, LOW);

    pinMode(LDR_PIN, INPUT);

    pinMode(BUZZER_PIN, OUTPUT);

    pinMode(MAIN_BUTTON, INPUT_PULLUP);
    pinMode(MODE_BUTTON, INPUT_PULLUP);

    dht.begin();

    MatrixAnim::initialize(matrix, 6);
    MatrixAnim::setAnimation(MatrixAnim::AnimId::SELENA_IDLE);
    MatrixAnim::triggerAnimation(MatrixAnim::AnimId::SYS_BOOT);

    Serial.println(
        "{\"type\":\"status\",\"status\":\"ready\",\"device\":\"cyberdeck_uno\"}"
    );

    lastDHTRead = millis() - DHT_INTERVAL;
}

// ==========================================
// MAIN LOOP
// ==========================================

void loop() {

    unsigned long now = millis();

    updateButtons();
    handleSerialCommands();
    MatrixAnim::update();
    updateAnimationLock();

    if (now - lastTelemetry >= TELEMETRY_INTERVAL) {

        lastTelemetry = now;

        updateSensors();
        sendTelemetry();
    }
}