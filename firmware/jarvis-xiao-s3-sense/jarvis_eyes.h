// Jarvis's eyes on the round display, in place of XiaoZhi's emoji faces.
//
// A port of the laptop's face window (jarvis/face_sim.py), scaled from 320 to 240 pixels:
// two rounded cyan eyes on black that blink, glance around and react.
//   States (what Jarvis is doing), from XiaoZhi's status text and the bridge:
//     idle       blinks and glances around
//     listening  eyes grow a little, a ring pulses under them
//     thinking   eyes look up to the side, three dots count   (bridge sends emotion "thinking")
//     speaking   eyes bob gently
//   Moods (from the model's emotion tag, sent by the bridge as an "llm" emotion):
//     neutral, happy, sad, surprised, curious, sleepy, angry
//     A mood fades back to neutral after 12 s of being idle.
//
// Everything is drawn with plain LVGL objects (rectangles, circles, lines), moved by an LVGL
// timer about 30 times a second. The timer runs inside LVGL's own task, which already holds
// the display lock; the setters below take the lock before touching shared state.

#pragma once

#include "display/lcd_display.h"
#include "display/lvgl_display/lvgl_theme.h"
#include "assets/lang_config.h"

#include <esp_random.h>
#include <esp_timer.h>

#include <algorithm>
#include <cmath>
#include <cstring>

class JarvisEyesDisplay : public SpiLcdDisplay {
public:
    using SpiLcdDisplay::SpiLcdDisplay;

    virtual void SetupUI() override {
        if (IsSetupUICalled()) {
            return;
        }
        SpiLcdDisplay::SetupUI();

        // Black background and white text, so the eyes stand out (XiaoZhi defaults to light).
        if (auto dark = LvglThemeManager::GetInstance().GetTheme("dark")) {
            SetTheme(dark);
        }

        DisplayLockGuard lock(this);
        // The status bar sits at the top of a round screen, where it is narrow: pad it inwards
        // so the text stays visible (as XiaoZhi's Spotpear 1.28" round board does).
        lv_obj_set_style_pad_left(status_bar_, LV_HOR_RES * 0.33, 0);
        lv_obj_set_style_pad_right(status_bar_, LV_HOR_RES * 0.33, 0);
        if (emoji_box_ != nullptr) {
            lv_obj_add_flag(emoji_box_, LV_OBJ_FLAG_HIDDEN);  // XiaoZhi's emoji faces
        }

        // One full-screen layer for the face, just above the background and below the
        // status bar and subtitles.
        face_ = lv_obj_create(lv_screen_active());
        lv_obj_set_size(face_, LV_HOR_RES, LV_VER_RES);
        lv_obj_set_pos(face_, 0, 0);
        Plain(face_, lv_color_black(), LV_OPA_TRANSP);
        lv_obj_move_to_index(face_, 1);

        for (int i = 0; i < 2; i++) {
            eye_[i] = Box(kEye);
            cover_[i] = Box(lv_color_black());  // happy: a black circle over the eye's bottom
            lv_obj_set_style_radius(cover_[i], LV_RADIUS_CIRCLE, 0);
            brow_[i] = lv_line_create(face_);  // angry / sad: a thick black line across the top
            lv_obj_set_style_line_color(brow_[i], lv_color_black(), 0);
            lv_obj_set_style_line_rounded(brow_[i], false, 0);
            lv_line_set_points(brow_[i], brow_points_[i], 2);
            lv_obj_add_flag(cover_[i], LV_OBJ_FLAG_HIDDEN);
            lv_obj_add_flag(brow_[i], LV_OBJ_FLAG_HIDDEN);
        }
        ring_ = Box(lv_color_black());
        lv_obj_set_style_bg_opa(ring_, LV_OPA_TRANSP, 0);
        lv_obj_set_style_border_color(ring_, kEye, 0);
        lv_obj_set_style_border_width(ring_, 2, 0);
        lv_obj_set_style_radius(ring_, LV_RADIUS_CIRCLE, 0);
        for (int i = 0; i < 3; i++) {
            dot_[i] = Box(kDim);
            lv_obj_set_style_radius(dot_[i], LV_RADIUS_CIRCLE, 0);
            lv_obj_set_size(dot_[i], 10, 10);
            lv_obj_set_pos(dot_[i], kCenter - 23 + i * 18, kDotsY - 5);
        }

        double now = Now();
        next_blink_ = now + 2;
        next_glance_ = now + 3;
        timer_ = lv_timer_create(
            [](lv_timer_t* t) { static_cast<JarvisEyesDisplay*>(lv_timer_get_user_data(t))->Tick(); },
            33, this);
    }

    // XiaoZhi's status text tells us what the device is doing.
    virtual void SetStatus(const char* status) override {
        SpiLcdDisplay::SetStatus(status);
        DisplayLockGuard lock(this);
        thinking_ = false;
        if (strcmp(status, Lang::Strings::LISTENING) == 0) {
            state_ = kListening;
        } else if (strcmp(status, Lang::Strings::SPEAKING) == 0) {
            state_ = kSpeaking;
        } else {
            state_ = kIdle;  // standby, connecting, errors, start-up messages
        }
    }

