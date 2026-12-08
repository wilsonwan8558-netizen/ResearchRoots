"""Provider-neutral native tool calling. No inference SDK or paid fallback."""
import asyncio
from dataclasses import dataclass,field
import json
import os
import re
import time
from datetime import datetime,timezone
from email.utils import parsedate_to_datetime
from typing import Protocol
from urllib.parse import urlparse
import httpx


class ProviderError(RuntimeError):
    def __init__(self,kind,message,generation=None):
        super().__init__(message);self.kind=kind;self.generation=generation


@dataclass
class Reply:
    text:str=""
    calls:list=field(default_factory=list)
    usage:dict=field(default_factory=dict)
    native:dict|None=None
    latency_s:float|None=None
    ttft_s:float|None=None  # Nonstreaming adapters cannot honestly measure TTFT.
    provider:str=""


class Provider(Protocol):
    name:str
    model:str
    async def generate(self,messages,tools)->Reply:...


class HTTPProvider:
    def __init__(self,timeout=30,retries=1,max_retry_wait=10):
        self.timeout,self.retries,self.max_retry_wait=timeout,retries,max_retry_wait
        self.events=[]

    async def request(self,url,body,headers=None,method="POST"):
        for attempt in range(self.retries+1):
            hook=getattr(self,"before_request",None)
            if hook:await hook(body)
            start=time.monotonic()
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    request=client.get(url,headers=headers) if method=="GET" else client.post(url,json=body,headers=headers)
                    response=await asyncio.wait_for(request,self.timeout)
                if response.status_code in (429,500,502,503,504) and attempt<self.retries:
                    retry_after=response.headers.get("Retry-After")
                    try:delay=float(retry_after) if retry_after else 2**attempt
                    except ValueError:
                        try:delay=max(0,(parsedate_to_datetime(retry_after)-datetime.now(timezone.utc)).total_seconds())
                        except (ValueError,TypeError):delay=2**attempt
                    if not 0<=delay<=self.max_retry_wait:
                        raise ProviderError("rate_limit",f"retry wait {delay:g}s exceeds local {self.max_retry_wait:g}-second budget; resume later")
                    self.events.append({"event":"retry","http_status":response.status_code,"attempt":attempt+1,"delay_s":delay})
                    await asyncio.sleep(delay);continue
                if response.status_code>=400:
                    kind="rate_limit" if response.status_code==429 else "authentication" if response.status_code in (401,403) else "http_error"
                    code,detail,generation=self.error_summary(response)
                    if code in ("tool_use_failed","output_parse_failed"):kind="tool_use_failed"
                    raise ProviderError(kind,f"provider HTTP {response.status_code}"+(f" ({code})" if code else "")+(f": {detail}" if detail else ""),generation)
                return response.json(),time.monotonic()-start
            except (asyncio.TimeoutError,httpx.TimeoutException):
                self.events.append({"event":"timeout","attempt":attempt+1})
                if attempt==self.retries:raise ProviderError("timeout","provider deadline exceeded") from None
            except httpx.RequestError:
                self.events.append({"event":"network_error","attempt":attempt+1})
                if attempt==self.retries:raise ProviderError("network","provider unreachable") from None
            except ValueError:
                raise ProviderError("invalid_response","provider returned invalid JSON") from None
        raise ProviderError("unavailable","provider unavailable")

    def error_summary(self,response):
        """Error code, a short message and any failed model output from the error body; credentials are redacted."""
        try:err=response.json().get("error") or {}
        except (ValueError,AttributeError):return None,"",None
        if not isinstance(err,dict):return None,"",None
        code=err.get("code") or err.get("status") or err.get("type")
        detail=str(err.get("message") or "")[:200]
        generation=err.get("failed_generation") if isinstance(err.get("failed_generation"),str) else None
        key=getattr(self,"key",None)
        if key:detail=detail.replace(key,"[redacted]")
        return (str(code)[:40] if code else None),detail,generation


GEMINI_KEYS={"type","format","description","nullable","enum","items","properties","required","minItems","maxItems",
             "minLength","maxLength","minimum","maximum","minProperties","maxProperties","anyOf"}
GEMINI_FORMATS={"string":{"enum","date-time"},"integer":{"int32","int64"},"number":{"float","double"}}


