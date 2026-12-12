"""Windows audio backend: VB-CABLE capture, WASAPI playback, Core Audio device control.

Only engine.py, devices.py and delayline.py import on any platform; wasapi.py and
router.py need Windows (comtypes, pycaw, sounddevice) and are imported lazily.
"""
