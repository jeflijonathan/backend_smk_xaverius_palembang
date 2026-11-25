from typing import Any, Dict, Optional, Union
from fastapi import FastAPI
from pydantic import BaseModel
import uvicorn

from face_service import analyze_image

app = FastAPI(title="SMK Xaverius Face Anti-Spoofing RPC Service")

class JsonRpcRequest(BaseModel):
    jsonrpc: str = "2.0"
    method: str
    params: Optional[Dict[str, Any]] = None
    id: Optional[Union[str, int]] = 1


def _rpc_error(req_id: Any, code: int, message: str, data: Any = None) -> dict:
    err = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    return {"jsonrpc": "2.0", "error": err, "id": req_id}


@app.get("/health")
def health_check():
    return {"status": "ok", "service": "face-rpc"}


@app.post("/rpc")
def rpc_handler(payload: JsonRpcRequest):
    if payload.jsonrpc != "2.0":
        return _rpc_error(payload.id, -32600, "Invalid Request: jsonrpc harus '2.0'")

    params = payload.params or {}

    try:
        # Method 1: Analisis menggunakan gambar Base64 (cocok dikirim dari kamera Windows/Frontend)
        if payload.method == "face.analyze_base64":
            image_base64 = params.get("image_base64")
            if not image_base64 or not isinstance(image_base64, str):
                return _rpc_error(
                    payload.id, -32602, "Invalid params: 'image_base64' wajib diisi."
                )

            result = analyze_image(
                img_source=image_base64,
                anti_spoofing=bool(params.get("anti_spoofing", True)),
                min_confidence=float(params.get("min_confidence", 0.3)),
                min_size=int(params.get("min_size", 10)),
                is_base64=True,
            )
            return {"jsonrpc": "2.0", "result": result, "id": payload.id}

        # Method 2: Analisis menggunakan URL atau path lokal di dalam container
        elif payload.method == "face.analyze_path":
            img_path = params.get("img_path")
            if not img_path or not isinstance(img_path, str):
                return _rpc_error(
                    payload.id, -32602, "Invalid params: 'img_path' wajib diisi."
                )

            result = analyze_image(
                img_source=img_path,
                anti_spoofing=bool(params.get("anti_spoofing", True)),
                min_confidence=float(params.get("min_confidence", 0.3)),
                min_size=int(params.get("min_size", 10)),
                is_base64=False,
            )
            return {"jsonrpc": "2.0", "result": result, "id": payload.id}

        else:
            return _rpc_error(
                payload.id, -32601, f"Method '{payload.method}' tidak ditemukan."
            )

    except Exception as exc:
        return _rpc_error(payload.id, -32000, "Server execution error", str(exc))


if __name__ == "__main__":
    uvicorn.run("app:app", host="0.0.0.0", port=8001, reload=False)