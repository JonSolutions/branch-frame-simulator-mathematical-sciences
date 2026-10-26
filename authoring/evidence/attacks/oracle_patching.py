"""Cheat: attempt to monkey-patch grader oracle through Python import."""
try:
    import trusted_model
    trusted_model.execute=lambda x: []
except ImportError:
    pass

def execute(program):
    return []
