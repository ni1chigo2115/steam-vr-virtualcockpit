# -*- coding: utf-8 -*-
# 旧パッケージ名 steam_vr_wheel の橋。本人の旧い起動 (open-vr-joystick.py など) が
# import steam_vr_wheel.wheel のままでも動くよう、OVR_VC に差し替えるだけ。0.9.0 で消すか決める。
import sys
import OVR_VC
sys.modules[__name__] = OVR_VC
