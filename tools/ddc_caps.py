# -*- coding: utf-8 -*-
"""只读探测 DDC/CI 能力与 VCP 支持情况（Windows dxva2.dll，无第三方依赖）"""
import ctypes
import sys
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)
dxva2 = ctypes.WinDLL("dxva2", use_last_error=True)


class MONITORINFOEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
        ("szDevice", wintypes.WCHAR * 32),
    ]


class PHYSICAL_MONITOR(ctypes.Structure):
    _fields_ = [
        ("hPhysicalMonitor", wintypes.HANDLE),
        ("szPhysicalMonitorDescription", wintypes.WCHAR * 128),
    ]


class DISPLAY_DEVICEW(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("DeviceName", wintypes.WCHAR * 32),
        ("DeviceString", wintypes.WCHAR * 128),
        ("StateFlags", wintypes.DWORD),
        ("DeviceID", wintypes.WCHAR * 128),
        ("DeviceKey", wintypes.WCHAR * 128),
    ]


EP = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC,
                        ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
user32.EnumDisplayMonitors.argtypes = [wintypes.HDC, ctypes.POINTER(wintypes.RECT), EP, wintypes.LPARAM]
user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(MONITORINFOEXW)]
user32.EnumDisplayDevicesW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(DISPLAY_DEVICEW), wintypes.DWORD]
dxva2.GetNumberOfPhysicalMonitorsFromHMONITOR.argtypes = [wintypes.HMONITOR, ctypes.POINTER(wintypes.DWORD)]
dxva2.GetPhysicalMonitorsFromHMONITOR.argtypes = [wintypes.HMONITOR, wintypes.DWORD, ctypes.POINTER(PHYSICAL_MONITOR)]
dxva2.GetCapabilitiesStringLength.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
dxva2.CapabilitiesRequestAndCapabilitiesReply.argtypes = [wintypes.HANDLE, ctypes.c_char_p, wintypes.DWORD]
dxva2.GetVCPFeatureAndVCPFeatureReply.argtypes = [wintypes.HANDLE, wintypes.BYTE,
                                                  ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(wintypes.DWORD),
                                                  ctypes.POINTER(wintypes.DWORD)]
dxva2.SetVCPFeature.argtypes = [wintypes.HANDLE, wintypes.BYTE, wintypes.DWORD]


def err(e):
    return "0x%08X" % (e & 0xFFFFFFFF)


def edid_by_device(dev_name):
    """返回 (EDID产品代码, 设备描述串)"""
    base = dev_name.split("\\Monitor")[0]
    d = DISPLAY_DEVICEW()
    d.cb = ctypes.sizeof(d)
    i = 0
    while user32.EnumDisplayDevicesW(base, i, ctypes.byref(d), 0):
        parts = d.DeviceID.replace("\\", "#").split("#")
        edid = parts[1] if len(parts) >= 2 else ""
        if edid:
            return edid, d.DeviceString
        i += 1
    return "", ""


def monitors():
    result = []

    @EP
    def cb(hmon, hdc, rect, lparam):
        info = MONITORINFOEXW()
        info.cbSize = ctypes.sizeof(info)
        if user32.GetMonitorInfoW(hmon, ctypes.byref(info)):
            result.append((hmon, info.szDevice))
        return True

    user32.EnumDisplayMonitors(None, None, cb, 0)
    return result


VCP_NAMES = {
    0x02: "New control value", 0x04: "Restore factory defaults", 0x05: "Restore factory brightness/contrast",
    0x08: "Brightness white", 0x0B: "Color temperature increment", 0x0C: "Color temperature request",
    0x10: "Brightness", 0x12: "Contrast", 0x14: "Select color preset", 0x16: "Video gain: Red",
    0x18: "Video gain: Green", 0x1A: "Video gain: Blue", 0x52: "Active control", 0x54: "Input mode",
    0x60: "Input Source", 0x62: "Audio speaker volume", 0x6C: "Audio speaker select", 0x6E: "Audio speaker linked mute",
    0x70: "Audio speaker mute", 0x72: "Audio microphone volume", 0x86: "Audio microphone mute",
    0x87: "Audio line out mute", 0x8D: "Audio volume display", 0xAC: "Horizontal mirror",
    0xAE: "Vertical mirror", 0xB2: "Screen orientation", 0xB6: "Power/DPMS status(厂商自定义?)",
    0xC0: "Display usage time", 0xC6: "Application enable key", 0xC8: "Display controller type",
    0xCA: "OSD", 0xCC: "OSD Language", 0xD6: "Power Mode", 0xDA: "Scan mode",
    0xDB: "Image Mode", 0xDC: "Display Mode", 0xDF: "VCP Version", 0xE9: "Vendor specific",
    0xEB: "Vendor specific", 0xF0: "Display firmware level", 0xFD: "Monitor identification",
    0xFF: "Reset",
}