    // Emotions come from the bridge (Jarvis's moods, or "thinking") and from XiaoZhi itself
    // ("neutral" on each state change, a robot icon at start-up). Unknown names count as
    // neutral, and a few of XiaoZhi's own emotion names are mapped to the nearest mood.
    virtual bool SetEmotion(const char* emotion) override {
        if (emotion == nullptr) {
            return false;
        }
        DisplayLockGuard lock(this);
        if (strcmp(emotion, "thinking") == 0) {
            thinking_ = true;
            return true;
        }
        thinking_ = false;
        mood_ = MoodFromName(emotion);
        mood_since_ = Now();
        return true;
    }

private:
    enum State { kIdle, kListening, kSpeaking };
    enum Mood { kNeutral, kHappy, kSad, kSurprised, kCurious, kSleepy, kAngry };

    static constexpr int kSize = 240;
    static constexpr int kCenter = kSize / 2;
    static constexpr float kEyeW = 46, kEyeH = 60, kEyeGap = 22;  // face_sim.py x 0.75
    static constexpr int kDotsY = 184, kRingY = 191;
    static constexpr double kMoodHoldS = 12;
    const lv_color_t kEye = lv_color_hex(0x00DCFF);
    const lv_color_t kDim = lv_color_hex(0x1A1A1A);

    lv_obj_t* face_ = nullptr;
    lv_obj_t* eye_[2] = {};
    lv_obj_t* cover_[2] = {};
    lv_obj_t* brow_[2] = {};
    lv_point_precise_t brow_points_[2][2] = {};
    lv_obj_t* ring_ = nullptr;
    lv_obj_t* dot_[3] = {};
    lv_timer_t* timer_ = nullptr;

    State state_ = kIdle;
    bool thinking_ = false;
    Mood mood_ = kNeutral;
    double mood_since_ = 0;
    float look_x_ = 0, look_y_ = 0, target_x_ = 0, target_y_ = 0, open_ = 1;
    double next_blink_ = 0, blink_start_ = -1, next_glance_ = 0;

    static double Now() { return esp_timer_get_time() / 1e6; }
    static float Uniform(float a, float b) { return a + (b - a) * (esp_random() / 4294967295.0f); }

    static Mood MoodFromName(const char* e) {
        auto is = [e](const char* name) { return strcmp(e, name) == 0; };
        if (is("happy") || is("laughing") || is("funny") || is("loving") || is("winking") ||
            is("cool") || is("relaxed") || is("delicious") || is("kissy") || is("confident") ||
            is("silly")) return kHappy;
        if (is("sad") || is("crying") || is("embarrassed")) return kSad;
        if (is("surprised") || is("shocked") || is("astonished")) return kSurprised;
        if (is("curious") || is("confused")) return kCurious;
        if (is("sleepy")) return kSleepy;
        if (is("angry")) return kAngry;
        return kNeutral;
    }

    static void Plain(lv_obj_t* obj, lv_color_t color, lv_opa_t opa) {
        lv_obj_set_style_bg_color(obj, color, 0);
        lv_obj_set_style_bg_opa(obj, opa, 0);
        lv_obj_set_style_border_width(obj, 0, 0);
        lv_obj_set_style_pad_all(obj, 0, 0);
        lv_obj_set_style_radius(obj, 0, 0);
        lv_obj_set_scrollbar_mode(obj, LV_SCROLLBAR_MODE_OFF);
        lv_obj_remove_flag(obj, LV_OBJ_FLAG_SCROLLABLE);
        lv_obj_remove_flag(obj, LV_OBJ_FLAG_CLICKABLE);
    }

    lv_obj_t* Box(lv_color_t color) {
        lv_obj_t* obj = lv_obj_create(face_);
        Plain(obj, color, LV_OPA_COVER);
        return obj;
    }

    void Tick() {
        double now = Now();
        State state = state_;
        bool thinking = thinking_;
        if (mood_ != kNeutral && state == kIdle && !thinking && now - mood_since_ > kMoodHoldS) {
            mood_ = kNeutral;
        }
        Animate(now, state, thinking);
        Draw(now, state, thinking);
    }

    void Animate(double now, State state, bool thinking) {
        // Blinking.
        float lid = mood_ == kSleepy ? 0.45f : 1.0f;
        if (blink_start_ < 0 && now >= next_blink_ && !thinking) {
            blink_start_ = now;
        }
        if (blink_start_ >= 0) {
            double t = now - blink_start_;
            if (t < 0.09) {
                lid *= 1 - t / 0.09;
            } else if (t < 0.21) {
                lid *= (t - 0.09) / 0.12;
            } else {
                blink_start_ = -1;
                next_blink_ = now + (Uniform(0, 1) < 0.2f ? 0.18 : Uniform(2, 5.5));
            }
        }
        open_ += (lid - open_) * (blink_start_ >= 0 ? 1.0f : 0.3f);

        // Where to look.
        if (thinking) {
            target_x_ = 16, target_y_ = -15;  // up and to the side, as if pondering
        } else if (state == kListening || state == kSpeaking) {
            target_x_ = 0, target_y_ = 0;
        } else if (now >= next_glance_) {
            if (Uniform(0, 1) < 0.35f) {
                target_x_ = 0, target_y_ = 0;
            } else {
                target_x_ = Uniform(-22, 22), target_y_ = Uniform(-10, 10);
            }
            next_glance_ = now + Uniform(1.2, 3.5);
        }
        look_x_ += (target_x_ - look_x_) * 0.18f;
        look_y_ += (target_y_ - look_y_) * 0.18f;
    }

