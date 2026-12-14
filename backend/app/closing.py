import re

def affirmative(text):
    """Fail closed on ambiguous confirmations, corrections and new instructions."""
    text=re.sub(r"[^a-z\s]",'',text.lower()).strip()
    return text in {'yes','yes please','yes save it','save it','yes save this','save this','yes save and close','save and close','yes finish','yes end the conversation','confirm','confirmed','go ahead','yes go ahead','okay','ok'}

class ClosingState:
    def __init__(self):
        self.request_turn=None
        self.approved=False
        self.spoke=False
    def request(self, turn_id):
        self.request_turn=turn_id
        self.approved=False
        self.spoke=False
    def confirm(self, turn_id, text):
        if self.request_turn is None or turn_id==self.request_turn or not affirmative(text):
            return False
        self.request_turn=None
        self.approved=True
        return True
    def playback(self, old_state, new_state):
        if not self.approved: return False
        if new_state=='speaking': self.spoke=True
        if self.spoke and old_state=='speaking' and new_state=='listening':
            self.approved=False
            return True
        return False
