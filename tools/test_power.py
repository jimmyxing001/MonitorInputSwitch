# -*- coding: utf-8 -*-
"""271V8 电源控制测试（严格按 EDID PHLC213 定位，含自动恢复闭环）

用法：
  python tools/test_power.py status     只读查看 0xD6 / 0xB6
  python tools/test_power.py sc         系统级 SC_MONITORPOWER 待机 4 秒后自动恢复
  python tools/test_power.py off4       DDC 0xD6=0x04 关闭，尝试 0x01 软件唤醒
  python tools/test_power.py off5       DDC 0xD6=0x05 彻底关闭，尝试 0x01 软件唤醒
  python tools/test_power.py all        依次执行 sc -> off4 -> (若唤醒成功) off5
"""
import ctypes
import sys
import time
from ctypes import wintypes

sys.path.insert(0, __file__.rsplit("\\", 1)[0].rsplit("/", 1)[0])
from ddc_caps import (  # noqa: E402
    monitors, edid_by_device, dxva2, err, PHYSICAL_MONITOR,
)

TARGET_EDID = "PHLC213"  # PHL 271V8
WM_SYSCOMMAND = 0x0112
SC_MONITORPOWER = 0xF170
HWND_BROADCAST = 0xFFFF
SMTO_ABORTIFHUNG = 0x0002

user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.SendMessageTimeoutW.argtypes = [
    wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
    wintypes.UINT, wintypes.UINT, ctypes.POINTER(wintypes.DWORD),
]


def find_target():
    for hmon, dev in monitors():
        edid, _ = edid_by_device(dev)
        if edid != TARGET_EDID:
            continue
        cnt = wintypes.DWORD(0)
        if not dxva2.GetNumberOfPhysicalMonitorsFromHMONITOR(hmon, ctypes.byref(cnt)) or cnt.value == 0:
            continue
        pms = (PHYSICAL_MONITOR * cnt.value)()
        if dxva2.GetPhysicalMonitorsFromHMONITOR(hmon, cnt.value, pms):
            # 本机 Intel 驱动填充的 hPhysicalMonitor 为 0，dxva2 读写在该句柄下仍有效
            h = pms[0].hPhysicalMonitor
            return (0 if h is None else h), dev
    return None, None


def get_vcp(handle, code):
    t, v, mx = wintypes.DWORD(), wintypes.DWORD(), wintypes.DWORD()
    ok = dxva2.GetVCPFeatureAndVCPFeatureReply(handle, code, ctypes.byref(t),
                                               ctypes.byref(v), ctypes.byref(mx))
    return ok, v.value, err(ctypes.get_last_error())


def set_vcp(handle, code, value):
    ok = dxva2.SetVCPFeature(handle, code, value)
    return ok, err(ctypes.get_last_error())


def show_state(tag, handle):
    ok, val, e = get_vcp(handle, 0xD6)
    s1 = "0xD6=0x%04X" % val if ok else "0xD6 FAIL(%s)" % e
    ok2, val2, e2 = get_vcp(handle, 0xB6)
    s2 = "0xB6=0x%04X" % val2 if ok2 else "0xB6 FAIL(%s)" % e2
    ok3, val3, e3 = get_vcp(handle, 0x60)
    s3 = "0x60=0x%04X" % val3 if ok3 else "0x60 FAIL(%s)" % e3
    print("  [%s] %s | %s | %s" % (tag, s1, s2, s3), flush=True)
    return ok


def sc_power(cmd):
    res = wintypes.DWORD()
    ok = user32.SendMessageTimeoutW(HWND_BROADCAST, WM_SYSCOMMAND,
                                    SC_MONITORPOWER, cmd,
                                    SMTO_ABORTIFHUNG, 3000, ctypes.byref(res))
    print("  SC_MONITORPOWER(%d): sent=%s result=%d%s" % (
        cmd, bool(ok), res.value, "" if ok else " err=" + err(ctypes.get_last_error())), flush=True)
    return bool(ok)


def test_sc(handle):
    print("\n=== 测试 A：系统级 SC_MONITORPOWER 待机（影响所有屏幕，4 秒后自动恢复）===", flush=True)
    show_state("before", handle)
    sc_power(2)
    time.sleep(4)
    show_state("during(待机中)", handle)
    sc_power(-1)
    time.sleep(1.5)
    ok = show_state("after(恢复后)", handle)
    print("  结论：广播已发送且恢复后 DDC 正常；若 during 的 0xD6 仍为 0x0001，说明本次未真正进入 DPMS 待机", flush=True)
    return ok


def test_off(handle, value, label):
    print("\n=== 测试 %s：DDC 0xD6=0x%02X（%s）===" % (label, value, "关闭/DPMS Off" if value == 4 else "彻底关闭(只写)"), flush=True)
    show_state("before", handle)
    ok, e = set_vcp(handle, 0xD6, value)
    print("  SetVCP(0xD6, 0x%02X): ok=%s err=%s" % (value, ok, e if not ok else "OK"), flush=True)
    if not ok:
        print("  结论：写入失败，未执行唤醒尝试", flush=True)
        return False
    time.sleep(2)
    alive = show_state("after 2s", handle)
    time.sleep(2)
    print("  尝试软件唤醒 SetVCP(0xD6, 0x01)（最多 3 次）...", flush=True)
    woke = False
    for i in range(1, 4):
        ok1, e1 = set_vcp(handle, 0xD6, 0x01)
        print("    第 %d 次: ok=%s err=%s" % (i, ok1, e1 if not ok1 else "OK"), flush=True)
        time.sleep(1)
        if ok1:
            woke = True
            break
    time.sleep(1)
    resumed = show_state("after wake", handle)
    if resumed:
        print("  结论：软件可唤醒（0x01 生效）", flush=True)
    elif woke:
        print("  结论：0x01 写入返回成功，但读回仍无响应——请观察屏幕是否已亮", flush=True)
    else:
        print("  结论：软件无法唤醒，需按显示器物理电源键或重新给信号", flush=True)
    return resumed


def main():
    handle, dev = find_target()
    if dev is None:
        print("未找到 EDID=%s 的显示器，测试终止（不会对其他显示器执行任何写入）" % TARGET_EDID)
        return
    print("目标锁定：%s | EDID=%s" % (dev, TARGET_EDID), flush=True)
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "status":
        show_state("status", handle)
    elif cmd == "sc":
        test_sc(handle)
    elif cmd == "off4":
        test_off(handle, 0x04, "B")
    elif cmd == "off5":
        test_off(handle, 0x05, "C")
    elif cmd == "all":
        test_sc(handle)
        time.sleep(1)
        if test_off(handle, 0x04, "B"):
            time.sleep(1)
            test_off(handle, 0x05, "C")
        else:
            print("\n跳过 0x05 测试：0x04 后软件已无法唤醒。请先按显示器物理键恢复 271V8。")
    else:
        print("未知命令:", cmd)


if __name__ == "__main__":
    main()
