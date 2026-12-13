"""Conservative voice intent checks; tool arguments cannot override the user's words."""
import re


def is_information_request(text: str) -> bool:
    text = text.casefold().strip()
    # Negated writes must not turn an information request into a mutation.
    text = re.sub(r"\b(?:do not|don't|dont|never)\s+(?:save|create|add|record|remember)\b", '', text)
    verbs = r"(?:prepare|create|add|save|record|draft|schedule|remember|update|change|edit|make|build)"
    # A noun such as "draft" or "schedule" must not authorize a write.
    write = re.search(r"(?:^(?:please\s+)?|\b(?:can|could|would|will) you (?:please )?|\b(?:and|then) (?:please )?|\bi want (?:you )?to )" + verbs + r"\b", text)

    question = re.search(r"\b(?:what|which|when|where|who|how|show|list|tell|summari[sz]e|pending|remaining|outstanding|overdue|status|remind me|give me information)\b", text)
    return bool(question and (not write))


def explicit_preference(text: str) -> bool:
    return not is_information_request(text) and bool(re.search(
        r"\b(?:i prefer|my preference|i like|i dislike|remember that|remember my|from now on|always respond|always reply|keep (?:your )?(?:answers|replies|responses)|please (?:reply|respond)|actually[,]? i)\b", text, re.I))
