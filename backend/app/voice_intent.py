"""Conservative voice intent checks; tool arguments cannot override the user's words."""
import re


def is_information_request(text: str) -> bool:
    text = text.casefold().strip()
    # Negated writes must not turn an information request into a mutation.
    text = re.sub(r"\b(?:do not|don't|dont|never)\s+(?:save|create|add|record|remember)\b", '', text)
    verbs = r"(?:prepare|create|add|save|record|draft|schedule|remember|update|change|edit|delete|remove|make|build)"
    # A noun such as "draft" or "schedule" must not authorize a write.
    write = re.search(r"(?:^(?:please\s+)?|\b(?:can|could|would|will) you (?:please )?|\b(?:and|then) (?:please )?|\bi want (?:you )?to )" + verbs + r"\b", text)

    question = re.search(r"\b(?:what|which|when|where|who|how|show|list|tell|summari[sz]e|pending|remaining|outstanding|overdue|status|remind me|give me information)\b", text)
    return bool(question and (not write))


def explicit_preference(text: str) -> bool:
    return not is_information_request(text) and bool(re.search(
        r"\b(?:i prefer|my preference|i like|i dislike|remember that|remember my|from now on|always respond|always reply|keep (?:your )?(?:answers|replies|responses)|please (?:reply|respond)|actually[,]? i)\b", text, re.I))


def primary_feature(text: str) -> str | None:
    """Route clear utterances; leave ambiguous ones for conversational clarification."""
    t = text.casefold().strip()
    if not t or is_information_request(t):
        return None
    if re.search(r"\b(?:reusable|repeatable|every time|standard procedure|playbook)\b", t) and re.search(r"\b(?:checklist|steps|workflow|process|procedure|deploy|prepare|create|make)\b", t):
        return 'playbook'
    if re.search(r"\b(?:can i manage|can i take|should i accept|before i (?:agree|promise|say yes)|capacity|workload)\b", t):
        return 'preflight'
    other = re.search(r"\b(?:client|manager|recruiter|colleague|university|bank|vendor|customer|team|he|she|they)\b", t)
    reported = re.search(r"\b(?:said|told|promised|confirmed|agreed|asked|requested|expects?|suggested|will (?:share|send|provide|arrange|deliver)|would (?:share|send|provide|arrange|deliver))\b", t)
    if other and reported:
        return 'agreement'
    if re.search(r"\b(?:i want to|my goal is|i aim to|roadmap|plan to become|learn to become)\b", t):
        return 'goal'
    if re.search(r"\b(?:i (?:need|have) to|i (?:will|must)|i promised to)\b", t):
        return 'commitment'
    return None