def gemini_schema(schema):
    """Translate a JSON Schema into Gemini's OpenAPI-style Schema subset.

    Whitelist, not blacklist: any keyword Gemini does not accept is dropped, so a new
    Pydantic/MCP keyword cannot cause an HTTP 400. The original schema is untouched and
    still validates the arguments locally. $ref is expected to be inlined already.
    """
    if not isinstance(schema,dict):return schema
    node=dict(schema)
    notes=[]
    kind=node.get("type")
    if isinstance(kind,list):  # ["string","null"] -> type + nullable
        real=[k for k in kind if k!="null"]
        if len(real)<len(kind):node["nullable"]=True
        if len(real)==1:node["type"]=real[0]
        else:node.pop("type");node["anyOf"]=[{"type":k} for k in real]
    if "anyOf" in node or "oneOf" in node:
        given=node.pop("anyOf",None) or node.pop("oneOf",None) or []
        options=[o for o in given if o!={"type":"null"}]
        if len(options)<len(given):node["nullable"]=True
        if len(options)==1:node={**node,**options[0],**({"nullable":True} if node.get("nullable") else {})}
        else:node["anyOf"]=options
    if "const" in node:
        value=node.pop("const")
        if isinstance(value,str):node["enum"]=[value]
        else:notes.append(f"Must be {json.dumps(value)}.")
    if "enum" in node and node.get("type","string")!="string" or any(not isinstance(v,str) for v in node.get("enum",[])):
        notes.append("One of: "+", ".join(json.dumps(v) for v in node.pop("enum"))+".")
    if "default" in node:notes.append(f"Default: {json.dumps(node['default'])}.")
    if node.get("format") not in GEMINI_FORMATS.get(node.get("type"),()):node.pop("format",None)
    if notes:node["description"]=" ".join(filter(None,[node.get("description"),*notes]))
    out={k:v for k,v in node.items() if k in GEMINI_KEYS}
    if "properties" in out:  # keys of properties are field names, not keywords
        out["properties"]={name:gemini_schema(sub) for name,sub in out["properties"].items()}
        out["required"]=[r for r in out.get("required",[]) if r in out["properties"]]
        if not out["required"]:out.pop("required")
    if "items" in out:out["items"]=gemini_schema(out["items"])
    if "anyOf" in out:out["anyOf"]=[gemini_schema(o) for o in out["anyOf"]]
    return out