    void Draw(double now, State state, bool thinking) {
        float cx = kCenter + look_x_, cy = kCenter + look_y_;
        float w = kEyeW, h = kEyeH;
        if (state == kListening && !thinking) {
            w *= 1.08f, h *= 1.12f;
        }
        if (mood_ == kSurprised) {
            w *= 1.15f, h *= 1.15f;
        }
        if (state == kSpeaking && !thinking) {
            cy += 2.25f * sinf(now * 9);
        }
        for (int i = 0; i < 2; i++) {
            int side = i == 0 ? -1 : 1;
            float ex = cx + side * (kEyeGap / 2 + w / 2);
            float eh = h;
            if (mood_ == kCurious) {
                eh = h * (side < 0 ? 1.12f : 0.8f);
            }
            DrawEye(i, side, ex, cy, w, std::max(5.0f, eh * open_));
        }

        // Thinking: three dots counting. Listening: a pulsing ring.
        for (int i = 0; i < 3; i++) {
            if (thinking) {
                bool on = static_cast<int>(now * 3) % 3 >= i;
                lv_obj_set_style_bg_color(dot_[i], on ? kEye : kDim, 0);
                lv_obj_remove_flag(dot_[i], LV_OBJ_FLAG_HIDDEN);
            } else {
                lv_obj_add_flag(dot_[i], LV_OBJ_FLAG_HIDDEN);
            }
        }
        if (state == kListening && !thinking) {
            int r = static_cast<int>(7.5f + 2.25f * sinf(now * 6));
            lv_obj_set_size(ring_, 2 * r, 2 * r);
            lv_obj_set_pos(ring_, kCenter - r, kRingY - r);
            lv_obj_remove_flag(ring_, LV_OBJ_FLAG_HIDDEN);
        } else {
            lv_obj_add_flag(ring_, LV_OBJ_FLAG_HIDDEN);
        }
    }

    void DrawEye(int i, int side, float x, float y, float w, float h) {
        float r = std::min({18.0f, h / 2, w / 2});
        if (mood_ == kSurprised) {
            r = std::min(w, h) / 2;
        }
        float x0 = x - w / 2, y0 = y - h / 2, x1 = x + w / 2, y1 = y + h / 2;
        lv_obj_set_pos(eye_[i], static_cast<int>(x0), static_cast<int>(y0));
        lv_obj_set_size(eye_[i], static_cast<int>(w), static_cast<int>(h));
        lv_obj_set_style_radius(eye_[i], static_cast<int>(r), 0);

        // Happy: a black circle covering the bottom turns each eye into a smiling "^".
        if (mood_ == kHappy && open_ > 0.5f) {
            lv_obj_set_pos(cover_[i], static_cast<int>(x - w * 0.85f), static_cast<int>(y1 - h * 0.35f));
            lv_obj_set_size(cover_[i], static_cast<int>(w * 1.7f), static_cast<int>(h * 1.55f));
            lv_obj_remove_flag(cover_[i], LV_OBJ_FLAG_HIDDEN);
        } else {
            lv_obj_add_flag(cover_[i], LV_OBJ_FLAG_HIDDEN);
        }

        // Angry: the top is cut away sloping down towards the nose. Sad: sloping down outwards.
        // A thick black line whose lower edge runs from just below the top at one end to 45%
        // of the way down at the other.
        if ((mood_ == kAngry || mood_ == kSad) && open_ > 0.3f) {
            float width = h * 0.45f + 16;
            // Ends of the line: past the eye's outer edge by half the line's width, but only
            // 8 px past the inner edge, so it never reaches into the other eye.
            float inner = side < 0 ? x1 + 8 : x0 - 8;
            float outer = side < 0 ? x0 - width / 2 : x1 + width / 2;
            float low = y0 + h * 0.45f - width / 2, high = y0 + 2 - width / 2;
            brow_points_[i][0].x = outer;
            brow_points_[i][0].y = mood_ == kAngry ? high : low;
            brow_points_[i][1].x = inner;
            brow_points_[i][1].y = mood_ == kAngry ? low : high;
            lv_obj_set_style_line_width(brow_[i], static_cast<int>(width), 0);
            lv_line_set_points(brow_[i], brow_points_[i], 2);
            lv_obj_remove_flag(brow_[i], LV_OBJ_FLAG_HIDDEN);
        } else {
            lv_obj_add_flag(brow_[i], LV_OBJ_FLAG_HIDDEN);
        }
    }
};
