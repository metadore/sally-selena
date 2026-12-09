#include <Arduino.h>
#include <Wire.h>
#include <LiquidCrystal_I2C.h>
#include <math.h>

LiquidCrystal_I2C lcd(0x27, 16, 2);

#define BUTTON_PIN 18
#define RED_PIN 25
#define GREEN_PIN 26
#define BLUE_PIN 27

enum NovaState {
  IDLE,
  LISTENING,
  THINKING,
  SPEAKING
};

struct RGBColor {
  uint8_t red;
  uint8_t green;
  uint8_t blue;
};

NovaState currentState = IDLE;
RGBColor currentRGB = {0, 0, 0};
RGBColor targetRGB = {0, 0, 255};

int lastButtonState = HIGH;
int stableButtonState = HIGH;
bool buttonPressed = false;
unsigned long buttonPressedAt = 0;
unsigned long lastDebounceTime = 0;
const unsigned long debounceDelay = 50;

String incomingMessage = "";
String displayMessage = "";
bool messageActive = false;
bool hostAnimationControl = false;
bool bootAnimationActive = true;
bool bootProgressStarted = false;
bool modeDisplayActive = false;
bool rgbOverrideActive = false;
String modeDisplayTitle = "";
String modeDisplayDetail = "";
RGBColor rgbOverrideColor = {0, 0, 0};

unsigned long bootStartedAt = 0;
unsigned long lastBootUpdate = 0;
unsigned long lastScrollTime = 0;
unsigned long lastLcdAnimationUpdate = 0;
unsigned long lastRgbUpdate = 0;
unsigned long lastAudioLevelTime = 0;

int scrollPosition = 0;
int displayedBootProgress = -1;
int audioLevel = 0;

const unsigned long scrollInterval = 350;
const unsigned long lcdAnimationInterval = 100;
const unsigned long rgbUpdateInterval = 20;

byte customCharacters[8][8] = {
  {0, 0, 0, 0, 0, 0, 0, 0},
  {0, 0, 0, 0, 0, 0, 0, 31},
  {0, 0, 0, 0, 0, 0, 31, 31},
  {0, 0, 0, 0, 0, 31, 31, 31},
  {0, 0, 0, 0, 31, 31, 31, 31},
  {0, 0, 0, 31, 31, 31, 31, 31},
  {0, 1, 3, 7, 7, 3, 1, 0},
  {0, 0, 0, 0, 4, 0, 0, 0}
};

void installCustomCharacters() {
  for (uint8_t index = 0; index < 8; index++) {
    lcd.createChar(index, customCharacters[index]);
  }
}

String modeDisplayName(const String &mode) {
  if (mode == "SQUID_GAME") {
    return "SQUID GAME";
  }
  if (mode == "MORSE_CODE") {
    return "MORSE CODE";
  }
  if (mode == "MUSIC") {
    return "MUSIC";
  }
  return "SELENA";
}

void renderModeDisplay() {
  lcd.clear();
  lcd.setCursor(0, 0);
  lcd.print(modeDisplayTitle.substring(0, 16));
  lcd.setCursor(0, 1);
  lcd.print(modeDisplayDetail.substring(0, 16));
}

void setStateColor() {
  switch (currentState) {
    case IDLE:
      targetRGB = {0, 0, 255};
      break;
    case LISTENING:
      targetRGB = {0, 200, 30};
      break;
    case THINKING:
      targetRGB = {220, 110, 0};
      break;
    case SPEAKING:
      targetRGB = {80, 10, 255};
      break;
  }
}

void updateDisplay() {
  if (modeDisplayActive) {
    renderModeDisplay();
    return;
  }

  lcd.clear();
  setStateColor();

  switch (currentState) {
    case IDLE:
      lcd.setCursor(0, 0);
      lcd.print("SELENA");
      lcd.setCursor(0, 1);
      lcd.print("STATUS: IDLE");
      break;

    case LISTENING:
      lcd.setCursor(0, 0);
      lcd.print("SELENA LISTENING");
      lcd.setCursor(15, 0);
      lcd.write((uint8_t)7);
      lcd.setCursor(0, 1);
      lcd.print("SPEAK NOW");
      break;

    case THINKING:
      lcd.setCursor(0, 0);
      lcd.print("SELENA THINKING");
      lcd.setCursor(0, 1);
      lcd.print("PROCESSING");
      break;

    case SPEAKING:
      lcd.setCursor(0, 0);
      lcd.print("SELENA SPEAKING");
      lcd.setCursor(13, 0);
      lcd.write((uint8_t)6);
      lcd.setCursor(15, 0);
      lcd.write((uint8_t)7);
      break;
  }
}

