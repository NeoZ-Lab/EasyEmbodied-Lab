"""Opt-in, single-attempt transport for an optional V4.1 Flash gateway.

Only an enumerated decision is returned to the caller. No model-provided action
parameters, code, raw replies, endpoint, headers or reasoning enter the log.
"""
import base64
import hashlib
import http.client
import io
import ipaddress
import json
import math
import os
import re
import socket
import ssl
import time
from urllib.parse import urlsplit

MODEL = "deepseek-v4.1-flash"
FUNCTION = "select_recovery"
TOOLS = frozenset(("move", "inspect", "release", "close", "regrip", "retry_grasp", "handback"))
MAX_REPLY = 2_000_000


def encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def digest(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()


class Invalid(ValueError):
    """Codes are stable literals and never contain server or configuration data."""


def require(condition, code):
    if not condition:
        raise Invalid(code)


def strict_json(raw):
    def unique(items):
        obj = dict(items)
        require(len(obj) == len(items), "duplicate_key")
        return obj

    def reject(_):
        raise Invalid("non_finite")
    try:
        return json.loads(raw, object_pairs_hook=unique, parse_constant=reject)
    except (json.JSONDecodeError, TypeError, UnicodeError, RecursionError):
        raise Invalid("malformed_json") from None


def version(value):
    if value == MODEL:
        return "unverified_alias"
    if isinstance(value, str) and re.fullmatch(r"deepseek-v4\.1-flash-1214(?:-[a-z0-9]{1,12}){0,4}", value.lower()):
        return "1214"
    return "mismatch"


def token_fields(reply):
    source = reply.get("usage") or {}
    if not isinstance(source, dict):
        return {}
    def integer(container, key):
        x = container.get(key) if isinstance(container, dict) else None
        return x if type(x) is int and x >= 0 else None
    result = {k: integer(source,k) for k in ("prompt_tokens","completion_tokens","total_tokens")}
    result["reasoning_tokens"] = integer(source.get("completion_tokens_details"), "reasoning_tokens")
    result["cached_tokens"] = integer(source.get("prompt_tokens_details"), "cached_tokens")
    return {k:v for k,v in result.items() if v is not None}


def image_part(rgb):
    from PIL import Image
    if hasattr(rgb, "shape"):
        require(rgb.dtype.name=="uint8" and rgb.shape==(256,256,3), "invalid_rgb")
        rgb = Image.fromarray(rgb)
    require(rgb.size==(256,256) and rgb.mode=="RGB", "invalid_image")
    f=io.BytesIO()
    # Reconstruct the RGB data so source metadata is never forwarded.
    Image.frombytes("RGB", rgb.size, rgb.tobytes()).save(f, format="PNG", compress_level=3)
    return dict(type="image_url", image_url=dict(url="data:image/png;base64,"+base64.b64encode(f.getvalue()).decode("ascii")))


def payload(system, text, names=(), images=(), *, thinking=False, max_tokens=384):
    content = text
    if images:
        require(len(images) in (1,2), "invalid_views")
        content=[dict(type="text",text=text)]
        for role, rgb in zip(("front","wrist"),images):
            content.extend([dict(type="text",text=role),image_part(rgb)])
    data=dict(model=MODEL, messages=[dict(role="system",content=system),dict(role="user",content=content)],
              stream=False, temperature=0, max_tokens=max_tokens, chat_template_kwargs=dict(thinking=thinking))
    if names:
        require(all(isinstance(n,str) for n in names) and len(set(names))==len(names), "bad_enum")
        require(set(names)<=TOOLS or set(names)=={"front","wrist"}, "unsafe_enum")
        prop=dict(type="string",enum=sorted(names))
        definition=dict(type="object",properties={"tool":prop},required=["tool"],additionalProperties=False)
        data["tools"]=[dict(type="function",function=dict(name=FUNCTION,
            description="Select exactly one of the listed options.",parameters=definition))]
    return data


def selection(reply, names, *, expected_model=None, expected_fingerprint=None, expired=False):
    require(not expired,"late")
    require(isinstance(reply,dict), "invalid_response")
    identity=version(reply.get("model"))
    require(identity!="mismatch","model_mismatch")
    if expected_model:
        require(reply["model"]==expected_model,"model_drift")
    if expected_fingerprint is not None:
        require(fingerprint(reply)==expected_fingerprint,"fingerprint_drift")
    choices=reply.get("choices")
    require(isinstance(choices,list) and len(choices)==1 and isinstance(choices[0],dict),"choice_count")
    choice=choices[0]
    finish=choice.get("finish_reason")
    require(finish!="length","truncated")
    message=choice.get("message")
    require(isinstance(message,dict) and message.get("role")=="assistant","bad_message")
    require(not message.get("refusal") and not message.get("function_call"),"refused_or_legacy")
    calls=message.get("tool_calls")
    if not names:
        require(finish=="stop" and not calls,"finish_text")
        text=message.get("content")
        require(isinstance(text,str) and text.strip(),"empty_text")
        return text.strip()
    require(finish=="tool_calls","finish_tool")
    require(isinstance(calls,list) and len(calls)==1 and isinstance(calls[0],dict),"call_count")
    call=calls[0]
    require(call.get("type")=="function","call_type")
    func=call.get("function")
    require(isinstance(func,dict) and func.get("name")==FUNCTION,"wrong_function")
    args=func.get("arguments")
    require(isinstance(args,str) and 0<len(args)<512,"bad_arguments")
    parsed=strict_json(args)
    require(isinstance(parsed,dict) and set(parsed)=={"tool"},"unexpected_fields")
    name=parsed["tool"]
    require(isinstance(name,str) and names.count(name)==1,"out_of_menu")
    return name


def fingerprint(body):
    raw=body.get("system_fingerprint")
    return digest(raw) if raw else None


class Gateway:
    """Use TLS for the original hostname even with a per-connection DNS hint.

    Optional local CONNECT proxy is explicit. No global DNS override, bearer
    delivery to a forward proxy, implicit retries, or redirects.
    """
    def __init__(self, timeout=40):
        base=urlsplit(os.environ.get("EASYEMBODIED_FLASH_BASE_URL",""))
        require(base.scheme=="https" and base.hostname and not base.username and not base.password
                and not base.query and not base.fragment and base.path.rstrip("/")=="/v1"
                and base.port in (None,443),"invalid_base")
        self.hostname=base.hostname
        self.target=self.hostname
        ip=os.environ.get("EASYEMBODIED_FLASH_CONNECT_IP")
        if ip:
            self.target=str(ipaddress.IPv4Address(ip))
        key=os.environ.get("EASYEMBODIED_FLASH_API_KEY","")
        require(bool(key) and key.isascii() and all(32<ord(c)<127 for c in key),"missing_key")
        self._auth="Bearer "+key
        self.proxy=None
        proxy=os.environ.get("EASYEMBODIED_FLASH_LOCAL_PROXY")
        if proxy:
            parsed=urlsplit(proxy)
            require(parsed.scheme=="http" and parsed.hostname in ("localhost","127.0.0.1","::1")
                    and parsed.port and not parsed.username and not parsed.password and not parsed.query
                    and not parsed.fragment and parsed.path in ("","/"),"invalid_local_proxy")
            self.proxy=(parsed.hostname,parsed.port)
        require(math.isfinite(timeout) and 0<timeout<=120,"timeout_range")
        self.timeout=timeout
        self.ctx=ssl.create_default_context()

    def _connect(self, deadline):
        # Use HTTPConnection only for the optional CONNECT handshake. The
        # application request below always uses the wrapped TLS socket.
        dest=self.proxy or (self.target,443)
        conn=http.client.HTTPConnection(*dest,timeout=self.timeout)
        conn.auto_open=False
        try:
            if self.proxy:
                conn.set_tunnel(self.target,443)
            conn.connect()
            conn.sock.settimeout(max(.001,deadline-time.monotonic()))
            conn.sock=self.ctx.wrap_socket(conn.sock,server_hostname=self.hostname)
            require(time.monotonic()<deadline,"late")
            return conn
        except BaseException:
            conn.close()
            raise

    def exchange(self, data=None):
        start=time.monotonic()
        deadline=start+self.timeout
        conn=None
        info={}
        try:
            body=None if data is None else encode(data).encode()
            conn=self._connect(deadline)
            conn.sock.settimeout(max(.001,deadline-time.monotonic()))
            info["tls_ms"]=round((time.monotonic()-start)*1000,2)
            headers={"Host":self.hostname,"Authorization":self._auth,"Content-Type":"application/json",
                     "Accept":"application/json","Connection":"close"}
            conn.request("GET" if data is None else "POST",
                         "/v1/models" if data is None else "/v1/chat/completions",body=body,headers=headers)
            response=conn.getresponse()
            info.update(status=response.status,headers_ms=round((time.monotonic()-start)*1000,2))
            require(response.status==200,"http_"+str(response.status))
            raw=response.read(MAX_REPLY+1)
            require(len(raw)<=MAX_REPLY,"response_too_large")
            require(time.monotonic()<deadline,"late")
            reply=strict_json(raw)
            require(isinstance(reply,dict),"bad_envelope")
            return reply,info
        except Invalid as exc:
            info["error"]=str(exc)
        except (TimeoutError,socket.timeout):
            info["error"]="timeout"
        except ssl.SSLError:
            info["error"]="tls"
        except (OSError,http.client.HTTPException):
            info["error"]="network"
        except (ValueError,OverflowError):
            info["error"]="malformed_response"
        finally:
            if conn is not None:
                conn.close()
            info.update(elapsed_ms=round((time.monotonic()-start)*1000,2))
        return None,info

    def models(self):
        body,stat=self.exchange()
        ids=[x.get("id") for x in (body or {}).get("data",[]) if isinstance(x,dict)]
        return dict(stat, model_count=len(ids),alias_present=MODEL in ids)

    def decide(self, data, names=(), *, expected=None, expected_model=None, expected_fingerprint=None):
        start=time.monotonic()
        body,stat=self.exchange(data)
        stat.update(valid=False,choice=None,provider="deepseek",selection_kind="function" if names else "text")
        if body is not None:
            stat.update(tokens=token_fields(body),fingerprint=fingerprint(body),identity=version(body.get("model")))
            if stat["identity"]!="mismatch":
                stat["model"]=body.get("model")
            try:
                name=selection(body,names,expected_model=expected_model,expected_fingerprint=expected_fingerprint,
                               expired=time.monotonic()-start>=self.timeout)
                if expected is not None:
                    require(name==expected,"wrong_answer")
                require(names or expected is not None, "unchecked_text")
                stat.update(choice=name,valid=True)
            except Invalid as e:
                stat["error"]=str(e)
        stat["validated_ms"]=round((time.monotonic()-start)*1000,2)
        return stat
