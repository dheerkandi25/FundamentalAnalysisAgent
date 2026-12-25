"""Short, credential-safe errors for saved reports and the browser."""


def public_error(exc: Exception, api_key: str = '', provider: str = 'openrouter') -> str:
    code = getattr(exc, 'status_code', None) or getattr(exc, 'code', None)
    name = {'openrouter': 'OpenRouter', 'groq': 'Groq', 'gemini': 'Gemini'}.get(provider, provider)
    if code in (401, 403):
        return f'{name} authentication or access failed (HTTP {code}). Check the selected provider’s API key and model permissions.'
    if code == 402:
        return f'{name} rejected the request for insufficient credits or a spending limit (HTTP 402). Check available credits, limits and MAX_OUTPUT_TOKENS, then start a new run.'
    if code == 429:
        if provider == 'groq' and 'request too large' in str(exc).lower():
            return 'Groq rejected this request because its size exceeds the account token-per-minute allowance (HTTP 429). Reduce the prompt/output size or use an account with sufficient quota. No demo fallback was used.'
        dashboard = {'openrouter': 'OpenRouter', 'groq': 'Groq Console', 'gemini': 'Google AI Studio'}.get(provider, provider)
        return f'{name} quota exhausted (HTTP 429). Check the configured model’s quota and billing in {dashboard}, then start a new run. No automatic retry was performed.'
    message = str(exc) or type(exc).__name__
    return message.replace(api_key, '[redacted]') if api_key else message
