from dataclasses import dataclass, asdict
from hashlib import sha256
import json
import math

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)

def digest(value):
    return sha256(canonical(value).encode()).hexdigest()

PROMPTS = {
    "direct": "Classify the ticket. Return exactly one label: billing, access, outage, other.",
    "structured": "Classify the ticket. Billing covers invoices/refunds/payments; access covers login/password/permissions; outage covers service downtime/errors; otherwise other. Return only the label.",
    "review": "Classify by the primary issue; distinguish authorization from availability. Return exactly one label: billing, access, outage, other."
}

@dataclass(frozen=True)
class Config:
    model: str
    prompt: str = "direct"
    review: bool = False
    memory: bool = False
    def __post_init__(self):
        if not self.model or len(self.model)>128 or self.prompt not in PROMPTS:
            raise ValueError("invalid model or prompt")
        if type(self.review) is not bool or type(self.memory) is not bool:
            raise ValueError("invalid flags")
    @property
    def id(self):
        return digest(asdict(self))

@dataclass(frozen=True)
class Task:
    id: str
    text: str
    expected: str
    cohort: str
    def __post_init__(self):
        if self.expected not in {"billing","access","outage","other"} or not self.id or not self.text:
            raise ValueError("invalid task")
        if len(self.text)>2000 or not self.cohort:
            raise ValueError("invalid task size or cohort")

@dataclass
class Metrics:
    correct: int
    count: int
    tokens: int
    calls: int
    latency_ms: float
    errors: int
    cohorts: dict
    @property
    def accuracy(self):
        return self.correct / self.count if self.count else 0.0
    @property
    def utility(self):
        return self.accuracy - 0.00001 * self.tokens / max(1,self.count)
    def record(self):
        return {**asdict(self), "accuracy": self.accuracy, "utility": self.utility}

@dataclass(frozen=True)
class Policy:
    max_calls: int = 500
    max_generations: int = 3
    min_delta: float = 0.01
    max_token_ratio: float = 1.5
    min_holdout: int = 8
    def __post_init__(self):
        if not 1<=self.max_calls<=2000 or not 1<=self.max_generations<=8 or self.min_holdout<8:
            raise ValueError("invalid limits")
        if not math.isfinite(self.min_delta) or not 0<self.min_delta<=1 or not 1<=self.max_token_ratio<=3:
            raise ValueError("invalid thresholds")
    def gate(self, base, candidate):
        reasons=[]
        if candidate.count < self.min_holdout or candidate.count != base.count:
            reasons.append("insufficient matched holdout")
        if candidate.errors: reasons.append("candidate execution errors")
        if candidate.accuracy-base.accuracy < self.min_delta: reasons.append("no required accuracy gain")
        if candidate.tokens > max(1,base.tokens)*self.max_token_ratio: reasons.append("token regression")
        if set(base.cohorts)!=set(candidate.cohorts): reasons.append("cohort mismatch")
        for group,(correct,total) in base.cohorts.items():
            c,n=candidate.cohorts.get(group,(0,0))
            if n!=total or c<correct: reasons.append("cohort regression: "+group)
        return reasons
