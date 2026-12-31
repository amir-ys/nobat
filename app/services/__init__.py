"""Business logic layer.

Routes stay thin: they parse input, call one service function, and shape the
response.  Services own validation, state transitions, and persistence, and
raise :mod:`app.errors` domain errors instead of HTTP exceptions.
"""
