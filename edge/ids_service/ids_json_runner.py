import os
import json
import importlib
from flask import json as flask_json

def run_forced_class():
    os.environ["FORCE_CLASS"] = "DDOS attack-HOIC"
    os.environ["FORCE_CONF"] = "0.99"
    import server
    importlib.reload(server)
    client = server.app.test_client()
    resp = client.post("/predict", data=json.dumps({"features":[0]*52}), content_type="application/json")
    data = json.loads(resp.data.decode())
    ok = (data.get("class") == "DDOS attack-HOIC") and (float(data.get("confidence",0)) >= 0.99)
    return {"name":"forced_class","input":{"FORCE_CLASS":"DDOS attack-HOIC","FORCE_CONF":0.99,"features":[0]*52},"output":data,"ok":ok}

def run_benign_no_model():
    os.environ.pop("FORCE_CLASS", None)
    os.environ.pop("FORCE_CONF", None)
    os.environ.pop("MODEL_PATH", None)
    import server
    importlib.reload(server)
    client = server.app.test_client()
    resp = client.post("/predict", data=json.dumps({"features":[0]*52}), content_type="application/json")
    data = json.loads(resp.data.decode())
    ok = (data.get("class") == "Benign") and (float(data.get("confidence",0)) >= 1.0)
    return {"name":"benign_no_model","input":{"features":[0]*52},"output":data,"ok":ok}

def run_scaler_exception():
    os.environ.pop("FORCE_CLASS", None)
    os.environ.pop("FORCE_CONF", None)
    import server
    importlib.reload(server)
    class BadScaler:
        def transform(self, x):
            raise RuntimeError("bad")
    server.scaler = BadScaler()
    client = server.app.test_client()
    resp = client.post("/predict", data=json.dumps({"features":[0]*52}), content_type="application/json")
    data = json.loads(resp.data.decode())
    ok = ("class" in data) and ("confidence" in data)
    return {"name":"scaler_exception","input":{"features":[0]*52},"output":data,"ok":ok}

def main():
    tests = [run_forced_class(), run_benign_no_model(), run_scaler_exception()]
    passed = all(t["ok"] for t in tests)
    out = {"tests":tests,"summary":{"passed":passed,"total":len(tests),"passed_count":sum(1 for t in tests if t['ok'])}}
    print(json.dumps(out, indent=2))

if __name__ == "__main__":
    main()
