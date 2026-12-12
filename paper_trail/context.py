"""Context layer. MekoStore talks to Meko over MCP; LocalStore is an in-memory stand-in for tests.

Both expose the same small interface, so agents never know which one they use.
Every Meko call carries a conversation_id, which Meko requires for attribution.
"""
from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import uuid
from dataclasses import dataclass, field
from typing import Any, Protocol


class ContextStore(Protocol):
    backend: str
    def start_conversation(self, agent_id: str, session_id: str, title: str, metadata: dict | None = None) -> str: ...
    def log_turn(self, conversation_id: str, agent_id: str, input: str, output: str, reasoning: str,
                 plan: list[str], metadata: dict) -> str: ...
    def get_turns(self, conversation_id: str, agent_id: str) -> list[dict]: ...
    def remember(self, conversation_id: str, agent_id: str, text: str, metadata: dict | None = None) -> str: ...
    def recall(self, conversation_id: str, agent_id: str, query: str, limit: int = 5) -> list[dict]: ...
    def search_context(self, conversation_id: str, agent_id: str, query: str, limit: int = 5) -> dict: ...
    def add_knowledge(self, conversation_id: str, path: str) -> dict: ...
    def search_knowledge(self, conversation_id: str, agent_id: str, query: str, limit: int = 3) -> list[dict]: ...
    def put_artifact(self, conversation_id: str, agent_id: str, filename: str, content: bytes, content_type: str) -> str: ...


# ---------------------------------------------------------------- local stand-in
def _words(s: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9_\-]+", s.lower()) if len(w) > 2}


def _score(q: str, text: str) -> float:
    qw, tw = _words(q), _words(text)
    return len(qw & tw) / (len(qw) or 1)


@dataclass
class LocalStore:
    """In-memory store with keyword ranking. For tests and offline demos only."""
    backend: str = "local"
    store_id: str = field(default_factory=lambda: "local:" + uuid.uuid4().hex)  # new per process: memory is not persisted
    conversations: dict[str, dict] = field(default_factory=dict)
    memories: list[dict] = field(default_factory=list)
    knowledge: list[dict] = field(default_factory=list)
    artifacts: dict[str, bytes] = field(default_factory=dict)

    def start_conversation(self, agent_id, session_id, title, metadata=None):
        for cid, c in self.conversations.items():
            if c["session_id"] == session_id:
                return cid
        cid = uuid.uuid4().hex
        self.conversations[cid] = dict(agent_id=agent_id, session_id=session_id, title=title,
                                       metadata=metadata or {}, messages=[])
        return cid

    def log_turn(self, conversation_id, agent_id, input, output, reasoning, plan, metadata):
        mid = uuid.uuid4().hex
        self.conversations[conversation_id]["messages"].append(dict(
            message_id=mid, agent_id=agent_id, input=input, output=output, reasoning=reasoning,
            plan=plan, metadata=metadata))
        return mid

    def get_turns(self, conversation_id, agent_id):
        return list(self.conversations[conversation_id]["messages"])

    def remember(self, conversation_id, agent_id, text, metadata=None):
        mid = uuid.uuid4().hex
        self.memories.append(dict(id=mid, memory=text, metadata={**(metadata or {}), "agent_id": agent_id}))
        return mid

    def recall(self, conversation_id, agent_id, query, limit=5):
        ranked = sorted(self.memories, key=lambda m: _score(query, m["memory"]), reverse=True)
        return [m for m in ranked if _score(query, m["memory"]) > 0][:limit]

    def search_context(self, conversation_id, agent_id, query, limit=5):
        conv = [dict(text=f"{m['input']} -> {m['output']}") for c in self.conversations.values() for m in c["messages"]]
        conv = sorted(conv, key=lambda m: _score(query, m["text"]), reverse=True)[:limit]
        return dict(memory=self.recall(conversation_id, agent_id, query, limit),
                    knowledge_base=self.search_knowledge(conversation_id, agent_id, query, limit),
                    conversation=conv)

    def add_knowledge(self, conversation_id, path):
        text = open(path, encoding="utf-8").read()
        for para in [p for p in text.split("\n\n") if p.strip()]:
            self.knowledge.append(dict(text=para.strip(), source=os.path.basename(path)))
        return {"state": "completed"}

    def search_knowledge(self, conversation_id, agent_id, query, limit=3):
        ranked = sorted(self.knowledge, key=lambda k: _score(query, k["text"]), reverse=True)
        return [k for k in ranked if _score(query, k["text"]) > 0][:limit]

    def put_artifact(self, conversation_id, agent_id, filename, content, content_type):
        import hashlib
        h = hashlib.sha256(content).hexdigest()
        self.artifacts[h] = content
        return h


