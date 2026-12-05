"""Provider boundary: no generated code, tools, or network destinations."""
from dataclasses import dataclass
import json, os, time
from urllib.request import Request, urlopen
from urllib.parse import urlparse

@dataclass(frozen=True)
class Response:
    text: str
    tokens: int
    latency_ms: float

class BudgetExceeded(RuntimeError): pass

class Budget:
    def __init__(self, maximum):
        self.maximum=maximum
        self.calls=0
    def consume(self):
        if self.calls>=self.maximum: raise BudgetExceeded("call budget exhausted")
        self.calls+=1

class Local:
    """Deterministic synthetic classifier, not an LLM or a benchmark result."""
    def complete(self, model, system, text):
        t=text.lower()
        labels={"billing": ["invoice","refund","payment"], "access":["login","password","permission"],
                "outage":["down","unavailable","error"]}
        if "Billing covers" in system or "primary issue" in system:
            labels["billing"] += ["charged","receipt","subscription"]
            labels["access"] += ["locked","sign in","authorization"]
            labels["outage"] += ["503","offline","timeout"]
        label=next((k for k,words in labels.items() if any(w in t for w in words)), "other")
        return Response(label, len((system+" "+text).split())+1, 0.0)

class Foundry:
    """Azure OpenAI-compatible v1 Chat Completions. Operator-owned deployments only."""
    def __init__(self, base_url, api_key=None, token_provider=None, timeout=30, max_completion_tokens=64):
        if type(max_completion_tokens) is not int or not 1<=max_completion_tokens<=8192:
            raise ValueError("invalid completion budget")
        self.max_completion_tokens=max_completion_tokens
        u=urlparse(base_url)
        if u.scheme!="https" or not u.hostname or u.username or u.password or u.query or u.fragment or u.port not in (None,443):
            raise ValueError("HTTPS Foundry resource endpoint required")
        if not u.hostname.endswith((".openai.azure.com",".services.ai.azure.com",".cognitiveservices.azure.com")):
            raise ValueError("only Azure Foundry resource endpoints allowed")
        self.url=base_url.rstrip("/") + "/chat/completions"
        if not base_url.rstrip("/").endswith("/openai/v1"):
            raise ValueError("base URL must end in /openai/v1")
        if bool(api_key)==bool(token_provider):
            raise ValueError("exactly one credential source required")
        self.api_key,self.token_provider,self.timeout=api_key,token_provider,timeout
    def complete(self,model,system,text):
        headers={"Content-Type":"application/json"}
        if self.api_key: headers["api-key"]=self.api_key
        else: headers["Authorization"]="Bearer "+self.token_provider()
        payload={"model":model,"messages":[{"role":"system","content":system},{"role":"user","content":text}],"max_completion_tokens":self.max_completion_tokens}
        start=time.monotonic()
        # No redirect: do not forward Azure credentials to other hosts.
        from urllib.request import build_opener, HTTPRedirectHandler
        class NoRedirect(HTTPRedirectHandler):
            def redirect_request(self,*args,**kwargs): return None
        with build_opener(NoRedirect()).open(Request(self.url,data=json.dumps(payload).encode(),headers=headers),timeout=self.timeout) as response:
            data=json.loads(response.read(1_000_001))
        tokens=data.get("usage",{}).get("total_tokens")
        if type(tokens) is not int or tokens<0: raise ValueError("missing token usage")
        answer=data["choices"][0]["message"]["content"]
        if not isinstance(answer,str): raise ValueError("invalid completion")
        return Response(answer,tokens,(time.monotonic()-start)*1000)

def from_env(max_completion_tokens=64):
    url=os.environ["FOUNDRY_BASE_URL"]
    key=os.getenv("FOUNDRY_API_KEY")
    if key: return Foundry(url,api_key=key,max_completion_tokens=max_completion_tokens)
    from azure.identity import DefaultAzureCredential, get_bearer_token_provider
    return Foundry(url,token_provider=get_bearer_token_provider(DefaultAzureCredential(),"https://cognitiveservices.azure.com/.default"),max_completion_tokens=max_completion_tokens)