class GeminiProvider(HTTPProvider):
    name="gemini"
    def __init__(self,model="gemini-3.5-flash-lite",**kwargs):
        super().__init__(**kwargs);self.model=model
        self.key=os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        if not re.fullmatch(r"[a-zA-Z0-9._-]+",model):raise ValueError("invalid model identifier")
        from .quota import limiter
        self.limiter=limiter(model)

    async def before_request(self,body):
        # Called before every HTTP attempt, retries included. Token estimate: ~4 bytes per token plus the output cap.
        from .quota import QuotaBlocked
        tokens=len(json.dumps(body,ensure_ascii=False).encode())//4+body.get("generationConfig",{}).get("maxOutputTokens",0)
        try:await self.limiter.reserve(tokens)
        except QuotaBlocked as exc:raise ProviderError("quota_exhausted",str(exc)) from None

    async def generate(self,messages,tools):
        if not self.key:raise ProviderError("credentials","GEMINI_API_KEY missing; no request made")
        contents=[];systems=[]
        for m in messages:
            if m["role"]=="system":systems.append(m["content"]);continue
            if m["role"]=="tool":
                part={"functionResponse":{"name":m["name"],"response":{"result":json.loads(m["content"])}}}
                if m.get("call_id"):part["functionResponse"]["id"]=m["call_id"]
                contents.append({"role":"user","parts":[part]})
            elif m["role"]=="assistant":
                if m.get("native_provider")==self.name and m.get("native"):
                    contents.append(m["native"])  # preserve native thought signatures
                else:
                    parts=([{"text":m["content"]}] if m["content"] else [])
                    parts += [{"functionCall":{"name":c["name"],"args":c["arguments"]}} for c in m.get("calls",[])]
                    contents.append({"role":"model","parts":parts or [{"text":"Continue."}]})
            else:contents.append({"role":"user","parts":[{"text":m["content"]}]})
        body={"contents":contents,"systemInstruction":{"parts":[{"text":"\n".join(systems)}]},
              "generationConfig":{"temperature":0,"maxOutputTokens":2048}}
        if tools:
            body["tools"]=[{"functionDeclarations":[{"name":t["name"],"description":t["description"],"parameters":gemini_schema(t["inputSchema"])} for t in tools]}]
        try:payload,elapsed=await self.request(f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent",body,{"x-goog-api-key":self.key})
        except ProviderError as exc:
            # Quota hit at Google, or API down: stop calling for a while instead of hammering it.
            if exc.kind=="rate_limit":self.limiter.pause(60,"Gemini reported its quota is exhausted")
            elif exc.kind in ("network","unavailable","timeout"):self.limiter.pause(30,"Gemini API is unavailable")
            raise
        candidate=(payload.get("candidates") or [{}])[0].get("content",{})
        parts=candidate.get("parts",[])
        calls=[{"id":p["functionCall"].get("id",""),"name":p["functionCall"]["name"],"arguments":p["functionCall"].get("args",{})} for i,p in enumerate(parts) if "functionCall" in p]
        text="".join(p.get("text","") for p in parts if not p.get("thought"))
        usage=payload.get("usageMetadata",{})
        return Reply(text,calls,{"input_tokens":usage.get("promptTokenCount"),"output_tokens":usage.get("candidatesTokenCount"),"thinking_tokens":usage.get("thoughtsTokenCount"),"total_tokens":usage.get("totalTokenCount"),"raw":usage,"model_version":payload.get("modelVersion"),"settings":body["generationConfig"]},candidate,elapsed,None,self.name)


class OllamaProvider(HTTPProvider):
    name="local"
    def __init__(self,model="qwen3:1.7b",base_url="http://127.0.0.1:11434",num_ctx=8192,num_predict=2048,**kwargs):
        super().__init__(**kwargs);self.model=model;self.base_url=base_url.rstrip("/")
        self.num_ctx,self.num_predict=num_ctx,num_predict  # defaults = evaluated setup
        self.artifact=None
        if urlparse(self.base_url).hostname not in ("127.0.0.1","localhost","::1","host.docker.internal","host.lima.internal"):
            raise ValueError("local provider restricted to loopback; no paid remote backend")

    async def generate(self,messages,tools):
        if self.artifact is None:
            shown,_=await self.request(self.base_url+"/api/show",{"model":self.model})
            tags,_=await self.request(self.base_url+"/api/tags",None,method="GET")
            artifact=next((m for m in tags.get("models",[]) if m.get("name")==self.model or m.get("model")==self.model),{})
            self.artifact={"tag":self.model,"digest":artifact.get("digest"),"details":shown.get("details",{}),"model_info":shown.get("model_info",{})}
        repairing=bool(messages and messages[-1]["role"]=="user" and messages[-1]["content"].startswith("Repair once."))
        native=[]
        for index,m in enumerate(messages):
            # A rejected final candidate is not evidence. Preserve tool observations,
            # but remove its text on the single allowed regeneration to avoid anchoring.
            if repairing and index==len(messages)-2 and m["role"]=="assistant" and not m.get("calls"):
                continue
            entry={"role":m["role"],"content":m["content"]}
            if m.get("calls"):entry["tool_calls"]=[{"function":{"name":c["name"],"arguments":c["arguments"]}} for c in m["calls"]]
            if m["role"]=="tool":entry["tool_name"]=m["name"]
            native.append(entry)
        body={"model":self.model,"messages":native,"stream":False,"think":False,
              "options":{"temperature":0,"seed":7,"num_ctx":self.num_ctx,"num_predict":self.num_predict}}
        repairing=bool(messages and messages[-1]["role"]=="user" and messages[-1]["content"].startswith("Repair once."))
        if repairing:
            native[-1]["content"] += " Regenerate from delivered tool data. Use full https://openalex.org/W... IDs exactly as delivered. Quote only an exact span of the named field. Leave relationships empty unless a requested edge was actually delivered. Include all required top-level fields. Keep the answer concise and cautious; scientific novelty is unverified."
            from .schemas import AgentAnswer
            body["format"]=AgentAnswer.model_json_schema()
        elif tools:body["tools"]=[{"type":"function","function":{"name":t["name"],"description":t["description"],"parameters":t["inputSchema"]}} for t in tools]
        payload,elapsed=await self.request(self.base_url+"/api/chat",body)
        msg=payload.get("message",{})
        calls=[{"id":str(i),"name":c["function"]["name"],"arguments":c["function"].get("arguments",{})} for i,c in enumerate(msg.get("tool_calls",[]))]
        return Reply(msg.get("content",""),calls,{"input_tokens":payload.get("prompt_eval_count"),"output_tokens":payload.get("eval_count"),"runtime_duration_ns":payload.get("total_duration"),"load_duration_ns":payload.get("load_duration"),"reported_model":payload.get("model"),"artifact":self.artifact,"settings":body["options"]|{"think":False,"stream":False}},msg,elapsed,None,self.name)


def recover_generation(generation,tool_names):
    """Salvage a tool call or JSON answer from output the provider failed to parse.

    gpt-oss emits harmony-style text such as `to=functions.search_papers <|constrain|>json<|message|>{...}`
    or wraps its final answer in a call to a nonexistent tool (e.g. "json"). Returns (text, calls) or None.
    """
    if not generation:return None
    start,end=generation.find("{"),generation.rfind("}")
    if start<0 or end<start:return None
    try:data=json.loads(generation[start:end+1])
    except ValueError:return None
    if not isinstance(data,dict):return None
    target=re.search(r"to=(?:functions\.)?([\w.-]+)",generation[:start])
    name=data.get("name") if isinstance(data.get("name"),str) else (target[1] if target else None)
    args=data.get("arguments",data.get("parameters")) if "name" in data else data
    if isinstance(args,str):
        try:args=json.loads(args)
        except ValueError:return None
    if not isinstance(args,dict):return None
    if name in tool_names:return "",[{"id":"recovered_"+name,"name":name,"arguments":args}]
    return json.dumps(args),[]


class GroqProvider(HTTPProvider):
    """Groq free tier through its OpenAI-compatible API. Never called without a key."""
    name="groq"
    def __init__(self,model="openai/gpt-oss-20b",**kwargs):
        # Free-tier tokens-per-minute limits reset within a minute; a multi-call
        # agent run routinely hits them, so wait out Retry-After up to 60 s.
        kwargs.setdefault("max_retry_wait",60)
        # With an 8k TPM limit and ~3-4k-token calls, one retry is often not
        # enough: Groq's Retry-After can expire while the window is still full.
        kwargs.setdefault("retries",3)
        super().__init__(**kwargs);self.model=model
        self.key=os.getenv("GROQ_API_KEY")
        if not re.fullmatch(r"[a-zA-Z0-9._/:-]+",model):raise ValueError("invalid model identifier")

    @staticmethod
    def flatten(messages):
        """Conversation without native tool messages: tool calls and results become plain text."""
        flat=[]
        for m in messages:
            if m["role"]=="tool":flat.append({"role":"user","content":f"Result of tool {m['name']}: {m['content']}"})
            elif m["role"]=="assistant" and m.get("calls"):
                flat.append({"role":"assistant","content":(m["content"] or "")+"".join(f"\nCalled tool {c['name']} with {json.dumps(c['arguments'])}" for c in m["calls"])})
            else:flat.append({"role":m["role"],"content":m["content"]})
        flat.append({"role":"user","content":"Tools are unavailable for this turn. Using only the tool results above, reply with ONLY the final JSON answer (abstain where evidence is missing)."})
        return flat

    async def generate(self,messages,tools):
        if not self.key:raise ProviderError("credentials","GROQ_API_KEY missing; no request made")
        native=[]
        for m in messages:
            if m["role"]=="tool":native.append({"role":"tool","tool_call_id":m.get("call_id") or m["name"],"content":m["content"]})
            elif m["role"]=="assistant" and m.get("calls"):
                native.append({"role":"assistant","content":m["content"] or None,"tool_calls":[{"id":c.get("id") or c["name"],"type":"function","function":{"name":c["name"],"arguments":json.dumps(c["arguments"])}} for c in m["calls"]]})
            else:native.append({"role":m["role"],"content":m["content"]})
        body={"model":self.model,"messages":native,"temperature":0,"max_tokens":2048}
        if self.model.startswith("openai/gpt-oss"):body["reasoning_effort"]="low"  # keep hidden reasoning short so the answer fits
        if tools:body["tools"]=[{"type":"function","function":{"name":t["name"],"description":t["description"],"parameters":t["inputSchema"]}} for t in tools]
        try:payload,elapsed=await self.request("https://api.groq.com/openai/v1/chat/completions",body,{"Authorization":"Bearer "+self.key})
        except ProviderError as exc:
            # Groq rejects model output it cannot parse (HTTP 400 tool_use_failed / output_parse_failed).
            if exc.kind!="tool_use_failed":raise
            recovered=recover_generation(exc.generation,{t["name"] for t in tools or []})
            if recovered:
                self.events.append({"event":"recovered_failed_generation","reason":str(exc)[:200]})
                text,calls=recovered
                return Reply(text,calls,{"input_tokens":None,"output_tokens":None,"total_tokens":None,"settings":{"temperature":0,"max_tokens":2048}},None,None,None,self.name)
            # gpt-oss often sends its final answer as a call to a tool that does not exist
            # (e.g. "json"); resampling or tool_choice "none" repeats it. Retry without tools,
            # with the tool exchange as plain text, so the model can only answer in text.
            self.events.append({"event":"retry","reason":"tool_use_failed","tools_dropped":bool(tools),"detail":str(exc)[:300]})
            body["temperature"]=0.5
            if tools:
                body.pop("tools",None)
                body["messages"]=self.flatten(messages)
            payload,elapsed=await self.request("https://api.groq.com/openai/v1/chat/completions",body,{"Authorization":"Bearer "+self.key})
        msg=(payload.get("choices") or [{}])[0].get("message",{})
        calls=[]
        for c in msg.get("tool_calls") or []:
            try:args=json.loads(c["function"].get("arguments") or "{}")
            except ValueError:args={}
            calls.append({"id":c.get("id",""),"name":c["function"]["name"],"arguments":args})
        usage=payload.get("usage",{})
        return Reply(msg.get("content") or "",calls,{"input_tokens":usage.get("prompt_tokens"),"output_tokens":usage.get("completion_tokens"),"total_tokens":usage.get("total_tokens"),"settings":{"temperature":body["temperature"],"max_tokens":2048}},msg,elapsed,None,self.name)


class MockProvider:
    """Deterministic software fixture only. No scientific-quality interpretation."""
    name="mock"
    model="deterministic-software-fixture-v1"
    events=[]

    async def generate(self,messages,tools):
        tool_messages=[m for m in messages if m["role"]=="tool"]
        query=next(m["content"] for m in messages if m["role"]=="user")
        if not tool_messages:
            explicit=re.search(r"Use (search_papers|get_paper_details|get_references|get_citation_graph|rank_candidates|get_citation_history)\b",query)
            name=explicit[1] if explicit else "rank_candidates"
            ids=re.findall(r"(?:https://openalex.org/)?W\d+",query)
            if name=="search_papers":args={"query":query,"limit":3}
            elif name=="rank_candidates":args={"mode":"emerging" if "emerging" in query.lower() else "established","limit":2}
            else:args={"paper_id":ids[0] if ids else "W0"}
            return Reply(calls=[{"id":"mock-call-0","name":name,"arguments":args}],provider=self.name)
        last=json.loads(tool_messages[-1]["content"])
        items=last.get("data",{}).get("items",[])
        if tool_messages[-1]["name"] in ("rank_candidates","search_papers") and items and len(tool_messages)<2:
            return Reply(calls=[{"id":"mock-call-1","name":"get_paper_details","arguments":{"paper_id":items[0]["id"]}}],provider=self.name)
        assessments=[]
        if tool_messages[-1]["name"]=="get_paper_details" and items:
            p=items[0];text=p.get("abstract") or p.get("title","")
            evidence=[{"paper_id":p["id"],"field":"abstract" if p.get("abstract") else "title","quote":text[:240]}] if len(text)>=8 else []
            assessments=[{"paper_id":p["id"],"title":p["title"],"contribution_summary":"Software fixture abstains from semantic judgment.","contribution_category":"unknown",
                          "methodological_novelty_assessment":"Not evaluated by a real model.","foundational_contribution_assessment":"Not evaluated by a real model.",
                          "supporting_evidence":evidence,"evidence_limitations":["Mock software fixture; not scientific analysis."],"uncertainty":"high","abstained":True,"judgments_unverified":True}]
        result={"query":query,"answer":"Software fixture: evidence transport completed; semantic conclusions withheld.","assessments":assessments,"relationships":[],
                "limitations":["Mock provider output is software-test evidence only."],"abstained":True}
        return Reply(text=json.dumps(result),provider=self.name)


class FallbackProvider:
    """Switch only when explicitly constructed; never substitute a mock model."""
    def __init__(self,primary,fallback):
        self.primary,self.fallback,self.active=primary,fallback,primary
        self.name=primary.name+"->"+fallback.name
        self.model=primary.model+"->"+fallback.model
        self.events=[]

    async def generate(self,messages,tools):
        active=self.active;offset=len(getattr(active,"events",[]))
        try:
            reply=await active.generate(messages,tools)
            self.events.extend(dict(e,component=active.name) for e in getattr(active,"events",[])[offset:])
            return reply
        except ProviderError as exc:
            self.events.extend(dict(e,component=active.name) for e in getattr(active,"events",[])[offset:])
            if self.active is self.fallback:raise
            self.events.append({"event":"fallback_switch","from":self.primary.name,"to":self.fallback.name,"reason":exc.kind})
            self.active=self.fallback
            fallback_offset=len(getattr(self.fallback,"events",[]))
            try:return await self.fallback.generate(messages,tools)
            finally:self.events.extend(dict(e,component=self.fallback.name) for e in getattr(self.fallback,"events",[])[fallback_offset:])
