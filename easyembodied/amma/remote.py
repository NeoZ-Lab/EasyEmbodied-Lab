"""Opt-in, bounded text decisions via the configured TLS transport. Author ZZH."""
from __future__ import annotations

import re
from time import perf_counter_ns

from inference.deepseek_client import Gateway, fingerprint, strict_json, token_fields
from ..config import require
from ..records import digest


def alias_matches(alias, name):
    # A reported deployment suffix is evidence about the response, not independent attestation.
    return (isinstance(name, str) and len(name) <= 96 and
            re.fullmatch(re.escape(alias) + r"(?:[-_.][a-zA-Z0-9]+)*", name, re.I) is not None)


def parse(content, length, options):
    require(type(content) is str and len(content) <= 256, "format")
    text = content.strip()
    # Some chat templates prepend an empty boundary. Never parse hidden text or prose.
    text = re.sub(r"^(?:<think>\s*)?</think>\s*", "", text, count=1)
    items = strict_json(text)
    require(type(items) is list and len(items) == length and
            all(type(i) is int and 0 <= i < len(options) for i in items), "format")
    return [options[i] for i in items]


def ask(gateway, cfg, model, prompt, length, options, *, revision=None):
    """One attempt. Never persist raw replies, explanations, headers or request context."""
    require(model in [cfg["baseline"], *cfg["candidates"]], "Unknown model")
    system = ("You choose among named options for an offline robotics simulation. "
              "Return only a JSON array of integer option numbers. No text, code or explanation.")
    body = dict(model=model, max_tokens=cfg["max_tokens"], temperature=0, stream=False,
                messages=[dict(role="system", content=system), dict(role="user", content=prompt)],
                chat_template_kwargs=dict(thinking=False, enable_thinking=False))
    result = dict(model=model, prompt_sha256=digest(body), choices=None, status="invalid", options=options)
    start = perf_counter_ns()
    reply, transport = gateway.exchange(body)
    result["transport"] = {k: v for k, v in transport.items()
                           if k in ("elapsed_ms", "headers_ms", "tls_ms", "status", "error")}
    if reply is None:
        result["status"] = "transport"
    else:
        version = reply.get("model")
        result.update(tokens=token_fields(reply), fingerprint=fingerprint(reply))
        if not alias_matches(model, version) or (revision is not None and revision != version):
            result["status"] = "identity"
        else:
            result["version"] = version
            try:
                choice, = reply["choices"]
                message = choice["message"]
                require(choice.get("finish_reason") == "stop" and not message.get("tool_calls"), "incomplete")
                result["choices"] = parse(message["content"], length, options)
                result["status"] = "ok"
            except (KeyError, TypeError, ValueError, AttributeError, OverflowError, RecursionError):
                result["status"] = "format"
    result["ms"] = (perf_counter_ns()-start)/1e6
    if result["ms"] > cfg["timeout_s"] * 1000:
        result.update(status="expired", choices=None)
    return result


def probe(cfg):
    g = Gateway(cfg["timeout_s"])
    body, _ = g.exchange()
    available = {r.get("id") for r in (body or {}).get("data", []) if isinstance(r, dict)}
    require(available, "Cannot read model catalog")
    prompt = ("Protocol test. Three options are numbered 0, 1, 2. Select option 2, then 0, then 1. "
              "Return exactly the three requested digits in a JSON array.")
    results = {}
    for model in [cfg["baseline"], *cfg["candidates"]]:
        if model not in available:
            results[model] = dict(status="absent")
        else:
            m = results[model] = ask(g, cfg, model, prompt, 3, ["L", "J", "T"])
            if m["status"] == "ok" and m["choices"] != ["T", "L", "J"]:
                m["status"] = "wrong"
        print(model, results[model]["status"], flush=True)
    return dict(catalog_count=len(available), config=digest(cfg), responses=results)
