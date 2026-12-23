"""The six scenes and the finite set of options a browser may request."""
from .arm import Manipulate
from .legs import Walk
from .piano import Piano

WALK_MODES=("auto","fixed","direct","manual","double","ageguard","source","target")
ARM_MODES=("auto","direct","manual")
SCENES={
    "arm":(Manipulate,ARM_MODES,("normal","layout","jam","drawer","door","switch")),
    "home":(Manipulate,ARM_MODES,("normal","jam","shift","regress","closed","routine")),
    "go2":(Walk,WALK_MODES,("normal","clear","late","far")),
    "g1":(Walk,WALK_MODES+("reach",),("normal","station","clear","offset","resist","late","far")),
    "piano":(Piano,("auto","direct","retry","duet","manual"),("normal","pulse","slow","clean","custom")),
}
ACTIONS=frozenset(("keys","manual","auto","grip","disturb","reopen","nudge","tray","block_left",
                   "block_right","bump","scan","press","lock","miss","lag","hit"))


def create(scene,seed=0,mode="auto",challenge="normal",*,phrase=None):
    ctor,modes,challenges=SCENES[scene]
    if type(seed) is not int or seed<0 or seed>9999 or mode not in modes or challenge not in challenges:
        raise ValueError("invalid scenario")
    world=ctor(scene,seed,mode,challenge,phrase=phrase)
    return world
