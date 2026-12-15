"""Single HTTPS endpoint. Never include server text, payloads or credentials in exceptions."""
import os, time, json, urllib.request

URL = "https://tus.sxdata.top/tu_share/"
last = 0.0

class DenyRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None

opener = urllib.request.build_opener(DenyRedirect())

def token():
    key = os.getenv("TUSHARE_TOKEN") or os.getenv("STOCK_API_TOKEN")
    if not key or not key.strip():
        raise RuntimeError("missing secret")
    return key.strip()

def api_call(name, params, fields="", delay=2.1):
    global last
    body = json.dumps(dict(api_name=name, params=params, fields=fields, token=token())).encode()
    for attempt in range(4):
        time.sleep(max(0, last + max(delay,1.55) - time.monotonic()))
        last = time.monotonic()
        try:
            req = urllib.request.Request(URL, data=body, headers={"Content-Type":"application/json"})
            with opener.open(req,timeout=45) as response:
                obj = json.load(response)
            if str(obj.get("code")) != "0":
                msg = str(obj.get("msg","")).lower()
                if any(x in msg for x in ("权限","积分","token","permission","unauthorized","无权")):
                    raise PermissionError(name)
                raise ValueError("upstream")
            data = obj["data"]
            cols, rows = data["fields"] or [], data["items"] or []
            if rows and (fields and not set(fields.split(",")).issubset(cols)
                         or len(set(cols))!=len(cols) or any(len(r)!=len(cols) for r in rows)):
                raise ValueError("schema")
            return [dict(zip(cols,row)) for row in rows]
        except PermissionError:
            raise PermissionError(name) from None
        except Exception as exc:
            reason = type(exc).__name__
            if attempt<3:
                time.sleep(30)
    raise RuntimeError(f"{name}: {reason} after 4 attempts") from None
