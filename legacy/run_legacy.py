# -*- coding: utf-8 -*-
# 元のモード (wheel など) の入口。0.9.0 で旧い open-vr-*.py をここに 1 本にまとめた (利用者の目につく所には置かない)。
# 起動: app フォルダで  ..\runtime\python.exe legacy\run_legacy.py <モード>
#   モード: wheel / touchwheel / doublejoystick / pad / configurator
# (joystick は VC 本体 = VC.bat。ここでは扱わない。numpy と wx は、この入口からだけ読まれる)
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # app フォルダ (OVR_VC の親)

MODES = ('wheel', 'touchwheel', 'doublejoystick', 'pad', 'configurator')


def main(argv):
    if len(argv) < 2 or argv[1] not in MODES:
        print('usage: run_legacy.py {}'.format(' | '.join(MODES)))
        return 1
    import openvr
    try:
        if argv[1] == 'configurator':
            from OVR_VC import configurator
            configurator.run()
        else:
            from OVR_VC import wheel
            wheel.main(argv[1])
    except (Exception, openvr.OpenVRError):
        import traceback
        traceback.print_exc()
        input()
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