void renderMessage() {
  lcd.setCursor(0, 0);
  for (int i = 0; i < 16; i++) {
    int index = scrollPosition + i;
    lcd.print(index < displayMessage.length() ? displayMessage[index] : ' ');
  }

  lcd.setCursor(0, 1);
  for (int i = 0; i < 16; i++) {
    int index = scrollPosition + 16 + i;
    lcd.print(index < displayMessage.length() ? displayMessage[index] : ' ');
  }
}

void showPCMessage(String message) {
  message.trim();
  if (message.length() == 0) {
    return;
  }
  Serial.println("ACK:DISPLAY");
  if (modeDisplayActive || currentState != IDLE || bootAnimationActive) {
    return;
  }

  displayMessage = message;
  scrollPosition = 0;
  messageActive = true;
  lastScrollTime = millis();
  renderMessage();
}

void processModeCommand(String value) {
  value.trim();
  if (value == "SELENA") {
    modeDisplayActive = false;
    modeDisplayTitle = "";
    modeDisplayDetail = "";
    rgbOverrideActive = false;
    updateDisplay();
    Serial.println("ACK:MODE");
    return;
  }

  if (value.startsWith("SELECT:")) {
    String mode = value.substring(7);
    mode.trim();
    modeDisplayTitle = "SELECT MODE";
    modeDisplayDetail = modeDisplayName(mode);
    modeDisplayActive = true;
    renderModeDisplay();
    Serial.println("ACK:MODE");
    return;
  }

  if (value.startsWith("ACTIVE:")) {
    String mode = value.substring(7);
    mode.trim();
    modeDisplayTitle = "MODE ACTIVE";
    modeDisplayDetail = modeDisplayName(mode);
    modeDisplayActive = true;
    renderModeDisplay();
    Serial.println("ACK:MODE");
    return;
  }

  if (value.startsWith("TEXT:") && modeDisplayActive) {
    modeDisplayDetail = value.substring(5);
    modeDisplayDetail.trim();
    renderModeDisplay();
    Serial.println("ACK:MODE");
    return;
  }

  Serial.println("ERR:MODE");
}

void processRgbCommand(String value) {
  value.trim();
  value.toUpperCase();
  if (value == "AUTO") {
    rgbOverrideActive = false;
    Serial.println("ACK:RGB");
    return;
  }

  if (value == "RED") {
    rgbOverrideColor = {255, 0, 0};
  } else if (value == "GREEN") {
    rgbOverrideColor = {0, 255, 0};
  } else if (value == "BLUE") {
    rgbOverrideColor = {0, 0, 255};
  } else if (value == "PURPLE") {
    rgbOverrideColor = {120, 0, 255};
  } else if (value == "ORANGE") {
    rgbOverrideColor = {255, 95, 0};
  } else {
    Serial.println("ERR:RGB");
    return;
  }

  rgbOverrideActive = true;
  Serial.println("ACK:RGB");
}

bool parseAudioLevel(const String &value, int &parsedLevel) {
  if (value.length() == 0) {
    return false;
  }
  for (unsigned int index = 0; index < value.length(); index++) {
    if (!isDigit(value[index])) {
      return false;
    }
  }

  parsedLevel = constrain(value.toInt(), 0, 255);
  return true;
}

void setAnimationMode(String mode) {
  mode.trim();
  mode.toUpperCase();

  if (mode == "IDLE") {
    currentState = IDLE;
  } else if (mode == "LISTENING") {
    currentState = LISTENING;
  } else if (mode == "THINKING" || mode == "TRANSCRIBING") {
    currentState = THINKING;
  } else if (mode == "SPEAKING") {
    currentState = SPEAKING;
  } else {
    return;
  }

  hostAnimationControl = true;
  messageActive = false;
  displayMessage = "";
  audioLevel = 0;
  lastAudioLevelTime = currentState == SPEAKING ? millis() : 0;
  if (!bootAnimationActive) {
    updateDisplay();
  }
}