# ---------------------------------------------------------------- Meko over MCP
def _meko_token() -> str:
    tok = os.environ.get("MEKO_TOKEN")
    if tok:
        return tok.strip()
    tok_file = os.environ.get("MEKO_TOKEN_FILE")
    if tok_file:
        with open(os.path.expanduser(tok_file)) as fh:
            tok = fh.read().strip()
        if tok:
            return tok
        raise RuntimeError("MEKO_TOKEN_FILE is empty")
    exe = os.path.expanduser("~/.local/bin/meko")
    if not os.path.exists(exe):
        raise MekoError("No Meko key found. Set MEKO_TOKEN_FILE (or MEKO_TOKEN) for Meko Cloud, start local Meko, "
                        "or run offline with --store local (python -m paper_trail quickstart).")
    out = subprocess.run([exe, "token"], capture_output=True, text=True, check=True).stdout.strip()
    return out.split()[-1]


class MekoError(RuntimeError):
    pass


class MekoStore:
    """Synchronous wrapper around the Meko MCP endpoint (local open-source Meko or Meko Cloud).

    MEKO_URL defaults to the local server (http://127.0.0.1:7777/mcp). For Meko Cloud set
    MEKO_URL=https://mcp.mekodata.ai/mcp and MEKO_TOKEN (or MEKO_TOKEN_FILE, a path to a file
    holding the key) to a user API key. The key is never printed or logged.
    """
    backend = "meko"

    @property
    def store_id(self) -> str:
        return f"meko:{self.url}:{self.datapack_id}"

    def __init__(self, datapack_name: str = "paper-trail", url: str | None = None):
        self.url = url or os.environ.get("MEKO_URL", "http://127.0.0.1:7777/mcp")
        self.datapack_name = datapack_name
        self.datapack_id: str | None = None
        self._portal_cm = None
        self._written: dict[str, int] = {}

    # lifecycle ---------------------------------------------------------
    def __enter__(self):
        from anyio.from_thread import start_blocking_portal
        from mcp import ClientSession
        from mcp.client.streamable_http import streamablehttp_client

        self._portal_cm = start_blocking_portal()
        self._portal = self._portal_cm.__enter__()
        headers = {"Authorization": "Bearer " + _meko_token()}
        self._streams_cm = self._portal.wrap_async_context_manager(streamablehttp_client(self.url, headers=headers))
        read, write, _ = self._streams_cm.__enter__()
        self._session_cm = self._portal.wrap_async_context_manager(ClientSession(read, write))
        self._session = self._session_cm.__enter__()
        self._portal.call(self._session.initialize)
        self._load_schemas()
        self._ensure_datapack()
        return self

    def __exit__(self, *exc):
        for cm in (getattr(self, "_session_cm", None), getattr(self, "_streams_cm", None)):
            if cm is not None:
                try:
                    cm.__exit__(None, None, None)
                except Exception:
                    pass
        if self._portal_cm is not None:
            self._portal_cm.__exit__(None, None, None)

    def _load_schemas(self):
        """Meko Cloud and the local server differ slightly (e.g. Cloud wants metadata as a JSON string).
        Read each tool's schema once and adapt the arguments to it."""
        self._schemas: dict[str, dict] = {}
        for t in self._portal.call(self._session.list_tools).tools:
            self._schemas[t.name] = t.inputSchema.get("properties", {})

    def _wants_string(self, tool: str, key: str) -> bool:
        spec = self._schemas.get(tool, {}).get(key)
        if not spec:
            return False
        types = [spec.get("type")] + [x.get("type") for x in spec.get("anyOf", [])]
        return "string" in types and not ({"object", "array", "integer"} & set(types))

    def call(self, tool: str, args: dict) -> Any:
        args = {k: v for k, v in args.items() if v is not None}
        for k, v in list(args.items()):
            if not isinstance(v, str) and self._wants_string(tool, k):
                args[k] = json.dumps(v, default=str) if isinstance(v, (dict, list)) else str(v)
        res = self._portal.call(self._session.call_tool, tool, args)
        text = "".join(getattr(c, "text", "") for c in res.content)
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            data = text
        if res.isError or (isinstance(data, dict) and data.get("error")):
            raise MekoError(f"{tool}: {text[:300]}")
        return data

    def _ensure_datapack(self):
        setup = self.call("conversation_create", {"agent_id": "setup", "session_id": "paper-trail-setup", "title": "setup"})
        cid = setup["id"]
        packs = self.call("datapack_list", {"conversation_id": cid, "query": self.datapack_name})
        for p in packs if isinstance(packs, list) else packs.get("datapacks", []):
            if p.get("datapack_name") == self.datapack_name:
                self.datapack_id = p["datapack_id"]
                return
        made = self.call("datapack_create", {"name": self.datapack_name, "conversation_id": cid})
        self.datapack_id = made.get("datapack_id") or made.get("id")

    # interface ---------------------------------------------------------
    def start_conversation(self, agent_id, session_id, title, metadata=None):
        # session_id is Meko's dedup key, so scope it to this datapack
        out = self.call("conversation_create", {"agent_id": agent_id, "session_id": f"{self.datapack_id}:{session_id}", "title": title,
                                                "metadata": metadata or {}, "datapack_id": self.datapack_id})
        return out["id"]

    def log_turn(self, conversation_id, agent_id, input, output, reasoning, plan, metadata):
        out = self.call("conversation_add_message", {
            "conversation_id": conversation_id, "agent_id": agent_id, "input": input, "output": output,
            "reasoning": reasoning, "plan": plan, "metadata": metadata, "datapack_id": self.datapack_id,
            "seed": metadata.get("seed")})
        self._written[conversation_id] = self._written.get(conversation_id, 0) + 1
        return out.get("message_id", "")

    def get_turns(self, conversation_id, agent_id):
        # Meko Cloud writes turns in the background ("queued"), so a read right after a write can be short.
        # Wait (briefly) until the stored count matches what the conversation reports.
        import time
        for attempt in range(15):
            out = self.call("conversation_get", {"conversation_id": conversation_id, "agent_id": agent_id,
                                                 "include_messages": True, "limit": 200, "datapack_id": self.datapack_id})
            msgs = out.get("messages", [])
            expected = max(int(out.get("message_count") or 0), self._written.get(conversation_id, 0))
            if msgs and len(msgs) >= expected:
                break
            time.sleep(2)
        return msgs

    def remember(self, conversation_id, agent_id, text, metadata=None):
        out = self.call("memory_add", {"text": text, "agent_id": agent_id, "metadata": metadata or {},
                                       "conversation_id": conversation_id, "datapack_id": self.datapack_id})
        res = out.get("results", []) if isinstance(out, dict) else []
        return res[0]["id"] if res else ""

    def recall(self, conversation_id, agent_id, query, limit=5):
        out = self.call("memory_search", {"query": query, "agent_id": agent_id, "limit": limit,
                                          "conversation_id": conversation_id, "datapack_id": self.datapack_id})
        return out.get("results", [])

    def search_context(self, conversation_id, agent_id, query, limit=5):
        return self.call("context_search", {"query": query, "agent_id": agent_id, "limit": limit,
                                            "conversation_id": conversation_id, "datapack_id": self.datapack_id})

    def add_knowledge(self, conversation_id, path):
        if "knowledgebase_upload_file" not in self._schemas and "knowledgebase_upload_document" in self._schemas:
            return self._upload_cloud(conversation_id, path)
        return self.call("knowledgebase_upload_file", {"path": os.path.abspath(path), "conversation_id": conversation_id,
                                                       "datapack_id": self.datapack_id})

    def _upload_cloud(self, conversation_id, path):
        """Meko Cloud: ask for a presigned URL, then POST the file bytes to it (multipart)."""
        import hashlib
        import httpx
        data = open(path, "rb").read()
        up = self.call("knowledgebase_upload_document", {
            "filename": os.path.basename(path), "size": len(data), "content_hash": hashlib.sha256(data).hexdigest(),
            "conversation_id": conversation_id, "content_head_base64": base64.b64encode(data[:3072]).decode(),
            "datapack_id": self.datapack_id})
        if up.get("already_uploaded") or not up.get("url"):  # same file already in this datapack: nothing to send
            return up
        fields = up["fields"] if isinstance(up.get("fields"), dict) else dict(up.get("fields", []))
        resp = httpx.post(up["url"], data=fields, files={"file": (os.path.basename(path), data)}, timeout=60)
        resp.raise_for_status()
        return up

    def search_knowledge(self, conversation_id, agent_id, query, limit=3):
        out = self.call("knowledgebase_search", {"query": query, "agent_id": agent_id, "limit": limit,
                                                 "conversation_id": conversation_id, "datapack_id": self.datapack_id})
        return out.get("results", out if isinstance(out, list) else [])

    def put_artifact(self, conversation_id, agent_id, filename, content, content_type):
        out = self.call("artifact_put", {"filename": filename, "content_base64": base64.b64encode(content).decode(),
                                         "content_type": content_type, "conversation_id": conversation_id,
                                         "agent_id": agent_id, "datapack_id": self.datapack_id})
        return out.get("content_hash", "")
