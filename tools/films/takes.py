"""Available take names and camera changes. Frame numbers refer to simulation time."""

SCENES = {
    "panda-reuse": "panda",
    "panda-rescan": "panda",
    "rebot-reuse": "rebot",
    "rebot-rescan": "rebot",
    "home": "home",
    "encore": "piano",
    "octaves": "piano",
    "relay": "relay",
    "fingers": "kitchen",
    "upright": "kitchen",
}


def scene_name(take):
    if take not in SCENES:
        raise ValueError(f"Unsupported recording {take!r}")
    return SCENES[take]


def tray_camera(take, tick):
    if scene_name(take) not in ("panda", "rebot"):
        raise ValueError("Choose a tray run")
    if tick < 27:
        return 0
    if tick < 74:
        return 6
    if take.endswith("reuse"):
        return 7 if tick < 120 else 5
    if tick < 119:
        return 7
    if tick < 187:
        return 3
    return 4 if tick < 232 else 0
