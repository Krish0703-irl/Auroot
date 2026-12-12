"""Windows Core Audio access: list outputs, read properties, volume, default output.

Windows only (comtypes + pycaw). Every call is made from the interface thread, where
comtypes has already initialised COM.
"""
import ctypes
from ctypes import POINTER, c_int, c_uint32, c_void_p, c_wchar_p, cast

import comtypes
from comtypes import CLSCTX_ALL, COMMETHOD, GUID, HRESULT, IUnknown
from pycaw.constants import CLSID_MMDeviceEnumerator
from pycaw.pycaw import IAudioEndpointVolume, IMMDeviceEnumerator

E_RENDER, E_CAPTURE = 0, 1
ROLES = (0, 1, 2)  # eConsole, eMultimedia, eCommunications
DEVICE_STATE_ACTIVE = 1
STGM_READ = 0
VT_UI4, VT_LPWSTR = 19, 31

_DEVICE = "{a45c254e-df1c-4efd-8020-67d146a850e0}"
PROPERTIES = {
    (_DEVICE, 14): "name",                                         # FriendlyName
    ("{026e516e-b814-414b-83cd-856d6fef4822}", 2): "interface_name",  # adapter name
    (_DEVICE, 24): "enumerator",                                   # EnumeratorName
    ("{1da5d803-d492-4edd-8c23-e0c0ffee7f0e}", 0): "form_factor",   # FormFactor
}


class IPolicyConfig(IUnknown):
    """Undocumented but long-stable interface Windows' own Sound panel uses to set the
    default device. Only SetDefaultEndpoint is called; the others keep the vtable order."""
    _iid_ = GUID("{f8679f50-850a-41cf-9c72-430f290290c8}")
    _methods_ = [COMMETHOD([], HRESULT, name, (["in"], c_void_p)) for name in (
        "GetMixFormat", "GetDeviceFormat", "ResetDeviceFormat", "SetDeviceFormat",
        "GetProcessingPeriod", "SetProcessingPeriod", "GetShareMode", "SetShareMode",
        "GetPropertyValue", "SetPropertyValue")] + [
        COMMETHOD([], HRESULT, "SetDefaultEndpoint", (["in"], c_wchar_p), (["in"], c_int)),
        COMMETHOD([], HRESULT, "SetEndpointVisibility", (["in"], c_wchar_p), (["in"], c_int)),
    ]


CLSID_PolicyConfigClient = GUID("{870af99c-171d-4f9e-af0d-e63df40c2bc9}")


def _enumerator():
    return comtypes.CoCreateInstance(CLSID_MMDeviceEnumerator, IMMDeviceEnumerator,
                                     comtypes.CLSCTX_INPROC_SERVER)


def _variant(pv):
    """Read the two PROPVARIANT types used here without relying on pycaw's helpers."""
    data = ctypes.addressof(pv) + 8  # vt + 3 reserved WORDs, then the value
    if pv.vt == VT_UI4:
        return cast(data, POINTER(c_uint32)).contents.value
    if pv.vt == VT_LPWSTR:
        return cast(data, POINTER(c_wchar_p)).contents.value
    return None


def _properties(device):
    found = {}
    store = device.OpenPropertyStore(STGM_READ)
    for i in range(store.GetCount()):
        key = store.GetAt(i)
        name = PROPERTIES.get((str(key.fmtid).lower(), key.pid))
        if name:
            try:
                found[name] = _variant(store.GetValue(key))
            except comtypes.COMError:
                pass
    return found


def _volume_iface(device):
    iface = device.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
    return cast(iface, POINTER(IAudioEndpointVolume))


def list_endpoints(flow=E_RENDER):
    """Active endpoints of one direction, as dicts (see devices.py)."""
    out = []
    collection = _enumerator().EnumAudioEndpoints(flow, DEVICE_STATE_ACTIVE)
    for i in range(collection.GetCount()):
        device = collection.Item(i)
        ep = {"id": device.GetId(), **_properties(device)}
        if flow == E_RENDER:
            try:
                vol = _volume_iface(device)
                ep["volume"] = vol.GetMasterVolumeLevelScalar()
                ep["muted"] = bool(vol.GetMute())
            except comtypes.COMError:
                pass
        out.append(ep)
    return out


def default_render_id():
    try:
        return _enumerator().GetDefaultAudioEndpoint(E_RENDER, 1).GetId()
    except comtypes.COMError:
        return None


def set_default_render(endpoint_id):
    policy = comtypes.CoCreateInstance(CLSID_PolicyConfigClient, IPolicyConfig, CLSCTX_ALL)
    for role in ROLES:
        policy.SetDefaultEndpoint(endpoint_id, role)


def set_volume(endpoint_id, fraction):
    device = _enumerator().GetDevice(endpoint_id)
    _volume_iface(device).SetMasterVolumeLevelScalar(max(0.0, min(1.0, fraction)), None)
