from .base import BaseMode
import math
import time
import pyautogui

PLAY_PAUSE_DELAY = 2      # wait time between two play/pause actions (seconds)
VOLUME_STEP_DELAY = 0.5   # wait time between two volume steps (seconds)
STABLE_FRAMES = 4         # gesture is accepted after it appears 4 frames in a row
SWIPE_DISTANCE = 0.10     # how far the finger must move to count as a swipe
SWIPE_TIME_LIMIT = 1.0    # how many seconds of finger movement we look at
SWIPE_DELAY = 1.0         # wait time between two swipes (seconds)
THUMB_STRAIGHT_RATIO = 0.9   # how straight the thumb must be (1 = fully straight)
THUMB_SIDE_MIN = 25    # thumb must point away from the hand direction by at least this angle
THUMB_SIDE_MAX = 130   # and not more than this angle

def is_finger_folded(lm, tip_id, pip_id):
    wrist = lm[0]
    tip = lm[tip_id]
    pip = lm[pip_id]
    wrist_to_tip = math.hypot(wrist.x - tip.x, wrist.y - tip.y)
    wrist_to_pip = math.hypot(wrist.x - pip.x, wrist.y - pip.y)
    return wrist_to_tip < wrist_to_pip

def is_thumb_straight(lm):
    base = lm[2]
    joint = lm[3]
    tip = lm[4]
    base_to_joint = math.hypot(base.x - joint.x, base.y - joint.y)
    joint_to_tip = math.hypot(joint.x - tip.x, joint.y - tip.y)
    base_to_tip = math.hypot(base.x - tip.x, base.y - tip.y)
    return base_to_tip > THUMB_STRAIGHT_RATIO * (base_to_joint + joint_to_tip)

def angle_between(ax, ay, bx, by):
    length_product = math.hypot(ax, ay) * math.hypot(bx, by)
    if length_product == 0:
        return 0
    cosine = max(-1, min(1, (ax * bx + ay * by) / length_product))
    return math.degrees(math.acos(cosine))


def is_thumb_to_the_side(lm):
    hand_dx = lm[9].x - lm[0].x
    hand_dy = lm[9].y - lm[0].y
    thumb_dx = lm[4].x - lm[2].x
    thumb_dy = lm[4].y - lm[2].y
    angle = angle_between(hand_dx, hand_dy, thumb_dx, thumb_dy)
    return THUMB_SIDE_MIN < angle < THUMB_SIDE_MAX


def detect_gesture(lm):
    index_folded = is_finger_folded(lm, 8, 6)
    middle_folded = is_finger_folded(lm, 12, 10)
    ring_folded = is_finger_folded(lm, 16, 14)
    pinky_folded = is_finger_folded(lm, 20, 18)

    any_folded = index_folded or middle_folded or ring_folded or pinky_folded
    others_folded = middle_folded and ring_folded and pinky_folded
    all_folded = index_folded and others_folded
    thumb_up_down = lm[4].y - lm[2].y
    thumb_left_right = lm[4].x - lm[2].x
    thumb_is_vertical = abs(thumb_up_down) > abs(thumb_left_right)
    thumb_is_straight = is_thumb_straight(lm)
    thumb_is_to_the_side = is_thumb_to_the_side(lm)

    if not any_folded:
        return "Open Palm"
    elif not index_folded and others_folded:
        return "Pointing"
    elif all_folded and thumb_is_vertical and thumb_is_straight and thumb_is_to_the_side and thumb_up_down < 0:
        return "Thumbs Up"
    elif all_folded and thumb_is_vertical and thumb_is_straight and thumb_is_to_the_side and thumb_up_down > 0:
        return "Thumbs Down"
    else:
        return "None"


class MediaMode(BaseMode):
    name = "media"
    voice_commands = [
        "play", "pause", "volume up", "volume down",
        "next", "back", "up", "down",
        "high", "low", "volume high", "volume low",
    ]

    def __init__(self, screen_w, screen_h):
        super().__init__(screen_w, screen_h)
        self.previous_gesture = "None"
        self.last_play_pause_time = 0
        self.last_volume_time = 0
        self.finger_positions = []
        self.last_swipe_time = 0
        self.swipe_text = ""
        self.recent_gestures = []
        self.confirmed_gesture = "None"

    def process(self, lm, w, h):
        detected_gesture = detect_gesture(lm)
        self.recent_gestures.append(detected_gesture)
        if len(self.recent_gestures) > STABLE_FRAMES:
            self.recent_gestures.pop(0)

        if self.recent_gestures.count(detected_gesture) == STABLE_FRAMES:
            self.confirmed_gesture = detected_gesture

        gesture = self.confirmed_gesture
        now = time.time()
        status = f"Gesture: {gesture}"

        if gesture == "Open Palm" and self.previous_gesture != "Open Palm" and now - self.last_play_pause_time > PLAY_PAUSE_DELAY:
            pyautogui.press("playpause")
            self.last_play_pause_time = now
            status = "Play/Pause"

        if gesture == "Thumbs Up" and now - self.last_volume_time > VOLUME_STEP_DELAY:
            pyautogui.press("volumeup")
            self.last_volume_time = now
            status = "Volume Up"
        elif gesture == "Thumbs Down" and now - self.last_volume_time > VOLUME_STEP_DELAY:
            pyautogui.press("volumedown")
            self.last_volume_time = now
            status = "Volume Down"

        if gesture == "Pointing":
            self.finger_positions.append((now, lm[8].x))
            while now - self.finger_positions[0][0] > SWIPE_TIME_LIMIT:
                self.finger_positions.pop(0)

            moved = lm[8].x - self.finger_positions[0][1]
            if abs(moved) > SWIPE_DISTANCE and now - self.last_swipe_time > SWIPE_DELAY:
                if moved > 0:
                    pyautogui.press("nexttrack")
                    self.swipe_text = "Swipe Right"
                else:
                    pyautogui.press("prevtrack")
                    self.swipe_text = "Swipe Left"
                self.last_swipe_time = now
                self.finger_positions.clear()
        else:
            self.finger_positions.clear()

        if now - self.last_swipe_time < SWIPE_DELAY:
            status = self.swipe_text

        self.previous_gesture = gesture
        return status

    def handle_voice(self, text):
        if text in ("play", "pause"):
            pyautogui.press("playpause")
            return "Play/Pause"
        if text in ("volume up", "volume high", "up", "high"):
            pyautogui.press("volumeup")
            return "Volume Up"
        if text in ("volume down", "down", "volume low", "low"):
            pyautogui.press("volumedown")
            return "Volume Down"
        if text == "next":
            pyautogui.press("nexttrack") 
            return "Next Track"
        if text == "back":
            pyautogui.press("prevtrack")
            return "Previous Track"
        return None

    def reset(self):
        self.previous_gesture = "None"
        self.finger_positions.clear()
        self.recent_gestures = []
        self.confirmed_gesture = "None"
