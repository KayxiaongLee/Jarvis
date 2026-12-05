// Desktop Buddy - round display test
//
// Board:   Seeed XIAO ESP32S3 (Sense kit)
// Display: 1.28" GC9A01 240x240 round TFT, 7 pins (VCC GND SCL SDA DC CS RST)
// Library: LovyanGFX (already installed)
//
// What it does:
//   1. Colour check: fills the screen red, green, blue, then white, with the
//      name of each colour written on it. If the colour you see does not match
//      the word, see the troubleshooting notes in README.md.
//   2. Animated eyes: blinking, glancing around, and changing mood every few
//      seconds. You can also type a letter in the Serial Monitor (115200 baud):
//        n = normal   h = happy   s = sleepy   a = angry   b = blink
//        l = look left   r = look right   c = look centre
//
// Wiring (display -> XIAO):
//   VCC -> 3V3    GND -> GND
//   SCL -> D8     SDA -> D10
//   DC  -> D3     CS  -> D1     RST -> D0

#include <LovyanGFX.hpp>

// ---- Pins (GPIO numbers, not D-numbers) ----
constexpr int PIN_SCLK = 7;  // D8
constexpr int PIN_MOSI = 9;  // D10
constexpr int PIN_DC   = 4;  // D3
constexpr int PIN_CS   = 2;  // D1
constexpr int PIN_RST  = 1;  // D0

// If colours come out swapped (red shows as blue), flip this to true.
constexpr bool SWAP_RED_BLUE = false;
// If the screen looks like a photo negative, flip this to false.
constexpr bool INVERT_COLOURS = true;

class LGFX : public lgfx::LGFX_Device {
  lgfx::Panel_GC9A01 _panel;
  lgfx::Bus_SPI _bus;

 public:
  LGFX() {
    {
      auto cfg = _bus.config();
      cfg.spi_host = SPI2_HOST;
      cfg.spi_mode = 0;
      cfg.freq_write = 40000000;  // 40 MHz. Drop to 20000000 if the picture is noisy.
      cfg.freq_read = 16000000;
      cfg.spi_3wire = true;       // The display has no data-out line.
      cfg.use_lock = true;
      cfg.dma_channel = SPI_DMA_CH_AUTO;
      cfg.pin_sclk = PIN_SCLK;
      cfg.pin_mosi = PIN_MOSI;
      cfg.pin_miso = -1;
      cfg.pin_dc = PIN_DC;
      _bus.config(cfg);
      _panel.setBus(&_bus);
    }
    {
      auto cfg = _panel.config();
      cfg.pin_cs = PIN_CS;
      cfg.pin_rst = PIN_RST;
      cfg.pin_busy = -1;
      cfg.panel_width = 240;
      cfg.panel_height = 240;
      cfg.offset_x = 0;
      cfg.offset_y = 0;
      cfg.offset_rotation = 0;
      cfg.readable = false;
      cfg.invert = INVERT_COLOURS;
      cfg.rgb_order = SWAP_RED_BLUE;
      cfg.dlen_16bit = false;
      cfg.bus_shared = false;
      _panel.config(cfg);
    }
    setPanel(&_panel);
  }
};

LGFX tft;
LGFX_Sprite frame(&tft);  // Off-screen buffer: draw here, then copy in one go (no flicker).

// ---- Eye state ----
enum Mood { NORMAL, HAPPY, SLEEPY, ANGRY };
const char* moodName(Mood m) {
  switch (m) {
    case HAPPY:  return "happy";
    case SLEEPY: return "sleepy";
    case ANGRY:  return "angry";
    default:     return "normal";
  }
}

Mood mood = NORMAL;
float lookX = 0, lookY = 0;          // Current gaze offset in pixels.
float targetX = 0, targetY = 0;      // Where the eyes are heading.
float openness = 1.0f;               // 1 = fully open, 0 = closed.
float lidTarget = 1.0f;              // Openness for the current mood.

uint32_t nextBlinkAt = 0, blinkStartedAt = 0;
bool blinking = false;
uint32_t nextGlanceAt = 0, nextMoodAt = 0;
bool autoMood = true;

constexpr int EYE_W = 58, EYE_H = 76, EYE_R = 22, EYE_GAP = 26;
const uint16_t EYE_COLOUR = lgfx::color565(0, 220, 255);  // Cyan.

void colourCheck() {
  struct { uint16_t colour; const char* name; uint16_t text; } steps[] = {
    {TFT_RED, "RED", TFT_WHITE},
    {TFT_GREEN, "GREEN", TFT_BLACK},
    {TFT_BLUE, "BLUE", TFT_WHITE},
    {TFT_WHITE, "WHITE", TFT_BLACK},
  };
  for (auto& s : steps) {
    tft.fillScreen(s.colour);
    tft.setTextColor(s.text);
    tft.setTextDatum(lgfx::middle_center);
    tft.setFont(&fonts::FreeSansBold18pt7b);
    tft.drawString(s.name, 120, 120);
    Serial.printf("Colour check: screen should be %s\n", s.name);
    delay(900);
  }
}

