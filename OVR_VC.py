# -*- coding: utf-8 -*-
# SteamVR Virtual Cockpit の入口 (0.1.68, #27)。open-vr-joystick.py の代わり。
# 起動: app フォルダで  ..\runtime\python.exe OVR_VC.py  (VC.bat がやる)。wheel.py (wx・numpy・使わないモード) は通さない。
import openvr
import steam_vr_wheel.VC_joystick

if __name__ == '__main__':
    try:
        steam_vr_wheel.VC_joystick.main()
    except (Exception, openvr.OpenVRError) as e:
        import traceback
        traceback.print_exc()
        input()
