# -*- coding: utf-8 -*-
# DDC/CI 只读探测：不修改任何显示器设置
# 用法:  python ddc_probe.py
# 输出：每台显示器的设备名 + 能否读取 VCP 0x10(亮度) / 0x60(输入源) + 错误码; 末尾给结论
import ctypes
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)
dxva2 = ctypes.WinDLL("dxva2", use_last_error=True)

class PHYSICAL_MONITOR(ctypes.Structure):
    _fields_ = [
        ("hPhysicalMonitor", ctypes.c_void_p),
        ("szPhysicalMonitorDescription", wintypes.WCHAR * 128),
    ]

class MONITORINFOEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
        ("szDevice", wintypes.WCHAR * 32),
    ]

MONITORENUMPROC = ctypes.WINFUNCTYPE(
    wintypes.BOOL, ctypes.c_void_p, ctypes.c_void_p,
    ctypes.POINTER(wintypes.RECT), ctypes.c_void_p,
)

dxva2.GetNumberOfPhysicalMonitorsFromHMONITOR.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD)]
dxva2.GetNumberOfPhysicalMonitorsFromHMONITOR.restype = wintypes.BOOL
dxva2.GetPhysicalMonitorsFromHMONITOR.argtypes = [ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(PHYSICAL_MONITOR)]
dxva2.GetPhysicalMonitorsFromHMONITOR.restype = wintypes.BOOL
dxva2.GetVCPFeatureAndVCPFeatureReply.argtypes = [ctypes.c_void_p, ctypes.c_ubyte, ctypes.POINTER(ctypes.c_int), ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(wintypes.DWORD)]
dxva2.GetVCPFeatureAndVCPFeatureReply.restype = wintypes.BOOL
dxva2.GetCapabilitiesStringLength.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD)]
dxva2.GetCapabilitiesStringLength.restype = wintypes.BOOL
dxva2.CapabilitiesRequestAndCapabilitiesReply.argtypes = [ctypes.c_void_p, ctypes.c_char_p, wintypes.DWORD]
dxva2.CapabilitiesRequestAndCapabilitiesReply.restype = wintypes.BOOL

def code(e):
    return "0x%08X" % (e & 0xFFFFFFFF)

hmonitors = []

@MONITORENUMPROC
def enum_proc(hmon, hdc, lprc, data):
    hmonitors.append(hmon)
    return True

user32.EnumDisplayMonitors(None, None, enum_proc, None)

ok_count = 0
fail_count = 0

for idx, hmon in enumerate(hmonitors, 1):
    mi = MONITORINFOEXW()
    mi.cbSize = ctypes.sizeof(MONITORINFOEXW)
    user32.GetMonitorInfoW(ctypes.c_void_p(hmon), ctypes.byref(mi))
    print("== [%d] %s  rect=(%d,%d)-(%d,%d)" % (
        idx, mi.szDevice, mi.rcMonitor.left, mi.rcMonitor.top, mi.rcMonitor.right, mi.rcMonitor.bottom))

    cnt = wintypes.DWORD(0)
    ok = dxva2.GetNumberOfPhysicalMonitorsFromHMONITOR(ctypes.c_void_p(hmon), ctypes.byref(cnt))
    if not ok or cnt.value == 0:
        print("   no physical monitor (err=%s)" % code(ctypes.get_last_error()))
        continue

    arr = (PHYSICAL_MONITOR * cnt.value)()
    if not dxva2.GetPhysicalMonitorsFromHMONITOR(ctypes.c_void_p(hmon), cnt.value, arr):
        print("   GetPhysicalMonitors failed (err=%s)" % code(ctypes.get_last_error()))
        continue

    for pm in arr:
        print("   physical: %s" % pm.szPhysicalMonitorDescription)
        h = pm.hPhysicalMonitor
        length = wintypes.DWORD(0)
        caps_ok = dxva2.GetCapabilitiesStringLength(h, ctypes.byref(length)) and length.value > 0
        err_caps = ctypes.get_last_error()
        print("   capabilities: %s%s" % ("OK" if caps_ok else "FAIL", "" if caps_ok else " (err=%s)" % code(err_caps)))

        monitor_ok = caps_ok
        for vcp, label in ((0x10, "brightness"), (0x60, "input source")):
            t = ctypes.c_int(0)
            cur = wintypes.DWORD(0)
            mx = wintypes.DWORD(0)
            okv = dxva2.GetVCPFeatureAndVCPFeatureReply(h, vcp, ctypes.byref(t), ctypes.byref(cur), ctypes.byref(mx))
            errv = ctypes.get_last_error()
            if okv:
                print("   VCP 0x%02X %-12s: OK  value=%d (0x%02X) max=%d" % (vcp, label, cur.value, cur.value, mx.value))
            else:
                monitor_ok = False
                print("   VCP 0x%02X %-12s: FAIL (err=%s)" % (vcp, label, code(errv)))
        if monitor_ok:
            ok_count += 1
        else:
            fail_count += 1

print()
if ok_count:
    print("RESULT: DDC/CI works on %d monitor(s)." % ok_count)
elif fail_count:
    print("RESULT: DDC/CI FAILED on all %d monitor(s). Windows cannot talk to the monitors." % fail_count)
else:
    print("RESULT: no monitors found.")
