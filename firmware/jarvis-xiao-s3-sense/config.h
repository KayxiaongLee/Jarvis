#ifndef _BOARD_CONFIG_H_
#define _BOARD_CONFIG_H_

// Jarvis's body: Seeed XIAO ESP32-S3 Sense + 1.28" GC9A01 round display (+ MAX98357A later).
// Pin plan: docs/PLAN.md ("Pin plan"). Display pins were proven by firmware/display_test.

#include <driver/gpio.h>

// ---- Audio ----
#define AUDIO_INPUT_SAMPLE_RATE  16000
#define AUDIO_OUTPUT_SAMPLE_RATE 24000

// Built-in PDM microphone on the Sense expansion board.
#define AUDIO_MIC_PDM_CLK  GPIO_NUM_42
#define AUDIO_MIC_PDM_DATA GPIO_NUM_41
// The Sense mic is quiet: without a boost Kaylum's "Hey Buddy" (the old wake phrase) peaked at 0.12 of full scale
// (loud parts -29 dB), too quiet for the on-device wake word. x6 gave -20 dB and still no
// wake; x10 is about +20 dB.
#define AUDIO_MIC_GAIN     10

// MAX98357A amplifier (Phase 6; nothing is connected yet, so speech plays nowhere until then).
#define AUDIO_SPK_BCLK GPIO_NUM_43  // D6
#define AUDIO_SPK_LRCK GPIO_NUM_44  // D7
#define AUDIO_SPK_DOUT GPIO_NUM_6   // D5

// ---- Wi-Fi ----
// 1 = never let Wi-Fi doze (reliable on a phone hotspot, uses more power). See the .cc file.
#define WIFI_ALWAYS_AWAKE 1

// ---- Button and light ----
#define BOOT_BUTTON_GPIO  GPIO_NUM_0   // The XIAO's BOOT button: tap to talk, or Wi-Fi setup at start-up.
#define BUILTIN_LED_GPIO  GPIO_NUM_21  // The XIAO's orange user LED (on when the pin is low).

// ---- Round display: generic 1.28" GC9A01, 240x240, no backlight pin ----
#define DISPLAY_SPI_SCLK_PIN  GPIO_NUM_7   // D8
#define DISPLAY_SPI_MOSI_PIN  GPIO_NUM_9   // D10
#define DISPLAY_SPI_DC_PIN    GPIO_NUM_4   // D3
#define DISPLAY_SPI_CS_PIN    GPIO_NUM_2   // D1
#define DISPLAY_SPI_RESET_PIN GPIO_NUM_1   // D0
#define DISPLAY_SPI_SCLK_HZ   (40 * 1000 * 1000)

#define DISPLAY_WIDTH   240
#define DISPLAY_HEIGHT  240
#define DISPLAY_MIRROR_X true
#define DISPLAY_MIRROR_Y false
#define DISPLAY_SWAP_XY  false
#define DISPLAY_OFFSET_X 0
#define DISPLAY_OFFSET_Y 0
#define DISPLAY_INVERT_COLOR true
#define DISPLAY_RGB_ORDER    LCD_RGB_ELEMENT_ORDER_BGR

// ---- Camera on the Sense expansion board (OV2640/OV3660) ----
// 0 = don't start the camera. Its 20 MHz clock (XCLK) runs all the time once started. It was
// switched off while chasing Wi-Fi drop-outs; the real cause was the phone hotspot (6 Dec 2026),
// so it is back on. Check ping loss and heat after flashing.
#define CAMERA_ENABLED 1
// From Espressif's CAMERA_MODEL_XIAO_ESP32S3 pin map (arduino-esp32 camera_pins.h).
#define CAMERA_PIN_D0    GPIO_NUM_15
#define CAMERA_PIN_D1    GPIO_NUM_17
#define CAMERA_PIN_D2    GPIO_NUM_18
#define CAMERA_PIN_D3    GPIO_NUM_16
#define CAMERA_PIN_D4    GPIO_NUM_14
#define CAMERA_PIN_D5    GPIO_NUM_12
#define CAMERA_PIN_D6    GPIO_NUM_11
#define CAMERA_PIN_D7    GPIO_NUM_48
#define CAMERA_PIN_XCLK  GPIO_NUM_10
#define CAMERA_PIN_PCLK  GPIO_NUM_13
#define CAMERA_PIN_VSYNC GPIO_NUM_38
#define CAMERA_PIN_HREF  GPIO_NUM_47
#define CAMERA_PIN_SIOD  GPIO_NUM_40
#define CAMERA_PIN_SIOC  GPIO_NUM_39
#define CAMERA_PIN_PWDN  GPIO_NUM_NC
#define CAMERA_PIN_RESET GPIO_NUM_NC
#define XCLK_FREQ_HZ     20000000
// Turn photos the right way up: both true = rotated 180 degrees.
#define CAMERA_HMIRROR   true
#define CAMERA_VFLIP     true

#endif // _BOARD_CONFIG_H_
