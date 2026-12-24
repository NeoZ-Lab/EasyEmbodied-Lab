"""Select a native task runner. No policy code is loaded from JSON."""
from __future__ import annotations

from dataclasses import dataclass, fields
from hashlib import sha256
from importlib import import_module
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import sys
from typing import Callable


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
ADAPTERS = ("lesson", "panda", "piano", "libero")


@dataclass(frozen=True)
class Task:
    name: str
    embodiment: str
    backend: str
    port: str
    hz: int | None
    methods: tuple[str, ...]
    parameters: type
    run: Callable
    devices: tuple[str, ...] = ("cpu",)
    custom: bool = True
    modules: tuple[str, ...] = ()


@dataclass(frozen=True)
class Run:
    task: Task
    parameters: object
    methods: tuple[str, ...]
    seed: int
    device: str
    choose: Callable | None = None
    policy_sha: str | None = None
    adapter_sha: str | None = None
    reset_policy: Callable | None = None
    model_sha: str | None = None

    def begin_episode(self):
        """Local policies are stateless or clear their own memory at every reset."""
        if self.reset_policy is not None:
            self.reset_policy()
        return self.choose


def require(condition, message):
    if not condition:
        raise ValueError(message)


def _distinct(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"Duplicate key {key!r}")
        result[key] = value
    return result


def read_config(name: str) -> dict:
    path = EXAMPLES / f"{name}.json" if name in ADAPTERS else Path(name)
    config = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_distinct)
    json.dumps(config, allow_nan=False)
    require(isinstance(config, dict), "Expected a configuration object")
    return config


def _module(path):
    """Only explicit CLI arguments reach this function. Trusted local code only."""
    file = Path(path).resolve(strict=True)
    require(file.is_file() and file.suffix == ".py", "Expected a local .py file")
    source = file.read_bytes()
    digest = sha256(source).hexdigest()
    spec = spec_from_file_location(f"easyembodied_local_{digest}", file)
    mod = module_from_spec(spec)
    sys.modules[spec.name] = mod
    try:
        # Execute the exact bytes we hashed, even after rapid same-size edits.
        exec(compile(source, str(file), "exec", dont_inherit=True), mod.__dict__)
    finally:
        del sys.modules[spec.name]
    return mod, digest


def resolve(config, *, policy=None, adapter=None):
    required = {"task", "embodiment", "methods", "parameters", "seed", "device"}
    require(isinstance(config, dict) and set(config) == required,
            f"Expected exactly {sorted(required)}")
    json.dumps(config, allow_nan=False)
    name = config["task"]
    require(type(name) is str and bool(name), "Expected a task name")
    ext_sha = None
    if adapter is not None:
        require(name not in ADAPTERS, "An external adapter cannot shadow a built-in task")
        mod, ext_sha = _module(adapter)
    else:
        require(name in ADAPTERS, f"Unknown task {name!r}")
        mod = import_module(f".{name}", __package__)
    task = getattr(mod, "TASK", None)
    require(isinstance(task, Task) and task.name == name, "Adapter must export a matching TASK")
    require(callable(task.run) and "custom" not in task.methods, "Invalid task or reserved method name")
    require(config["embodiment"] == task.embodiment, f"Expected embodiment {task.embodiment}")
    seed, device = config["seed"], config["device"]
    require(type(seed) is int and 0 <= seed < 2**31, "Expected a non-negative 31-bit seed")
    require(device in task.devices, f"Supported devices for {name} are {task.devices}")
    methods = config["methods"]
    require(type(methods) is list and all(type(x) is str for x in methods),
            "methods must be a list of names")
    require(len(set(methods)) == len(methods), "Duplicate method")
    require(all(x in task.methods for x in methods), f"Available methods are {task.methods}")
    methods = tuple(methods)
    data = config["parameters"]
    keys = {f.name for f in fields(task.parameters)}
    require(isinstance(data, dict) and set(data) <= keys, f"Allowed parameters are {sorted(keys)}")
    options = task.parameters(**data)
    available = options.validate(methods, seed)
    digest, choose, reset, model_sha = None, None, None, None
    if policy is not None:
        require(task.custom, "Use the native framework policy plugin for this task")
        plugin, digest = _module(policy)
        model_sha = getattr(plugin, "MODEL_SHA256", None)
        require(model_sha is None or (type(model_sha) is str and len(model_sha) == 64
                and all(c in "0123456789abcdef" for c in model_sha)), "Invalid MODEL_SHA256")
        choose = getattr(plugin, "choose", None)
        reset = getattr(plugin, "reset", None)
        require(reset is None or callable(reset), "reset must be callable")
        require(callable(choose), "A local policy needs choose(obs)")
        ports, needs = getattr(plugin, "PORTS", ()), getattr(plugin, "REQUIRES", ())
        for field in (ports, needs):
            require(isinstance(field, (tuple, list)) and all(type(k) is str for k in field),
                    "PORTS and REQUIRES must be lists or tuples of names")
        require(task.port in ports, f"Policy must support {task.port}")
        required_inputs = set(needs)
        require(required_inputs <= available,
                f"Missing observations {sorted(required_inputs - available)}")
        require(getattr(plugin, "HZ", task.hz) == task.hz, "Incompatible decision frequency")
        methods += ("custom",)
    require(methods, "Select at least one method")
    return Run(task, options, methods, seed, device, choose, digest, ext_sha, reset, model_sha)
