// MouseSense V3. All calls and the Windows message loop run on Tk's UI thread.
#define WIN32_LEAN_AND_MEAN
#define _WIN32_WINNT 0x0601
#include <windows.h>
#include <stdint.h>

#define API extern "C" __declspec(dllexport)
namespace {
HWND receiver;
HANDLE selected;
bool counting;
int errorCode;
uint64_t reports;

constexpr bool movement(bool matches, USHORT flags, LONG dx, LONG dy) {
    return matches && !(flags & MOUSE_MOVE_ABSOLUTE) && (dx != 0 || dy != 0);
}
static_assert(movement(true, 0, -2, 0));
static_assert(movement(true, MOUSE_MOVE_NOCOALESCE, 0, 1));
static_assert(!movement(false, 0, 1, 1));
static_assert(!movement(true, MOUSE_MOVE_ABSOLUTE, 1, 1));
static_assert(!movement(true, 0, 0, 0));

LRESULT CALLBACK receive(HWND window, UINT msg, WPARAM wp, LPARAM lp) {
    if (msg == WM_INPUT_DEVICE_CHANGE && wp == GIDC_REMOVAL &&
        reinterpret_cast<HANDLE>(lp) == selected) {
        errorCode = 1;
        counting = false;
    }
    if (msg == WM_INPUT && counting) {
        RAWINPUT packet{};
        UINT bytes = sizeof(packet);
        UINT read = GetRawInputData(reinterpret_cast<HRAWINPUT>(lp), RID_INPUT,
                                   &packet, &bytes, sizeof(RAWINPUTHEADER));
        if (read == UINT(-1) || read < sizeof(RAWINPUTHEADER) + sizeof(RAWMOUSE)) {
            errorCode = 2;
            counting = false;
        } else if (packet.header.dwType == RIM_TYPEMOUSE) {
            const RAWMOUSE& mouse = packet.data.mouse;
            if (movement(packet.header.hDevice == selected, mouse.usFlags,
                         mouse.lLastX, mouse.lLastY)) ++reports;
        }
    }
    return DefWindowProcW(window, msg, wp, lp);
}
}

API int open_reader() {
    if (receiver) return 1;
    WNDCLASSW wc{};
    wc.hInstance = GetModuleHandleW(nullptr);
    wc.lpfnWndProc = receive;
    wc.lpszClassName = L"MouseSenseV3RawInput";
    if (!RegisterClassW(&wc) && GetLastError() != ERROR_CLASS_ALREADY_EXISTS) return 0;
    receiver = CreateWindowExW(0, wc.lpszClassName, L"", 0, 0, 0, 0, 0,
                               HWND_MESSAGE, nullptr, wc.hInstance, nullptr);
    if (!receiver) return 0;
    // Foreground only. Windows still handles the normal pointer.
    RAWINPUTDEVICE device{1, 2, RIDEV_DEVNOTIFY, receiver};
    if (RegisterRawInputDevices(&device, 1, sizeof(device))) return 1;
    DestroyWindow(receiver);
    receiver = nullptr;
    return 0;
}

API void close_reader() {
    if (!receiver) return;
    counting = false;
    selected = nullptr;
    RAWINPUTDEVICE device{1, 2, RIDEV_REMOVE, nullptr};
    RegisterRawInputDevices(&device, 1, sizeof(device));
    DestroyWindow(receiver);
    receiver = nullptr;
}

API int list_mice(HANDLE* output, UINT capacity) {
    UINT n = 0;
    if (GetRawInputDeviceList(nullptr, &n, sizeof(RAWINPUTDEVICELIST)) == UINT(-1)) return -1;
    if (!n) return 0;
    auto* devices = static_cast<RAWINPUTDEVICELIST*>(
        HeapAlloc(GetProcessHeap(), 0, sizeof(RAWINPUTDEVICELIST) * n));
    if (!devices) return -1;
    UINT size = GetRawInputDeviceList(devices, &n, sizeof(*devices));
    int found = 0;
    if (size == UINT(-1)) found = -1;
    else for (UINT i = 0; i < size; ++i) {
        if (devices[i].dwType != RIM_TYPEMOUSE) continue;
        if (UINT(found) == capacity) { found = -1; break; }
        output[found++] = devices[i].hDevice;
    }
    HeapFree(GetProcessHeap(), 0, devices);
    return found;
}

API int device_name(HANDLE device, wchar_t* output, UINT chars) {
    return GetRawInputDeviceInfoW(device, RIDI_DEVICENAME, output, &chars) != UINT(-1);
}

API int select_mouse(HANDLE device) {
    counting = false;
    RID_DEVICE_INFO info{};
    UINT bytes = info.cbSize = sizeof(info);
    if (GetRawInputDeviceInfoW(device, RIDI_DEVICEINFO, &info, &bytes) == UINT(-1)
        || info.dwType != RIM_TYPEMOUSE) return 0;
    selected = device;
    errorCode = 0;
    return 1;
}

API int reader_status() { return errorCode; }
API void begin_count() {
    reports = 0;
    counting = selected && !errorCode;
}
API uint64_t end_count() {
    counting = false;
    return reports;
}