// Protocol: DISPLAY:<text> retains ACK:DISPLAY; ANIM:<mode> changes display mode;
// LEVEL:<0..255> updates speech intensity and is intentionally unacknowledged.
void processSerialInput() {
  while (Serial.available()) {
    char character = Serial.read();
    if (character == '\n') {
      incomingMessage.trim();
      if (incomingMessage.startsWith("DISPLAY:")) {
        showPCMessage(incomingMessage.substring(8));
      } else if (incomingMessage.startsWith("ANIM:")) {
        setAnimationMode(incomingMessage.substring(5));
      } else if (incomingMessage.startsWith("MODE:")) {
        processModeCommand(incomingMessage.substring(5));
      } else if (incomingMessage.startsWith("RGB:")) {
        processRgbCommand(incomingMessage.substring(4));
      } else if (incomingMessage.startsWith("LEVEL:")) {
        int parsedLevel = 0;
        if (parseAudioLevel(incomingMessage.substring(6), parsedLevel)) {
          audioLevel = parsedLevel;
          lastAudioLevelTime = millis();
        }
      }
      incomingMessage = "";
    } else if (character != '\r' && incomingMessage.length() < 100) {
      incomingMessage += character;
    }
  }
}

int currentSpeakingLevel(unsigned long now) {
  if (now - lastAudioLevelTime > 300) {
    float pulse = (sin((float)now / 180.0f) + 1.0f) * 0.5f;
    return 40 + (int)(pulse * 175.0f);
  }
  return audioLevel;
}

void renderListeningAnimation(unsigned long now) {
  static const char *dots[] = {"", ".", "..", "..."};
  uint8_t frame = (now / 250) % 4;
  lcd.setCursor(9, 1);
  lcd.print("       ");
  lcd.setCursor(9, 1);
  lcd.print(dots[frame]);
}

void renderThinkingAnimation(unsigned long now) {
  static const char *dots[] = {"", ".", "..", "..."};
  uint8_t frame = (now / 220) % 4;
  lcd.setCursor(10, 1);
  lcd.print("      ");
  lcd.setCursor(10, 1);
  lcd.print(dots[frame]);
}

void renderSpeakingAnimation(unsigned long now) {
  int level = currentSpeakingLevel(now);
  float intensity = (float)level / 255.0f;
  lcd.setCursor(0, 1);
  for (uint8_t column = 0; column < 16; column++) {
    float wave = fabs(sin((float)now / 145.0f + column * 0.72f));
    int height = (int)(wave * (1.0f + intensity * 4.0f) + 0.3f);
    height = constrain(height, 0, 5);
    lcd.write((uint8_t)height);
  }
}

void updateAnimationDisplay() {
  unsigned long now = millis();
  if (
    currentState == SPEAKING
    && now - lastAudioLevelTime > 2000
  ) {
    currentState = IDLE;
    messageActive = false;
    updateDisplay();
  }
  if (bootAnimationActive || now - lastLcdAnimationUpdate < lcdAnimationInterval) {
    return;
  }
  lastLcdAnimationUpdate = now;

  switch (currentState) {
    case LISTENING:
      renderListeningAnimation(now);
      break;
    case THINKING:
      renderThinkingAnimation(now);
      break;
    case SPEAKING:
      renderSpeakingAnimation(now);
      break;
    case IDLE:
      break;
  }
}

void approachColor(uint8_t &current, uint8_t target) {
  if (current == target) {
    return;
  }
  int difference = (int)target - current;
  int step = max(1, abs(difference) / 5);
  current = (uint8_t)(current + (difference > 0 ? step : -step));
}

