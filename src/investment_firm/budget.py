"""Run-wide model request, token and wall-time accounting."""

import time


class BudgetExceeded(RuntimeError):
    pass


class Budget:
    def __init__(self, settings):
        self.settings = settings
        self.started = time.monotonic()
        self.calls = 0
        self.input_tokens = 0
        self.output_tokens = 0

    def checkpoint(self):
        if time.monotonic() - self.started > self.settings.max_seconds:
            raise BudgetExceeded('Run time budget exhausted; unresolved questions remain unresolved.')

    def check_capacity(self, upper_input_bound: int = 0):
        self.checkpoint()
        if self.calls >= self.settings.max_calls:
            raise BudgetExceeded('Model request budget exhausted.')
        if self.input_tokens + self.output_tokens + upper_input_bound + self.settings.output_tokens > self.settings.max_tokens:
            raise BudgetExceeded('Token budget cannot safely accommodate another model request.')

    def reserve(self, upper_input_bound: int):
        self.check_capacity(upper_input_bound)
        self.calls += 1

    def usage(self):
        return {'model_requests': self.calls, 'input_tokens': self.input_tokens,
                'output_tokens': self.output_tokens, 'elapsed_seconds': round(time.monotonic() - self.started, 2)}
