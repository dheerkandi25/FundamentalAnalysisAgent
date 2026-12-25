"""Explicit configuration. Environment variables override the optional .env file."""

from dataclasses import dataclass, field
import os
from pathlib import Path


def load_dotenv(path: Path = Path('.env')) -> None:
    if not path.is_file():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        key, separator, value = line.partition('=')
        if separator and key.strip().replace('_', '').isalnum():
            os.environ.setdefault(key.strip(), value.strip().strip('\"\''))


@dataclass(frozen=True)
class Settings:
    data_dir: Path = Path('data')
    api_key: str = field(default='', repr=False)
    model: str = 'openai/gpt-4.1-mini'
    provider: str = 'openrouter'
    search_model: str = 'openai/gpt-oss-20b'
    groq_prompt_tokens: int = 5500
    search_results: int = 5
    sec_user_agent: str = ''
    max_rounds: int = 3
    max_calls: int = 32
    max_tokens: int = 300000
    output_tokens: int = 8192
    max_seconds: int = 900
    max_company_searches: int = 2
    max_web_input_tokens: int = 30000

    @classmethod
    def from_env(cls) -> 'Settings':
        load_dotenv()
        provider = os.getenv('LLM_PROVIDER', 'openrouter').strip().lower()
        if provider not in ('openrouter', 'gemini', 'groq'):
            raise ValueError('LLM_PROVIDER must be openrouter, groq or gemini.')
        key_var = {'openrouter': 'OPENROUTER_API_KEY', 'gemini': 'GOOGLE_API_KEY', 'groq': 'GROQ_API_KEY'}[provider]
        model_var, default_model = {'openrouter': ('OPENROUTER_MODEL', 'openai/gpt-4.1-mini'),
            'gemini': ('GEMINI_MODEL', 'gemini-4-hydrogen'), 'groq': ('GROQ_MODEL', 'openai/gpt-oss-120b')}[provider]
        values = dict(
            data_dir=Path(os.getenv('DATA_DIR', 'data')),
            api_key=os.getenv(key_var, '').strip(),
            model=os.getenv(model_var, default_model).strip(),
            provider=provider,
            search_model=os.getenv('GROQ_SEARCH_MODEL', 'openai/gpt-oss-20b').strip(),
            groq_prompt_tokens=int(os.getenv('GROQ_PROMPT_TOKEN_BUDGET', '5500')),
            search_results=int(os.getenv('OPENROUTER_SEARCH_RESULTS', '5')),
            sec_user_agent=os.getenv('SEC_USER_AGENT', ''),
            max_rounds=int(os.getenv('MAX_RESEARCH_ROUNDS', '3')),
            max_calls=int(os.getenv('MAX_MODEL_CALLS', '32')),
            max_tokens=int(os.getenv('MAX_TOTAL_TOKENS', '300000')),
            output_tokens=int(os.getenv('MAX_OUTPUT_TOKENS', '8192')),
            max_seconds=int(os.getenv('MAX_RUN_SECONDS', '900')),
            max_company_searches=int(os.getenv('MAX_COMPANY_WEB_SEARCHES', '2')),
            max_web_input_tokens=int(os.getenv('MAX_WEB_INPUT_TOKENS', '30000')),
        )
        if not 1 <= values['max_rounds'] <= 3:
            raise ValueError('MAX_RESEARCH_ROUNDS must be between 1 and 3.')
        if not 1 <= values['max_company_searches'] <= 6:
            raise ValueError('MAX_COMPANY_WEB_SEARCHES must be between 1 and 6.')
        if not 1 <= values['search_results'] <= 10:
            raise ValueError('OPENROUTER_SEARCH_RESULTS must be between 1 and 10.')
        for key in ('max_calls', 'max_tokens', 'output_tokens', 'max_seconds', 'groq_prompt_tokens', 'max_web_input_tokens'):
            if values[key] < 1:
                raise ValueError(f'{key} must be positive.')
        return cls(**values)

    def require_live(self) -> None:
        if not self.api_key:
            key = {'openrouter': 'OPENROUTER_API_KEY', 'groq': 'GROQ_API_KEY', 'gemini': 'GOOGLE_API_KEY'}[self.provider]
            raise ValueError(f'Live mode requires {key} in your local environment or .env.')
        if '@' not in self.sec_user_agent or len(self.sec_user_agent) < 10:
            raise ValueError('Live mode requires SEC_USER_AGENT with an application name and real contact email.')
        if not self.model.strip():
            raise ValueError('Live mode requires a model for the selected provider.')
        if self.provider == 'groq' and not self.search_model:
            raise ValueError('Groq discovery requires GROQ_SEARCH_MODEL.')