void updateRGB() {
  unsigned long now = millis();
  if (now - lastRgbUpdate < rgbUpdateInterval) {
    return;
  }
  lastRgbUpdate = now;

  if (rgbOverrideActive) {
    targetRGB = rgbOverrideColor;
  } else if (currentState == LISTENING) {
    float pulse = (sin((float)now / 360.0f) + 1.0f) * 0.5f;
    targetRGB = {0, (uint8_t)(145 + pulse * 90), 20};
  } else if (currentState == THINKING) {
    float pulse = (sin((float)now / 420.0f) + 1.0f) * 0.5f;
    targetRGB = {220, (uint8_t)(75 + pulse * 100), 0};
  } else if (currentState == SPEAKING) {
    int level = currentSpeakingLevel(now);
    targetRGB = {
      (uint8_t)(45 + level * 210 / 255),
      (uint8_t)(8 + level * 80 / 255),
      (uint8_t)(255 - level * 115 / 255)
    };
  } else {
    targetRGB = {0, 0, 255};
  }

  approachColor(currentRGB.red, targetRGB.red);
  approachColor(currentRGB.green, targetRGB.green);
  approachColor(currentRGB.blue, targetRGB.blue);
  analogWrite(RED_PIN, currentRGB.red);
  analogWrite(GREEN_PIN, currentRGB.green);
  analogWrite(BLUE_PIN, currentRGB.blue);
}

void handleScrolling() {
  if (!messageActive || currentState != IDLE || bootAnimationActive) {
    return;
  }

  unsigned long now = millis();
  int maxPosition = max(0, (int)displayMessage.length() - 32);
  if (now - lastScrollTime < scrollInterval) {
    return;
  }

  lastScrollTime = now;
  if (scrollPosition < maxPosition) {
    scrollPosition++;
    renderMessage();
  } else {
    messageActive = false;
    updateDisplay();
  }
}

void startBootAnimation() {
  lcd.clear();
  lcd.setCursor(0, 0);
  lcd.print("SELENA");
  lcd.setCursor(0, 1);
  lcd.print("BOOTING...");
  bootStartedAt = millis();
}

void handleBootAnimation() {
  if (!bootAnimationActive) {
    return;
  }

  unsigned long elapsed = millis() - bootStartedAt;
  if (elapsed < 1200) {
    return;
  }

  if (!bootProgressStarted) {
    bootProgressStarted = true;
    lcd.clear();
    lcd.setCursor(0, 0);
    lcd.print("Initializing");
  }

  int progress = min(16, (int)((elapsed - 1200) / 100));
  if (progress != displayedBootProgress && millis() - lastBootUpdate >= 50) {
    displayedBootProgress = progress;
    lastBootUpdate = millis();
    lcd.setCursor(0, 1);
    for (int index = 0; index < 16; index++) {
      lcd.print(index < progress ? (char)255 : ' ');
    }
  }

  if (elapsed >= 2800) {
    bootAnimationActive = false;
    updateDisplay();
    Serial.println("CYBERDECK READY");
  }
}

void handleButton() {
  int reading = digitalRead(BUTTON_PIN);
  if (reading != lastButtonState) {
    lastDebounceTime = millis();
  }

  if (millis() - lastDebounceTime > debounceDelay) {
    if (reading != stableButtonState) {
      stableButtonState = reading;
      if (stableButtonState == LOW) {
        buttonPressed = true;
        buttonPressedAt = millis();
      } else if (buttonPressed) {
        const unsigned long heldMilliseconds = millis() - buttonPressedAt;
        Serial.print("BUTTON:");
        Serial.println(heldMilliseconds);
        buttonPressed = false;
      }
    }
  }
  lastButtonState = reading;
}

void setup() {
  Serial.begin(115200);
  pinMode(BUTTON_PIN, INPUT_PULLUP);
  pinMode(RED_PIN, OUTPUT);
  pinMode(GREEN_PIN, OUTPUT);
  pinMode(BLUE_PIN, OUTPUT);
  analogWrite(RED_PIN, 0);
  analogWrite(GREEN_PIN, 0);
  analogWrite(BLUE_PIN, 0);

  Wire.begin(21, 22);
  lcd.init();
  lcd.backlight();
  installCustomCharacters();
  startBootAnimation();
}

void loop() {
  processSerialInput();
  handleButton();
  handleBootAnimation();
  handleScrolling();
  updateAnimationDisplay();
  updateRGB();
}