void setMood(Mood m) {
  mood = m;
  lidTarget = (m == SLEEPY) ? 0.45f : 1.0f;
  Serial.printf("Mood: %s\n", moodName(m));
}

void startBlink() {
  blinking = true;
  blinkStartedAt = millis();
}

// Draw one eye centred at (cx, cy). `left` says which side, for angled lids.
void drawEye(int cx, int cy, bool left) {
  int h = max(4, (int)(EYE_H * openness));
  int x = cx - EYE_W / 2;
  int y = cy - h / 2;
  frame.fillSmoothRoundRect(x, y, EYE_W, h, min(EYE_R, h / 2), EYE_COLOUR);

  if (mood == HAPPY && openness > 0.5f) {
    // Cover the bottom of the eye with a black curve: a smiling "^ ^" shape.
    frame.fillCircle(cx, y + h + EYE_W / 3, EYE_W * 0.75f, TFT_BLACK);
  } else if (mood == ANGRY) {
    // A slanted lid across the top, angled towards the nose.
    int inner = left ? x + EYE_W : x;
    int outer = left ? x : x + EYE_W;
    frame.fillTriangle(outer - (left ? 4 : -4), y - 4, inner + (left ? 4 : -4), y - 4,
                       inner + (left ? 4 : -4), y + h * 0.45f, TFT_BLACK);
  }
}

void drawFrame() {
  frame.fillScreen(TFT_BLACK);
  int cy = 120 + (int)lookY;
  int lx = 120 - EYE_GAP / 2 - EYE_W / 2 + (int)lookX;
  int rx = 120 + EYE_GAP / 2 + EYE_W / 2 + (int)lookX;
  drawEye(lx, cy, true);
  drawEye(rx, cy, false);
  frame.pushSprite(0, 0);
}

void handleSerial() {
  while (Serial.available()) {
    char c = Serial.read();
    switch (c) {
      case 'n': autoMood = false; setMood(NORMAL); break;
      case 'h': autoMood = false; setMood(HAPPY); break;
      case 's': autoMood = false; setMood(SLEEPY); break;
      case 'a': autoMood = false; setMood(ANGRY); break;
      case 'b': startBlink(); break;
      case 'l': targetX = -28; targetY = 0; nextGlanceAt = millis() + 4000; break;
      case 'r': targetX = 28; targetY = 0; nextGlanceAt = millis() + 4000; break;
      case 'c': targetX = 0; targetY = 0; nextGlanceAt = millis() + 4000; break;
      default: break;
    }
  }
}

void setup() {
  Serial.begin(115200);
  delay(300);
  Serial.println("\nDesktop Buddy display test starting");

  tft.init();
  tft.setRotation(0);
  tft.setBrightness(255);
  colourCheck();

  // Try the frame buffer in fast internal memory first, then in PSRAM, then
  // at lower colour depth. 240x240 at 16-bit colour is 115 KB.
  frame.setColorDepth(16);
  frame.setPsram(false);
  if (!frame.createSprite(240, 240)) {
    frame.setPsram(true);
    if (!frame.createSprite(240, 240)) {
      frame.setColorDepth(8);
      frame.createSprite(240, 240);
    }
  }
  Serial.printf("Frame buffer: %s, %d-bit colour\n",
                frame.getBuffer() ? "ok" : "FAILED", frame.getColorDepth());

  randomSeed(esp_random());
  uint32_t now = millis();
  nextBlinkAt = now + 1500;
  nextGlanceAt = now + 2500;
  nextMoodAt = now + 6000;
  Serial.println("Eyes running. Type n/h/s/a/b/l/r/c in the Serial Monitor.");
}

void loop() {
  uint32_t now = millis();
  handleSerial();

  // Blink: close over 90 ms, open over 120 ms.
  if (!blinking && now >= nextBlinkAt) {
    startBlink();
  }
  float lid = lidTarget;
  if (blinking) {
    uint32_t t = now - blinkStartedAt;
    if (t < 90) {
      lid = lidTarget * (1.0f - t / 90.0f);
    } else if (t < 210) {
      lid = lidTarget * ((t - 90) / 120.0f);
    } else {
      blinking = false;
      // Sometimes blink twice, like people do.
      nextBlinkAt = now + (random(5) == 0 ? 180 : random(2000, 5500));
    }
  }
  openness += (lid - openness) * (blinking ? 1.0f : 0.25f);

  // Glance somewhere new every few seconds, usually back to the centre.
  if (now >= nextGlanceAt) {
    if (random(3) == 0) {
      targetX = 0;
      targetY = 0;
    } else {
      targetX = random(-30, 31);
      targetY = random(-16, 17);
    }
    nextGlanceAt = now + random(1200, 3500);
  }
  lookX += (targetX - lookX) * 0.18f;
  lookY += (targetY - lookY) * 0.18f;

  // Cycle through moods on its own until you type a mood letter.
  if (autoMood && now >= nextMoodAt) {
    setMood((Mood)((mood + 1) % 4));
    nextMoodAt = now + 5000;
  }

  drawFrame();
}
