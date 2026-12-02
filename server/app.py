#!/usr/bin/env python3
"""
LocAnalysis demo server (runs on-prem, no cloud calls).

  uvicorn app:app --app-dir server --port 8000        then open http://localhost:8000

  GET  /api/scenario      fused scenario (alerts, transcript, camera events, permits, procedures)
  GET  /api/health        is the local LLM up?
  POST /api/chat          {messages:[{role,content}], upto_reel_t?} -> streamed text, grounded in the scenario
  POST /api/report        {use_llm?: bool} -> shift safety report (structured JSON)
  /work/...               media (reel video, thumbnails)
  /                       the web app (web/dist)

LLM: a local model through Ollama (http://localhost:11434). Set OLLAMA_MODEL (default qwen3:8b).
If Ollama is not running, chat and report fall back to answers built directly from the data.
"""
import json
import os

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import grounding
import report as reportlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
WORK = os.path.join(ROOT, "work")
DIST = os.path.join(ROOT, "web", "dist")
OLLAMA = os.environ.get("OLLAMA_URL", "http://localhost:11434")
MODEL = os.environ.get("OLLAMA_MODEL", "qwen3:8b")

app = FastAPI(title="LocAnalysis demo")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


def scenario():
    with open(os.path.join(WORK, "scenario.json"), encoding="utf-8") as f:
        return json.load(f)


async def ollama_up():
    try:
        async with httpx.AsyncClient(timeout=1.5) as c:
            r = await c.get(f"{OLLAMA}/api/tags")
            names = [m["name"] for m in r.json().get("models", [])]
            return MODEL in names or any(n.split(":")[0] == MODEL.split(":")[0] for n in names), names
    except Exception:
        return False, []


@app.get("/api/scenario")
def get_scenario():
    return JSONResponse(scenario())


@app.get("/api/health")
async def health():
    up, names = await ollama_up()
    return {"llm": up, "model": MODEL, "ollama_models": names}


class Msg(BaseModel):
    role: str
    content: str


class ChatReq(BaseModel):
    messages: list[Msg]
    upto_reel_t: float | None = None


@app.post("/api/chat")
async def chat(req: ChatReq):
    sc = scenario()
    question = req.messages[-1].content if req.messages else ""
    up, _ = await ollama_up()

    async def fallback():
        yield grounding.fallback_answer(sc, question, req.upto_reel_t)

    if not up:
        return StreamingResponse(fallback(), media_type="text/plain; charset=utf-8", headers={"X-Answer-Source": "data"})

    system = grounding.SYSTEM + grounding.facts(sc, req.upto_reel_t)
    body = {"model": MODEL, "stream": True, "think": False, "options": {"temperature": 0.2, "num_ctx": 12288},
            "messages": [{"role": "system", "content": system}] + [m.model_dump() for m in req.messages[-8:]]}

    async def stream():
        try:
            async with httpx.AsyncClient(timeout=None) as c:
                async with c.stream("POST", f"{OLLAMA}/api/chat", json=body) as r:
                    async for line in r.aiter_lines():
                        if not line:
                            continue
                        part = json.loads(line)
                        if part.get("error"):
                            yield f"\n[שגיאת מודל: {part['error']}]"
                            break
                        yield part.get("message", {}).get("content", "")
        except Exception as e:  # noqa: BLE001
            yield f"\n[המודל המקומי לא זמין ({e.__class__.__name__}); מענה מהנתונים:]\n"
            yield grounding.fallback_answer(sc, question, req.upto_reel_t)

    return StreamingResponse(stream(), media_type="text/plain; charset=utf-8", headers={"X-Answer-Source": f"llm:{MODEL}"})


class ReportReq(BaseModel):
    use_llm: bool = True


@app.post("/api/report")
async def make_report(req: ReportReq):
    sc = scenario()
    rep = reportlib.build(sc)
    rep["narrative_source"] = "data"
    up, _ = await ollama_up()
    if req.use_llm and up:
        try:
            async with httpx.AsyncClient(timeout=120) as c:
                r = await c.post(f"{OLLAMA}/api/chat", json={
                    "model": MODEL, "stream": False, "think": False, "options": {"temperature": 0.2},
                    "messages": [{"role": "user", "content": reportlib.NARRATIVE_PROMPT + reportlib.narrative_input(rep)}]})
                rep["narrative"] = r.json()["message"]["content"].strip()
                rep["narrative_source"] = f"llm:{MODEL}"
        except Exception:  # noqa: BLE001
            rep["narrative"] = None
    if not rep["narrative"]:
        rep["narrative"] = reportlib.fallback_narrative(rep)
    return rep


app.mount("/work", StaticFiles(directory=WORK), name="work")
if os.path.isdir(DIST):
    app.mount("/", StaticFiles(directory=DIST, html=True), name="web")