def caps_vcp_codes(caps):
    """从 capabilities 字符串解析 vcp(...) 段中的代码与取值（按括号深度截取）"""
    pos = caps.find("vcp(")
    if pos < 0:
        return {}
    start = pos + 4
    depth = 1
    end = start
    while end < len(caps) and depth > 0:
        if caps[end] == "(":
            depth += 1
        elif caps[end] == ")":
            depth -= 1
        end += 1
    seg = caps[start:end - 1]
    out = {}
    i, n = 0, len(seg)
    while i < n:
        if seg[i].isspace():
            i += 1
            continue
        if seg[i] == "(":
            i += 1
            continue
        j = i
        while j < n and not seg[j].isspace() and seg[j] != "(":
            j += 1
        tok = seg[i:j]
        k = j
        while k < n and seg[k].isspace():
            k += 1
        vals = []
        if k < n and seg[k] == "(":
            close = seg.find(")", k)
            if close < 0:
                close = n
            vals = seg[k + 1:close].split()
            i = close + 1
        else:
            i = j
        try:
            out[int(tok, 16)] = vals
        except ValueError:
            pass
    return out


def probe(handle, label, full_scan=False):
    print("=" * 72)
    print("MONITOR:", label)
    ln = wintypes.DWORD(0)
    ok = dxva2.GetCapabilitiesStringLength(handle, ctypes.byref(ln))
    print("  GetCapabilitiesStringLength: ok=%s len=%d err=%s" % (ok, ln.value, err(ctypes.get_last_error())))
    caps = ""
    if ok and 0 < ln.value < 65536:
        buf = ctypes.create_string_buffer(ln.value + 1)
        ok2 = dxva2.CapabilitiesRequestAndCapabilitiesReply(handle, buf, ln.value)
        print("  CapabilitiesRequestAndCapabilitiesReply: ok=%s err=%s" % (ok2, err(ctypes.get_last_error())))
        if ok2:
            caps = buf.value.decode("ascii", "replace")
            print("  CAPS:", caps)
            cv = caps_vcp_codes(caps)
            print("  CAPS VCP COUNT:", len(cv))
            for code in sorted(cv):
                print("    0x%02X %-32s values: %s" % (code, VCP_NAMES.get(code, "-"), " ".join(cv[code]) or "continuous/any"))
    codes = list(range(0x00, 0x100)) if full_scan else [0x10, 0x12, 0x60, 0xDB, 0xD6, 0xDA, 0xB6, 0xBC]
    supported = []
    for code in codes:
        t, v, mx = wintypes.DWORD(), wintypes.DWORD(), wintypes.DWORD()
        ok3 = dxva2.GetVCPFeatureAndVCPFeatureReply(handle, code, ctypes.byref(t),
                                                    ctypes.byref(v), ctypes.byref(mx))
        e = ctypes.get_last_error()
        if ok3:
            supported.append(code)
            if full_scan:
                print("  VCP 0x%02X %-32s OK  type=%d cur=0x%04X max=0x%04X" % (
                    code, VCP_NAMES.get(code, "-"), t.value, v.value, mx.value))
        elif not full_scan:
            print("  VCP 0x%02X: FAIL err=%s" % (code, err(e)))
    if full_scan:
        print("  READABLE VCP COUNT:", len(supported))
        print("  READABLE VCP:", " ".join("0x%02X" % c for c in supported))
    return caps, supported


def main():
    full = "--all" in sys.argv
    found = 0
    for hmon, dev in monitors():
        edid, desc = edid_by_device(dev)
        cnt = wintypes.DWORD(0)
        ok = dxva2.GetNumberOfPhysicalMonitorsFromHMONITOR(hmon, ctypes.byref(cnt))
        if not ok or cnt.value == 0:
            print("NO PHYSICAL MONITOR:", dev, "err=", err(ctypes.get_last_error()))
            continue
        pms = (PHYSICAL_MONITOR * cnt.value)()
        if not dxva2.GetPhysicalMonitorsFromHMONITOR(hmon, cnt.value, pms):
            print("GetPhysicalMonitorsFromHMONITOR FAIL:", dev, err(ctypes.get_last_error()))
            continue
        for pm in pms:
            found += 1
            probe(pm.hPhysicalMonitor, "%s | EDID=%s | %s | %s" % (dev, edid, desc, pm.szPhysicalMonitorDescription), full)
    if found == 0:
        print("未枚举到任何物理显示器")


if __name__ == "__main__":
    main()
